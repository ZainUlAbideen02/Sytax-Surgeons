import uuid
import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from types import ModuleType, SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.account_deletion_models import AccountDeletionRequest
from app.config import Settings
from app.database import Base, get_db
from app.main import app
from app.models import Document, User, UserProfile
from app.security import VerifiedSupabaseClaims
from app.services.storage import StorageError, SupabaseStorageService
from app.services.account_deletion import supabase_user_id_hash
from app import dependencies
from app.routers import profile as profile_router


if importlib.util.find_spec("celery") is None:
    # The repo requirement includes Celery, but keep these mocked unit tests usable
    # in minimal CI environments before worker extras have been installed.
    celery_stub = ModuleType("celery")

    class _LocalTask:
        def __init__(self, function, bind=False):
            self.function = function
            self.bind = bind
            self.request = SimpleNamespace(retries=0)

        def run(self, *args, **kwargs):
            return self.function(self, *args, **kwargs) if self.bind else self.function(*args, **kwargs)

        def delay(self, *_args, **_kwargs):
            return None

        def retry(self, exc=None, **_kwargs):
            raise exc or RuntimeError("task retry")

    def _shared_task(*decorator_args, **decorator_kwargs):
        def decorate(function):
            return _LocalTask(function, bind=decorator_kwargs.get("bind", False))

        if decorator_args and callable(decorator_args[0]) and len(decorator_args) == 1:
            return decorate(decorator_args[0])
        return decorate

    celery_stub.shared_task = _shared_task
    sys.modules["celery"] = celery_stub

from app.tasks import account_deletion as deletion_tasks


