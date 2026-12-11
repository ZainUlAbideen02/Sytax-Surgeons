"""Enable Supabase row-level security for citizen and opportunity data.

Revision ID: 0005_supabase_rls
Revises: 0004_opportunities
"""

from alembic import op
import sqlalchemy as sa


revision = "0005_supabase_rls"
down_revision = "0004_opportunities"
branch_labels = None
depends_on = None

OWNER_COLUMNS = {
    "users": "id",
    "user_profiles": "user_id",
    "user_locations": "user_id",
    "documents": "user_id",
    "document_extractions": "user_id",
    "chat_conversations": "user_id",
    "document_analyses": "user_id",
    "chat_messages": "user_id",
    "ai_usage_logs": "user_id",
    "audit_events": "user_id",
    "saved_opportunities": "user_id",
}

PUBLIC_READ_PREDICATES = {
    "locations": "true",
    "opportunity_categories": "is_active",
    "opportunities": (
        "verification_status = 'verified' AND EXISTS ("
        "SELECT 1 FROM public.opportunity_categories AS c "
        "WHERE c.id = opportunities.category_id AND c.is_active)"
    ),
    "opportunity_sources": (
        "EXISTS (SELECT 1 FROM public.opportunities AS o "
        "WHERE o.id = opportunity_sources.opportunity_id "
        "AND o.verification_status = 'verified')"
    ),
    "opportunity_locations": (
        "EXISTS (SELECT 1 FROM public.opportunities AS o "
        "WHERE o.id = opportunity_locations.opportunity_id "
        "AND o.verification_status = 'verified')"
    ),
}

ADMIN_TABLES = (
    "locations",
    "opportunity_categories",
    "opportunities",
    "opportunity_sources",
    "opportunity_locations",
    "opportunity_verifications",
    "research_candidates",
)

RLS_TABLES = tuple(dict.fromkeys((*OWNER_COLUMNS, *PUBLIC_READ_PREDICATES, *ADMIN_TABLES)))


def _has_supabase_auth(connection) -> bool:
    return bool(connection.scalar(sa.text("SELECT to_regprocedure('auth.uid()') IS NOT NULL")))


def _create_policy(connection, table: str, name: str, definition: str, schema: str = "public") -> None:
    exists = connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_policies "
            "WHERE schemaname = :schema AND tablename = :table AND policyname = :name)"
        ),
        {"schema": schema, "table": table, "name": name},
    )
    if not exists:
        connection.exec_driver_sql(definition)


def _create_identity_helpers(connection) -> None:
    connection.exec_driver_sql(
        """
        CREATE OR REPLACE FUNCTION public.dastak_0005_current_user_id()
        RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT id FROM public.users
            WHERE supabase_user_id = auth.uid() AND is_active = true
            LIMIT 1
        $$
        """
    )
    connection.exec_driver_sql(
        """
        CREATE OR REPLACE FUNCTION public.dastak_0005_is_admin()
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT EXISTS (
                SELECT 1 FROM public.users
                WHERE supabase_user_id = auth.uid() AND is_active = true
                  AND role::text IN ('admin', 'super_admin')
            )
        $$
        """
    )
    connection.exec_driver_sql("REVOKE ALL ON FUNCTION public.dastak_0005_current_user_id() FROM PUBLIC")
    connection.exec_driver_sql("REVOKE ALL ON FUNCTION public.dastak_0005_is_admin() FROM PUBLIC")
    connection.exec_driver_sql(
        "GRANT EXECUTE ON FUNCTION public.dastak_0005_current_user_id() TO authenticated"
    )
    connection.exec_driver_sql("GRANT EXECUTE ON FUNCTION public.dastak_0005_is_admin() TO authenticated")


def _create_data_policies(connection) -> None:
    for table, column in OWNER_COLUMNS.items():
        _create_policy(
            connection,
            table,
            "dastak_0005_owner_select",
            f"CREATE POLICY dastak_0005_owner_select ON public.{table} "
            f"FOR SELECT TO authenticated USING ({column} = public.dastak_0005_current_user_id())",
        )

    owner = "user_id = public.dastak_0005_current_user_id()"
    for table, actions in {
        "user_profiles": ("INSERT WITH CHECK", "UPDATE USING"),
        "user_locations": ("INSERT WITH CHECK", "UPDATE USING", "DELETE USING"),
    }.items():
        for action in actions:
            verb, clause = action.split(" ", 1)
            definition = f"{clause} ({owner})"
            if verb == "UPDATE":
                definition += f" WITH CHECK ({owner})"
            name = f"dastak_0005_owner_{verb.lower()}"
            _create_policy(
                connection,
                table,
                name,
                f"CREATE POLICY {name} ON public.{table} FOR {verb} "
                f"TO authenticated {definition}",
            )

    for table, predicate in PUBLIC_READ_PREDICATES.items():
        _create_policy(
            connection,
            table,
            "dastak_0005_public_read",
            f"CREATE POLICY dastak_0005_public_read ON public.{table} "
            f"FOR SELECT TO anon, authenticated USING ({predicate})",
        )

    for table in ADMIN_TABLES:
        _create_policy(
            connection,
            table,
            "dastak_0005_admin_manage",
            f"CREATE POLICY dastak_0005_admin_manage ON public.{table} "
            "FOR ALL TO authenticated USING (public.dastak_0005_is_admin()) "
            "WITH CHECK (public.dastak_0005_is_admin())",
        )

    _create_policy(
        connection,
        "saved_opportunities",
        "dastak_0005_owner_insert",
        "CREATE POLICY dastak_0005_owner_insert ON public.saved_opportunities "
        "FOR INSERT TO authenticated WITH CHECK ("
        "user_id = public.dastak_0005_current_user_id() AND EXISTS ("
        "SELECT 1 FROM public.opportunities AS o "
        "WHERE o.id = saved_opportunities.opportunity_id "
        "AND o.verification_status = 'verified'))",
    )
    _create_policy(
        connection,
        "saved_opportunities",
        "dastak_0005_owner_delete",
        "CREATE POLICY dastak_0005_owner_delete ON public.saved_opportunities "
        "FOR DELETE TO authenticated USING (user_id = public.dastak_0005_current_user_id())",
    )


