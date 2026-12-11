"""Insert PBS 2023 divisions and place census districts beneath them.

Revision ID: 0007_location_divisions
Revises: 0006_locations_census_2023
"""

import csv
import hashlib
from pathlib import Path
import re
import uuid

from alembic import op
import sqlalchemy as sa


revision = "0007_location_divisions"
down_revision = "0006_locations_census_2023"
branch_labels = None
depends_on = None

SOURCE = Path(__file__).resolve().parent.parent / "data" / "pakistan_locations_census_2023.csv"
PROVINCES = {
    "Punjab": ("PK-PB", 9),
    "Sindh": ("PK-SD", 6),
    "Khyber Pakhtunkhwa": ("PK-KP", 7),
    "Balochistan": ("PK-BA", 8),
    "Islamabad Capital Territory": ("PK-ICT", 0),
}


def _read_rows() -> list[dict[str, str]]:
    with SOURCE.open(encoding="utf-8-sig", newline="") as source_file:
        rows = list(csv.DictReader(source_file))
    required = {"province", "division", "district", "unit", "type"}
    if not rows or set(rows[0]) != required or len(rows) != 591:
        raise RuntimeError("Unexpected PBS 2023 locations CSV")

    district_divisions: dict[tuple[str, str], str | None] = {}
    divisions: set[tuple[str, str]] = set()
    for row in rows:
        province = row["province"].strip()
        division = row["division"].strip()
        district = row["district"].strip()
        if province not in PROVINCES or not district:
            raise RuntimeError("PBS location row has an unexpected province or empty district")
        if province == "Islamabad Capital Territory":
            if division:
                raise RuntimeError("Islamabad CSV rows should not invent a division")
            normalized_division = None
        else:
            if not division:
                raise RuntimeError(f"PBS division is missing for {province}/{district}")
            normalized_division = division
            divisions.add((province, division))
        district_key = (province, district)
        previous = district_divisions.setdefault(district_key, normalized_division)
        if previous != normalized_division:
            raise RuntimeError(f"District is assigned to multiple divisions: {district_key}")

    counts = {
        province: len({division for current_province, division in divisions if current_province == province})
        for province in PROVINCES
    }
    for province, (_, expected) in PROVINCES.items():
        if counts[province] != expected:
            raise RuntimeError(
                f"Unexpected division count for {province}: {counts[province]} (expected {expected})"
            )
    if len(divisions) != 30:
        raise RuntimeError(f"Expected 30 PBS 2023 divisions; found {len(divisions)}")
    return rows


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-").upper()


def _division_code(province_code: str, division: str) -> str:
    code = f"{province_code}-V-{_slug(division)}"
    if len(code) > 40:
        digest = hashlib.sha256(division.encode("utf-8")).hexdigest()[:12].upper()
        code = f"{province_code}-V-{digest}"
    return code


def _district_code(province_code: str, district: str) -> str:
    slug = _slug(district)
    code = f"{province_code}-D-{slug}"
    if len(code) > 40:
        digest = hashlib.sha256(district.encode("utf-8")).hexdigest()[:12].upper()
        code = f"{province_code}-D-{digest}"
    return code