def _sqlite_session_factory(database_url: str):
    engine = create_engine(database_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_account_deletion_unique_race_does_not_return_losing_capability(tmp_path, monkeypatch):
    engine, factory = _sqlite_session_factory(f"sqlite:///{tmp_path / 'account-delete-race.db'}")
    auth_id = uuid.uuid4()
    with factory() as db:
        user = User(supabase_user_id=auth_id, email="race@example.com", is_active=True)
        user.profile = UserProfile(display_name="Race")
        db.add(user)
        db.commit()
        internal_id = user.id

    monkeypatch.setattr(
        dependencies,
        "verify_supabase_access_token",
        lambda _token: VerifiedSupabaseClaims(auth_id),
    )

    def override_db():
        with factory() as db:
            yield db

    def simulate_concurrent_request(db, *, claims, access_token):
        user = db.scalar(select(User).where(User.supabase_user_id == claims.supabase_user_id))
        competing = AccountDeletionRequest(
            id=uuid.uuid4(),
            supabase_user_id=auth_id,
            supabase_user_id_hash=supabase_user_id_hash(auth_id),
            status_token_hash="a" * 64,
            internal_user_id=internal_id,
            storage_buckets=["citizen-documents"],
            status="pending",
        )
        db.add(competing)
        db.commit()
        return user

    original_overrides = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(profile_router, "sync_supabase_user", simulate_concurrent_request)
    monkeypatch.setattr(
        profile_router,
        "get_settings",
        lambda: Settings(
            database_url="sqlite://",
            supabase_url="https://project.example",
            supabase_secret_key="test-secret",
        ),
    )
    monkeypatch.setattr(profile_router, "_enqueue_account_deletion", lambda _request_id: None)
    try:
        with TestClient(app) as client:
            response = client.request(
                "DELETE",
                "/api/v1/profile/account",
                headers={"Authorization": "Bearer signed-token"},
            )
        assert response.status_code == 202
        assert response.json()["status_token"] is None
        with factory() as db:
            rows = db.query(AccountDeletionRequest).all()
            assert len(rows) == 1
            assert response.json()["request_id"] == str(rows[0].id)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
        engine.dispose()


def test_account_deletion_targets_only_verified_user_and_is_pollable(tmp_path, monkeypatch):
    engine, factory = _sqlite_session_factory(f"sqlite:///{tmp_path / 'account-delete.db'}")
    auth_id_a = uuid.uuid4()
    auth_id_b = uuid.uuid4()
    with factory() as db:
        user_a = User(supabase_user_id=auth_id_a, email="a@example.test", is_active=True)
        user_a.profile = UserProfile(display_name="A")
        user_b = User(supabase_user_id=auth_id_b, email="b@example.test", is_active=True)
        user_b.profile = UserProfile(display_name="B")
        db.add_all([user_a, user_b])
        db.flush()
        internal_a, internal_b = user_a.id, user_b.id
        db.add_all(
            [
                Document(
                    user_id=internal_a,
                    original_filename="a.pdf",
                    storage_bucket="citizen-documents",
                    storage_path=f"users/{internal_a}/documents/a/a.pdf",
                    mime_type="application/pdf",
                    file_size=10,
                ),
                Document(
                    user_id=internal_b,
                    original_filename="b.pdf",
                    storage_bucket="citizen-documents",
                    storage_path=f"users/{internal_b}/documents/b/b.pdf",
                    mime_type="application/pdf",
                    file_size=10,
                ),
            ]
        )
        db.commit()

    monkeypatch.setattr(dependencies, "verify_supabase_access_token", lambda _token: VerifiedSupabaseClaims(auth_id_a))
    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(profile_router, "get_settings", lambda: Settings(
        database_url="sqlite://",
        supabase_url="https://project.example",
        supabase_secret_key="test-secret",
        supabase_storage_bucket="citizen-documents",
    ))
    enqueued: list[str] = []
    monkeypatch.setattr(profile_router, "_enqueue_account_deletion", lambda request_id: enqueued.append(str(request_id)))

    try:
        with TestClient(app) as client:
            response = client.request(
                "DELETE",
                "/api/v1/profile/account",
                headers={"Authorization": "Bearer signed-token"},
                json={"user_id": str(auth_id_b)},
            )
            assert response.status_code == 202
            request_id = response.json()["request_id"]
            assert response.json()["status"] == "pending"
            status_token = response.json()["status_token"]
            assert isinstance(status_token, str) and "." in status_token
            assert enqueued == [request_id]

            repeated = client.request(
                "DELETE",
                "/api/v1/profile/account",
                headers={"Authorization": "Bearer signed-token"},
                json={"user_id": str(auth_id_b)},
            )
            assert repeated.status_code == 202
            assert repeated.json()["request_id"] == request_id
            assert repeated.json()["status_token"] is None
            assert enqueued == [request_id, request_id]

            with factory() as db:
                request = db.get(AccountDeletionRequest, uuid.UUID(request_id))
                assert request is not None
                assert request.supabase_user_id == auth_id_a
                assert request.internal_user_id == internal_a
                assert db.get(User, internal_a).is_active is False
                assert db.get(User, internal_b).is_active is True

            storage_deletions: list[tuple[str, str]] = []
            auth_deletions: list[uuid.UUID] = []

            class FakeStorage:
                def __init__(self, _settings):
                    pass

                def delete_prefix(self, prefix: str, bucket: str | None = None) -> None:
                    storage_deletions.append((bucket or "", prefix))

            monkeypatch.setattr(deletion_tasks, "SessionLocal", factory)
            monkeypatch.setattr(deletion_tasks, "get_settings", lambda: Settings(
                database_url="sqlite://",
                supabase_url="https://project.example",
                supabase_secret_key="test-secret",
                supabase_storage_bucket="citizen-documents",
            ))
            monkeypatch.setattr(deletion_tasks, "SupabaseStorageService", FakeStorage)
            monkeypatch.setattr(deletion_tasks, "delete_supabase_auth_user", lambda user_id, _settings: auth_deletions.append(user_id))

            assert deletion_tasks._process_account_deletion(uuid.UUID(request_id)) == {"status": "pending"}
            with factory() as db:
                request = db.get(AccountDeletionRequest, uuid.UUID(request_id))
                assert request.auth_deleted is True
                assert request.database_deleted is False
                request.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                db.commit()
            assert deletion_tasks._process_account_deletion(uuid.UUID(request_id)) == {"status": "completed"}
            assert storage_deletions == [
                ("citizen-documents", f"users/{internal_a}/documents")
            ]
            assert auth_deletions == [auth_id_a]

            with factory() as db:
                assert db.get(User, internal_a) is None
                assert db.get(User, internal_b) is not None
                document_owners = set(db.scalars(select(Document.user_id)).all())
                assert document_owners == {internal_b}
                request = db.get(AccountDeletionRequest, uuid.UUID(request_id))
                assert request.status == "completed"
                assert request.supabase_user_id is None
                assert request.internal_user_id is None

            status_response = client.get(
                "/api/v1/profile/account/deletion",
                headers={"X-Account-Deletion-Token": status_token},
            )
            assert status_response.status_code == 200
            assert status_response.json()["status"] == "completed"
            wrong_status_token = f"{status_token.split('.', 1)[0]}.wrong-secret"
            assert client.get(
                "/api/v1/profile/account/deletion",
                headers={"X-Account-Deletion-Token": wrong_status_token},
            ).status_code == 401
            assert client.get(
                "/api/v1/profile",
                headers={"Authorization": "Bearer signed-token"},
            ).status_code == 403
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_account_deletion_storage_failure_is_safe_and_not_reported_complete(tmp_path, monkeypatch):
    engine, factory = _sqlite_session_factory(f"sqlite:///{tmp_path / 'account-delete-failure.db'}")
    auth_id = uuid.uuid4()
    internal_id = uuid.uuid4()
    request_id = uuid.uuid4()
    with factory() as db:
        db.add_all(
            [
                User(id=internal_id, supabase_user_id=auth_id, email="fail@example.test"),
                AccountDeletionRequest(
                    id=request_id,
                    supabase_user_id=auth_id,
                    supabase_user_id_hash="f" * 64,
                    status_token_hash="e" * 64,
                    internal_user_id=internal_id,
                    storage_buckets=["citizen-documents"],
                    status="pending",
                    current_step="storage_wait",
                    auth_deleted=True,
                ),
            ]
        )
        db.commit()

    class FailedStorage:
        def __init__(self, _settings):
            pass

        def delete_prefix(self, _prefix: str, bucket: str | None = None) -> None:
            raise StorageError("Storage error must not escape to the API.")

    monkeypatch.setattr(deletion_tasks, "SessionLocal", factory)
    monkeypatch.setattr(deletion_tasks, "get_settings", lambda: Settings(
        database_url="sqlite://",
        supabase_url="https://project.example",
        supabase_secret_key="test-secret",
    ))
    monkeypatch.setattr(deletion_tasks, "SupabaseStorageService", FailedStorage)

    try:
        with pytest.raises(Exception):
            deletion_tasks.process_account_deletion.run(str(request_id))
        with factory() as db:
            request = db.get(AccountDeletionRequest, request_id)
            assert request.status == "pending"
            assert request.storage_deleted is False
            assert request.last_error_code == "deletion_step_failed"
            assert db.get(User, internal_id) is not None
    finally:
        engine.dispose()


def test_storage_prefix_cleanup_recurses_only_inside_user_documents(monkeypatch):
    user_id = uuid.uuid4()
    root = f"users/{user_id}/documents"
    deleted: list[list[str]] = []

    class FakeResponse:
        status_code = 200

        def __init__(self, payload=None):
            self.payload = payload

        def json(self):
            return self.payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def post(self, _url, *, json, **_kwargs):
            if json["prefix"] == f"{root}/":
                return FakeResponse([{"name": "doc-a", "metadata": None}])
            if json["prefix"] == f"{root}/doc-a/":
                return FakeResponse([
                    {"name": "a.pdf", "metadata": {"size": 3}},
                    {"name": "..", "metadata": {"size": 3}},
                ])
            return FakeResponse([])

        def request(self, method, _url, *, json, **_kwargs):
            assert method == "DELETE"
            deleted.append(json["prefixes"])
            return FakeResponse()

    monkeypatch.setattr("app.services.storage.httpx.Client", FakeClient)
    storage = SupabaseStorageService(
        Settings(
            supabase_url="https://project.example",
            supabase_secret_key="test-secret",
            supabase_storage_bucket="citizen-documents",
        )
    )
    storage.delete_prefix(root, bucket="citizen-documents")
    assert deleted == [[f"{root}/doc-a/a.pdf"]]
