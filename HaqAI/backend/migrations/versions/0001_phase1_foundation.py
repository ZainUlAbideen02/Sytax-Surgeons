"""Create Phase 1 users, profiles, locations, and preferences."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_phase1_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)
    role = postgresql.ENUM(
        "citizen", "admin", "super_admin", name="userrole", create_type=False
    )
    location_kind = postgresql.ENUM(
        "country",
        "federal",
        "province",
        "territory",
        "district",
        "tehsil",
        name="locationkind",
        create_type=False,
    )
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        uuid = sa.String(36)
    else:
        role.create(bind, checkfirst=True)
        location_kind.create(bind, checkfirst=True)
    op.create_table("users", sa.Column("id", uuid, primary_key=True), sa.Column("email", sa.String(320), nullable=False), sa.Column("password_hash", sa.String(255), nullable=False), sa.Column("role", role, nullable=False), sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()), sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table("user_profiles", sa.Column("id", uuid, primary_key=True), sa.Column("user_id", uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True), sa.Column("display_name", sa.String(120)), sa.Column("preferred_language", sa.String(10), nullable=False, server_default="ur"), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()), sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_table("locations", sa.Column("id", uuid, primary_key=True), sa.Column("name", sa.String(160), nullable=False), sa.Column("code", sa.String(40), nullable=False, unique=True), sa.Column("kind", location_kind, nullable=False), sa.Column("parent_id", uuid, sa.ForeignKey("locations.id", ondelete="CASCADE")))
    op.create_index("ix_locations_parent_name", "locations", ["parent_id", "name"], unique=True)
    op.create_table("user_locations", sa.Column("user_id", uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True), sa.Column("location_id", uuid, sa.ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True), sa.Column("location_type", sa.String(20), nullable=False, server_default="home"))
    locations = [("Pakistan", "PK", "country", None), ("Federal / Nationwide", "PK-FED", "federal", "PK"), ("Islamabad Capital Territory", "PK-ICT", "territory", "PK"), ("Punjab", "PK-PB", "province", "PK"), ("Sindh", "PK-SD", "province", "PK"), ("Khyber Pakhtunkhwa", "PK-KP", "province", "PK"), ("Balochistan", "PK-BA", "province", "PK"), ("Azad Jammu and Kashmir", "PK-AJK", "territory", "PK"), ("Gilgit-Baltistan", "PK-GB", "territory", "PK")]
    conn = op.get_bind()
    ids = {}
    import uuid as uuid_lib
    for name, code, kind, parent_code in locations:
        ids[code] = str(uuid_lib.uuid4())
        conn.execute(sa.text("INSERT INTO locations (id, name, code, kind, parent_id) VALUES (:id, :name, :code, :kind, :parent_id)"), {"id": ids[code], "name": name, "code": code, "kind": kind, "parent_id": ids.get(parent_code)})


def downgrade() -> None:
    op.drop_table("user_locations")
    op.drop_index("ix_locations_parent_name", table_name="locations")
    op.drop_table("locations")
    op.drop_table("user_profiles")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
    # Keep enum types on downgrade because this migration can safely reuse types
    # that already existed in the Supabase schema before the application tables.