def _grant_api_access(connection) -> None:
    connection.exec_driver_sql("GRANT USAGE ON SCHEMA public TO anon, authenticated")
    for table in PUBLIC_READ_PREDICATES:
        connection.exec_driver_sql(
            f"GRANT SELECT ON public.{table} TO anon, authenticated"
        )
    for table in OWNER_COLUMNS:
        connection.exec_driver_sql(f"GRANT SELECT ON public.{table} TO authenticated")
    for table, privileges in {
        "user_profiles": "INSERT, UPDATE",
        "user_locations": "INSERT, UPDATE, DELETE",
        "saved_opportunities": "INSERT, DELETE",
    }.items():
        connection.exec_driver_sql(
            f"GRANT {privileges} ON public.{table} TO authenticated"
        )
    for table in ADMIN_TABLES:
        connection.exec_driver_sql(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO authenticated"
        )


def _create_storage_policies(connection) -> None:
    if not connection.scalar(sa.text("SELECT to_regclass('storage.objects') IS NOT NULL")):
        return
    storage_state = connection.execute(
        sa.text(
            "SELECT c.relrowsecurity, pg_get_userbyid(c.relowner) = current_user "
            "FROM pg_class AS c WHERE c.oid = to_regclass('storage.objects')"
        )
    ).first()
    if storage_state is None:
        return
    rls_enabled, is_owner = storage_state
    # Supabase owns storage.objects under a separate role. Do not attempt DDL on
    # its managed table when running as the project's session-pooler DB role.
    # Supabase creates this table with RLS enabled; this app accesses documents
    # through its backend-only service key and private bucket.
    if not is_owner:
        if not rls_enabled:
            raise RuntimeError("Supabase storage.objects must have RLS enabled by its owner")
        return
    if not rls_enabled:
        connection.exec_driver_sql("ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY")
    own_path = (
        "bucket_id = 'citizen-documents' "
        "AND (storage.foldername(name))[1] = 'users' "
        "AND (storage.foldername(name))[2] = public.dastak_0005_current_user_id()::text "
        "AND (storage.foldername(name))[3] = 'documents'"
    )
    for name, action, clause in (
        ("dastak_0005_citizen_documents_select_own", "SELECT", f"USING ({own_path})"),
        ("dastak_0005_citizen_documents_insert_own", "INSERT", f"WITH CHECK ({own_path})"),
        (
            "dastak_0005_citizen_documents_update_own",
            "UPDATE",
            f"USING ({own_path}) WITH CHECK ({own_path})",
        ),
        ("dastak_0005_citizen_documents_delete_own", "DELETE", f"USING ({own_path})"),
    ):
        _create_policy(
            connection,
            "objects",
            name,
            f"CREATE POLICY {name} ON storage.objects FOR {action} "
            f"TO authenticated {clause}",
            schema="storage",
        )


def upgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name != "postgresql" or not _has_supabase_auth(connection):
        return

    _create_identity_helpers(connection)
    for table in RLS_TABLES:
        connection.exec_driver_sql(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    _create_data_policies(connection)
    _create_storage_policies(connection)
    _grant_api_access(connection)


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name != "postgresql" or not _has_supabase_auth(connection):
        return

    for table in OWNER_COLUMNS:
        connection.exec_driver_sql(f"DROP POLICY IF EXISTS dastak_0005_owner_select ON public.{table}")
    for table, policies in {
        "user_profiles": ("dastak_0005_owner_insert", "dastak_0005_owner_update"),
        "user_locations": (
            "dastak_0005_owner_insert",
            "dastak_0005_owner_update",
            "dastak_0005_owner_delete",
        ),
        "saved_opportunities": ("dastak_0005_owner_insert", "dastak_0005_owner_delete"),
    }.items():
        for policy in policies:
            connection.exec_driver_sql(f"DROP POLICY IF EXISTS {policy} ON public.{table}")
    for table in PUBLIC_READ_PREDICATES:
        connection.exec_driver_sql(f"DROP POLICY IF EXISTS dastak_0005_public_read ON public.{table}")
    for table in ADMIN_TABLES:
        connection.exec_driver_sql(f"DROP POLICY IF EXISTS dastak_0005_admin_manage ON public.{table}")

    storage_state = connection.execute(
        sa.text(
            "SELECT pg_get_userbyid(c.relowner) = current_user "
            "FROM pg_class AS c WHERE c.oid = to_regclass('storage.objects')"
        )
    ).first()
    if storage_state is not None and storage_state[0]:
        for policy in (
            "dastak_0005_citizen_documents_select_own",
            "dastak_0005_citizen_documents_insert_own",
            "dastak_0005_citizen_documents_update_own",
            "dastak_0005_citizen_documents_delete_own",
        ):
            connection.exec_driver_sql(f"DROP POLICY IF EXISTS {policy} ON storage.objects")

    # Keep RLS enabled after removing this revision's policies. The fail-closed
    # rollback must never disable RLS that may have existed before this revision.
    connection.exec_driver_sql("DROP FUNCTION IF EXISTS public.dastak_0005_is_admin()")
    connection.exec_driver_sql("DROP FUNCTION IF EXISTS public.dastak_0005_current_user_id()")