def _stable_id(code: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://dastak.pk/locations/census-2023/{code}"))


def _uuid_expression(connection, parameter: str) -> str:
    return f"CAST(:{parameter} AS uuid)" if connection.dialect.name == "postgresql" else f":{parameter}"


def _kind_expression(connection, parameter: str) -> str:
    return f"CAST(:{parameter} AS locationkind)" if connection.dialect.name == "postgresql" else f":{parameter}"


def _display_name(name: str) -> str:
    return " ".join(part[:1].upper() + part[1:].lower() for part in name.split())


def _insert_division(connection, *, code: str, parent_id: str, name: str) -> str:
    location_id = _stable_id(code)
    connection.execute(
        sa.text(
            "INSERT INTO locations (id, name, code, kind, parent_id) "
            f"VALUES ({_uuid_expression(connection, 'id')}, :name, :code, "
            f"{_kind_expression(connection, 'kind')}, {_uuid_expression(connection, 'parent_id')})"
        ),
        {
            "id": location_id,
            "name": name,
            "code": code,
            "kind": "division",
            "parent_id": parent_id,
        },
    )
    return location_id


def _insert_divisions(connection, rows: list[dict[str, str]]) -> None:
    if not rows:
        return
    connection.execute(
        sa.text(
            "INSERT INTO locations (id, name, code, kind, parent_id) "
            f"VALUES ({_uuid_expression(connection, 'id')}, :name, :code, "
            f"{_kind_expression(connection, 'kind')}, {_uuid_expression(connection, 'parent_id')})"
        ),
        rows,
    )


def _find_or_create_division(connection, *, code: str, parent_id: str, name: str) -> str:
    row = connection.execute(
        sa.text("SELECT id, name, parent_id FROM locations WHERE code = :code"),
        {"code": code},
    ).first()
    if row is not None:
        if row.name != name or str(row.parent_id) != str(parent_id):
            raise RuntimeError(f"Existing location code has unexpected division data: {code}")
        return row.id
    parent_expression = _uuid_expression(connection, "parent_id")
    kind_expression = _kind_expression(connection, "kind")
    existing = connection.execute(
        sa.text(
            "SELECT id FROM locations "
            f"WHERE parent_id = {parent_expression} AND name = :name AND kind = {kind_expression}"
        ),
        {"parent_id": parent_id, "name": name, "kind": "division"},
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    return _insert_division(connection, code=code, parent_id=parent_id, name=name)


def _division_records(rows: list[dict[str, str]]):
    return sorted(
        {
            (row["province"].strip(), row["division"].strip())
            for row in rows
            if row["division"].strip()
        }
    )


def _district_records(rows: list[dict[str, str]]):
    return sorted(
        {
            (row["province"].strip(), row["division"].strip(), row["district"].strip())
            for row in rows
            if row["division"].strip()
        }
    )


def upgrade() -> None:
    connection = op.get_bind()
    indexes = {index["name"] for index in sa.inspect(connection).get_indexes("locations")}
    if "ix_locations_parent_name" in indexes:
        op.drop_index("ix_locations_parent_name", table_name="locations")
    if "ix_locations_parent_kind_name" not in indexes:
        op.create_index(
            "ix_locations_parent_kind_name",
            "locations",
            ["parent_id", "kind", "name"],
            unique=True,
        )
    if connection.dialect.name == "postgresql":
        # PostgreSQL requires a transaction boundary before using a new enum value.
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE locationkind ADD VALUE IF NOT EXISTS 'division'")

    rows = _read_rows()
    province_codes = {code for code, _ in PROVINCES.values()}
    parent_locations = dict(
        connection.execute(
            sa.text("SELECT code, id FROM locations WHERE code IN :codes").bindparams(
                sa.bindparam("codes", expanding=True)
            ),
            {"codes": sorted(province_codes)},
        ).all()
    )
    missing = province_codes - parent_locations.keys()
    if missing:
        raise RuntimeError(f"Missing province locations for divisions: {', '.join(sorted(missing))}")

    existing_locations = connection.execute(
        sa.text("SELECT id, name, code, kind, parent_id FROM locations")
    ).all()
    ids_by_code: dict[str, str] = {}
    ids_by_identity: dict[tuple[str | None, str, str], str] = {}
    for location in existing_locations:
        location_id = str(location.id)
        if location.code:
            ids_by_code[location.code] = location_id
        ids_by_identity[(
            str(location.parent_id) if location.parent_id is not None else None,
            location.name,
            str(location.kind),
        )] = location_id

    division_ids: dict[tuple[str, str], str] = {}
    new_divisions: list[dict[str, str]] = []
    for province, division in _division_records(rows):
        province_code = PROVINCES[province][0]
        division_name = _display_name(division)
        division_code = _division_code(province_code, division)
        parent_id = str(parent_locations[province_code])
        existing_id = ids_by_code.get(division_code)
        if existing_id is not None:
            existing = next(item for item in existing_locations if str(item.id) == existing_id)
            if existing.name != division_name or str(existing.parent_id) != parent_id:
                raise RuntimeError(f"Existing location code has unexpected division data: {division_code}")
        else:
            existing_id = ids_by_identity.get((parent_id, division_name, "division"))
        if existing_id is None:
            existing_id = _stable_id(division_code)
            new_divisions.append(
                {"id": existing_id, "name": division_name, "code": division_code, "kind": "division", "parent_id": parent_id}
            )
        ids_by_code[division_code] = existing_id
        ids_by_identity[(parent_id, division_name, "division")] = existing_id
        division_ids[(province, division)] = existing_id
    _insert_divisions(connection, new_divisions)

    district_updates: list[dict[str, str]] = []
    for province, division, district in _district_records(rows):
        province_code = PROVINCES[province][0]
        district_code = _district_code(province_code, district)
        district_id = ids_by_code.get(district_code)
        if district_id is None:
            raise RuntimeError(f"Missing district seeded by migration 0006: {district_code}")
        district_updates.append(
            {"parent_id": division_ids[(province, division)], "district_id": district_id}
        )
    if district_updates:
        connection.execute(
            sa.text(
                f"UPDATE locations SET parent_id = {_uuid_expression(connection, 'parent_id')} "
                f"WHERE id = {_uuid_expression(connection, 'district_id')}"
            ),
            district_updates,
        )


def downgrade() -> None:
    connection = op.get_bind()
    rows = _read_rows()
    division_codes = {
        _division_code(PROVINCES[province][0], division)
        for province, division in _division_records(rows)
    }
    division_locations = list(
        connection.execute(
            sa.text("SELECT id, code FROM locations WHERE code IN :codes").bindparams(
                sa.bindparam("codes", expanding=True)
            ),
            {"codes": sorted(division_codes)},
        ).all()
    )
    division_ids = [row.id for row in division_locations]
    if division_ids:
        for table_name in ("user_locations", "opportunity_locations"):
            if table_name not in sa.inspect(connection).get_table_names():
                continue
            referenced = connection.execute(
                sa.text(
                    f"SELECT 1 FROM {table_name} WHERE location_id IN :ids LIMIT 1"
                ).bindparams(sa.bindparam("ids", expanding=True)),
                {"ids": division_ids},
            ).first()
            if referenced is not None:
                raise RuntimeError(
                    f"Cannot downgrade locations: {table_name} contains division references"
                )

    for province, division, district in _district_records(rows):
        province_code = PROVINCES[province][0]
        district_code = _district_code(province_code, district)
        province_id = connection.execute(
            sa.text("SELECT id FROM locations WHERE code = :code"),
            {"code": province_code},
        ).scalar_one()
        district_id = connection.execute(
            sa.text("SELECT id FROM locations WHERE code = :code"),
            {"code": district_code},
        ).scalar_one()
        connection.execute(
            sa.text(
                f"UPDATE locations SET parent_id = {_uuid_expression(connection, 'parent_id')} "
                f"WHERE id = {_uuid_expression(connection, 'district_id')}"
            ),
            {"parent_id": province_id, "district_id": district_id},
        )
    connection.execute(
        sa.text("DELETE FROM locations WHERE code IN :codes").bindparams(
            sa.bindparam("codes", expanding=True)
        ),
        {"codes": sorted(division_codes)},
    )
    indexes = {index["name"] for index in sa.inspect(connection).get_indexes("locations")}
    if "ix_locations_parent_kind_name" in indexes:
        op.drop_index("ix_locations_parent_kind_name", table_name="locations")
    if "ix_locations_parent_name" not in indexes:
        op.create_index(
            "ix_locations_parent_name",
            "locations",
            ["parent_id", "name"],
            unique=True,
        )
    # The PostgreSQL enum value is intentionally retained because PostgreSQL does
    # not support removing enum labels safely; the old application ignores unused labels.
