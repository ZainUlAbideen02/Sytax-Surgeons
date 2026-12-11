from dataclasses import dataclass
import hashlib
import io
import logging
import os
import re
import uuid
from urllib.parse import quote

import fitz
import httpx
from PIL import Image, UnidentifiedImageError

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

ALLOWED_DOCUMENT_TYPES: dict[str, tuple[str, ...]] = {
    "application/pdf": (".pdf",),
    "image/png": (".png",),
    "image/jpeg": (".jpg", ".jpeg"),
    "image/webp": (".webp",),
}

MIME_BY_EXTENSION: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


class FileValidationError(ValueError):
    """Raised when an uploaded file fails size, MIME, or magic-byte verification."""


class StorageError(RuntimeError):
    """Raised when Supabase private storage configuration or request fails."""


@dataclass
class ValidatedUpload:
    original_filename: str
    mime_type: str
    extension: str
    file_size: int
    sha256_checksum: str
    page_count: int | None
    data: bytes


def sanitize_filename(filename: str | None) -> str:
    base = os.path.basename(filename or "document").strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not cleaned:
        return "document"
    return cleaned[:180]


def _detect_magic_mime(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_upload_file(
    *,
    filename: str | None,
    declared_content_type: str | None,
    data: bytes,
    settings: Settings | None = None,
) -> ValidatedUpload:
    cfg = settings or get_settings()
    if not data:
        raise FileValidationError("Uploaded file is empty.")

    file_size = len(data)
    if file_size > cfg.max_upload_bytes:
        raise FileValidationError(
            f"File size exceeds the maximum allowed limit of {cfg.max_upload_size_mb} MB."
        )

    detected_mime = _detect_magic_mime(data)
    if not detected_mime or detected_mime not in ALLOWED_DOCUMENT_TYPES:
        raise FileValidationError(
            "Unsupported file signature. Only genuine PDF, PNG, JPG, and WebP files are accepted."
        )

    safe_name = sanitize_filename(filename)
    _, ext = os.path.splitext(safe_name.lower())
    if ext and ext in MIME_BY_EXTENSION and MIME_BY_EXTENSION[ext] != detected_mime:
        raise FileValidationError(
            "File extension does not match the actual file contents."
        )

    normalized_declared = (declared_content_type or "").split(";")[0].strip().lower()
    if normalized_declared and normalized_declared != "application/octet-stream":
        # Allow image/jpg alias for image/jpeg
        if normalized_declared == "image/jpg":
            normalized_declared = "image/jpeg"
        if normalized_declared != detected_mime:
            raise FileValidationError(
                "Declared MIME type does not match the actual file contents."
            )

    canonical_ext = ALLOWED_DOCUMENT_TYPES[detected_mime][0].lstrip(".")
    page_count: int | None = None

    if detected_mime == "application/pdf":
        try:
            with fitz.open(stream=data, filetype="pdf") as pdf_doc:
                if pdf_doc.is_encrypted:
                    raise FileValidationError(
                        "Password-protected PDFs are not supported. Please upload an unlocked PDF."
                    )
                page_count = pdf_doc.page_count
        except FileValidationError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise FileValidationError("Invalid or corrupted PDF file.") from exc

        if page_count < 1:
            raise FileValidationError("PDF contains no readable pages.")
        if page_count > cfg.max_pdf_pages:
            raise FileValidationError(
                f"PDF exceeds the maximum limit of {cfg.max_pdf_pages} pages."
            )
    else:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
        except (UnidentifiedImageError, Exception) as exc:  # noqa: BLE001
            raise FileValidationError("Invalid or corrupted image file.") from exc

    checksum = hashlib.sha256(data).hexdigest()
    return ValidatedUpload(
        original_filename=safe_name,
        mime_type=detected_mime,
        extension=canonical_ext,
        file_size=file_size,
        sha256_checksum=checksum,
        page_count=page_count,
        data=data,
    )


def generate_storage_path(user_id: uuid.UUID, extension: str) -> str:
    """Generate an unpredictable private storage path isolated to the owning user."""
    return f"users/{user_id}/documents/{uuid.uuid4()}/{uuid.uuid4()}.{extension.lstrip('.')}"


class SupabaseStorageService:
    """Backend-only Supabase private Storage REST client."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.supabase_url.strip() and self.settings.supabase_secret_key.strip())

    @property
    def base_url(self) -> str:
        return f"{self.settings.supabase_url.strip().rstrip('/')}/storage/v1"

    @property
    def bucket(self) -> str:
        return self.settings.supabase_storage_bucket.strip() or "citizen-documents"

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        key = self.settings.supabase_secret_key.strip()
        headers = {
            "Authorization": f"Bearer {key}",
            "apikey": key,
        }
        if extra:
            headers.update(extra)
        return headers

    def ensure_configured(self) -> None:
        if not self.is_configured:
            raise StorageError(
                "Supabase Storage is not configured. Set SUPABASE_URL and SUPABASE_SECRET_KEY."
            )

    def ensure_private_bucket(self) -> None:
        self.ensure_configured()
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(f"{self.base_url}/bucket/{self.bucket}", headers=self._headers())
                if resp.status_code == 200:
                    bucket_info = resp.json()
                    if bucket_info.get("public") is True:
                        raise StorageError(
                            f"Bucket '{self.bucket}' must be private, not public."
                        )
                    return
                if resp.status_code in (400, 404):
                    create_resp = client.post(
                        f"{self.base_url}/bucket",
                        headers=self._headers({"Content-Type": "application/json"}),
                        json={"id": self.bucket, "name": self.bucket, "public": False},
                    )
                    if create_resp.status_code in (200, 201):
                        return
                    raise StorageError(
                        f"Failed to create private storage bucket (status {create_resp.status_code})."
                    )
                raise StorageError(
                    f"Unable to verify storage bucket (status {resp.status_code})."
                )
        except httpx.HTTPError as exc:
            logger.warning("Supabase bucket check error: %s", type(exc).__name__)
            raise StorageError("Unable to reach Supabase Storage service.") from exc

    def check_health(self) -> tuple[bool, str | None]:
        if not self.is_configured:
            return False, "Supabase Storage credentials not configured"
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/bucket/{self.bucket}", headers=self._headers())
                if resp.status_code == 200:
                    if resp.json().get("public") is True:
                        return False, "Citizen documents bucket is misconfigured as public"
                    return True, None
                return False, f"Bucket check returned status {resp.status_code}"
        except httpx.HTTPError as exc:
            return False, f"Storage unreachable ({type(exc).__name__})"

    def upload_bytes(self, storage_path: str, data: bytes, content_type: str) -> None:
        self.ensure_private_bucket()
        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(
                    f"{self.base_url}/object/{self.bucket}/{storage_path}",
                    headers=self._headers(
                        {"Content-Type": content_type, "x-upsert": "false"}
                    ),
                    content=data,
                )
                if resp.status_code not in (200, 201):
                    logger.warning("Supabase upload failed with status %s", resp.status_code)
                    raise StorageError("Failed to upload document to private storage.")
        except httpx.HTTPError as exc:
            logger.warning("Supabase upload HTTP error: %s", type(exc).__name__)
            raise StorageError("Storage upload failed due to a network error.") from exc

    def download_bytes(self, storage_path: str) -> bytes:
        self.ensure_configured()
        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.get(
                    f"{self.base_url}/object/{self.bucket}/{storage_path}",
                    headers=self._headers(),
                )
                if resp.status_code != 200:
                    raise StorageError("Failed to retrieve document from private storage.")
                return resp.content
        except httpx.HTTPError as exc:
            logger.warning("Supabase download HTTP error: %s", type(exc).__name__)
            raise StorageError("Storage retrieval failed due to a network error.") from exc

    def create_signed_url(self, storage_path: str, expires_in_seconds: int | None = None) -> str:
        self.ensure_configured()
        ttl = expires_in_seconds or self.settings.supabase_signed_url_ttl_seconds
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{self.base_url}/object/sign/{self.bucket}/{storage_path}",
                    headers=self._headers({"Content-Type": "application/json"}),
                    json={"expiresIn": ttl},
                )
                if resp.status_code != 200:
                    raise StorageError("Failed to generate temporary document link.")
                signed_path = resp.json().get("signedURL") or resp.json().get("signedUrl")
                if not signed_path:
                    raise StorageError("Storage did not return a signed URL.")
                if signed_path.startswith("http://") or signed_path.startswith("https://"):
                    return signed_path
                return f"{self.base_url}{signed_path}" if signed_path.startswith("/") else f"{self.base_url}/{signed_path}"
        except httpx.HTTPError as exc:
            logger.warning("Supabase signed URL HTTP error: %s", type(exc).__name__)
            raise StorageError("Unable to create temporary document access link.") from exc

    def list_object_paths(self, prefix: str, bucket: str | None = None) -> list[str]:
        """List files recursively under a Storage prefix, including nested folders."""
        self.ensure_configured()
        root = prefix.strip("/")
        if not root or any(part in (".", "..") for part in root.split("/")):
            raise StorageError("Invalid storage prefix.")
        bucket_name = bucket.strip() if bucket and bucket.strip() else self.bucket
        files: set[str] = set()
        pending = [root]
        visited: set[str] = set()

        try:
            with httpx.Client(timeout=30.0) as client:
                while pending:
                    folder = pending.pop()
                    if folder in visited:
                        continue
                    visited.add(folder)
                    offset = 0
                    while True:
                        response = client.post(
                            f"{self.base_url}/object/list/{quote(bucket_name, safe='')}",
                            headers=self._headers({"Content-Type": "application/json"}),
                            json={
                                "prefix": f"{folder}/",
                                "limit": 1000,
                                "offset": offset,
                                "sortBy": {"column": "name", "order": "asc"},
                            },
                        )
                        if response.status_code == 404:
                            break
                        if response.status_code != 200:
                            raise StorageError("Failed to list private storage objects.")
                        try:
                            entries = response.json()
                        except ValueError as exc:
                            raise StorageError("Storage returned an invalid object listing.") from exc
                        if not isinstance(entries, list):
                            raise StorageError("Storage returned an invalid object listing.")

                        for entry in entries:
                            if not isinstance(entry, dict):
                                continue
                            name = entry.get("name")
                            if not isinstance(name, str) or not name or name.startswith("/"):
                                continue
                            segments = name.split("/")
                            if any(segment in ("", ".", "..") for segment in segments):
                                continue
                            if name.startswith(f"{root}/"):
                                object_path = name
                            else:
                                relative_folder = folder[len(root) :].strip("/")
                                if relative_folder and (
                                    name == relative_folder or name.startswith(f"{relative_folder}/")
                                ):
                                    object_path = f"{root}/{name}"
                                else:
                                    object_path = f"{folder}/{name}"
                            if not object_path.startswith(f"{root}/"):
                                continue
                            if entry.get("metadata") is None:
                                pending.append(object_path)
                            else:
                                files.add(object_path)

                        if len(entries) < 1000:
                            break
                        offset += len(entries)
        except httpx.HTTPError as exc:
            logger.warning("Supabase storage listing HTTP error: %s", type(exc).__name__)
            raise StorageError("Storage object listing failed due to a network error.") from exc

        return sorted(files)

    def delete_objects(self, storage_paths: list[str], bucket: str | None = None) -> None:
        """Remove exact object paths in bounded batches; missing paths are idempotent."""
        self.ensure_configured()
        bucket_name = bucket.strip() if bucket and bucket.strip() else self.bucket
        safe_paths = [
            path.strip("/")
            for path in storage_paths
            if path.strip("/") and not any(part in (".", "..") for part in path.strip("/").split("/"))
        ]
        if not safe_paths:
            return
        try:
            with httpx.Client(timeout=15.0) as client:
                for start in range(0, len(safe_paths), 500):
                    resp = client.request(
                        "DELETE",
                        f"{self.base_url}/object/{quote(bucket_name, safe='')}",
                        headers=self._headers({"Content-Type": "application/json"}),
                        json={"prefixes": safe_paths[start : start + 500]},
                    )
                    if resp.status_code not in (200, 204, 404):
                        raise StorageError("Failed to delete document from storage.")
        except httpx.HTTPError as exc:
            logger.warning("Supabase delete HTTP error: %s", type(exc).__name__)
            raise StorageError("Storage deletion failed due to a network error.") from exc

    def delete_prefix(self, prefix: str, bucket: str | None = None) -> None:
        """Delete all files below a private prefix. Re-running after partial work is safe."""
        self.delete_objects(self.list_object_paths(prefix, bucket=bucket), bucket=bucket)

    def delete_object(self, storage_path: str) -> None:
        self.delete_objects([storage_path])
