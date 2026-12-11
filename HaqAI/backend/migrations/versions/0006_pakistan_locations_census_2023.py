"""Seed Pakistan census 2023 district and tehsil-level locations.

Revision ID: 0006_locations_census_2023
Revises: 0005_supabase_rls

The source is documented in backend/migrations/data/README.md. It contains only
PBS 2023 census geography for Punjab, Sindh, Khyber Pakhtunkhwa, Balochistan,
and Islamabad Capital Territory. Every unit stays under its 2023 census
district; later district changes are intentionally not applied.
"""

import csv
import hashlib
from pathlib import Path
import re
import uuid

from alembic import op
import sqlalchemy as sa


revision = "0006_locations_census_2023"
down_revision = "0005_supabase_rls"
branch_labels = None
depends_on = None

SOURCE = Path(__file__).resolve().parent.parent / "data" / "pakistan_locations_census_2023.csv"

PROVINCES = {
    "Punjab": ("PK-PB", 36, 146),
    "Sindh": ("PK-SD", 30, 138),
    "Khyber Pakhtunkhwa": ("PK-KP", 35, 148),
    "Balochistan": ("PK-BA", 34, 158),
    "Islamabad Capital Territory": ("PK-ICT", 1, 1),
}


def _read_and_validate_rows() -> list[dict[str, str]]:
    with SOURCE.open(encoding="utf-8-sig", newline="") as source_file:
        rows = list(csv.DictReader(source_file))

    required = {"province", "division", "district", "unit", "type"}
    if not rows or set(rows[0]) != required:
        raise RuntimeError("Unexpected 2023 location CSV schema")
    if len(rows) != 591:
        raise RuntimeError(f"Expected 591 census 2023 units; found {len(rows)}")

    identities: set[tuple[str, str, str, str]] = set()
    location_names: set[tuple[str, str, str]] = set()
    allowed_types = {"tehsil", "taluka", "sub-division", "sub-tehsil", "de-excluded area"}
    for row in rows:
        if not all(row[column].strip() for column in ("province", "district", "unit", "type")):
            raise RuntimeError("Census 2023 location CSV contains an empty required value")
        if row["province"] not in PROVINCES:
            raise RuntimeError(f"Unexpected census province: {row['province']}")
        if row["type"] not in allowed_types:
            raise RuntimeError(f"Unexpected census unit type: {row['type']}")
        identity = (row["province"], row["district"], row["unit"], row["type"])
        if identity in identities:
            raise RuntimeError(f"Duplicate census 2023 unit: {identity}")
        identities.add(identity)
        location_name = (row["province"], row["district"], row["unit"])
        if location_name in location_names:
            raise RuntimeError(f"Duplicate location name under one census district: {location_name}")
        location_names.add(location_name)

    for province, (_, expected_districts, expected_units) in PROVINCES.items():
        provincial_rows = [row for row in rows if row["province"] == province]
        district_count = len({row["district"] for row in provincial_rows})
        if (district_count, len(provincial_rows)) != (expected_districts, expected_units):
            raise RuntimeError(
                f"Unexpected {province} census totals: "
                f"{district_count} districts, {len(provincial_rows)} units"
            )

    return rows


def _slug(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    if not normalized:
        raise RuntimeError(f"Cannot create a location code for {value!r}")
    return normalized.upper()


def _district_code(province_code: str, district: str) -> str:
    code = f"{province_code}-D-{_slug(district)}"
    if len(code) > 40:
        digest = hashlib.sha256(district.encode("utf-8")).hexdigest()[:12].upper()
        code = f"{province_code}-D-{digest}"
    return code


def _unit_code(province_code: str, district: str, unit: str, unit_type: str) -> str:
    digest = hashlib.sha256(
        "\x1f".join((district, unit, unit_type)).encode("utf-8")
    ).hexdigest()[:12].upper()
    return f"{province_code}-T-{digest}"


def _stable_id(code: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://dastak.pk/locations/census-2023/{code}"))


def _location_kind_expression(connection, parameter: str) -> str:
    if connection.dialect.name == "postgresql":
        return f"CAST(:{parameter} AS locationkind)"
    return f":{parameter}"


def _uuid_expression(connection, parameter: str) -> str:
    if connection.dialect.name == "postgresql":
        return f"CAST(:{parameter} AS uuid)"
    return f":{parameter}"


def _find_location(connection, *, code: str, parent_id: str, name: str, kind: str):
    existing = connection.execute(
        sa.text("SELECT id FROM locations WHERE code = :code"), {"code": code}
    ).first()
    if existing:
        return existing[0]

    kind_expression = _location_kind_expression(connection, "kind")
    parent_expression = _uuid_expression(connection, "parent_id")
    return connection.execute(
        sa.text(
            "SELECT id FROM locations "
            f"WHERE parent_id = {parent_expression} AND name = :name AND kind = {kind_expression}"
        ),
        {"parent_id": parent_id, "name": name, "kind": kind},
    ).scalar_one_or_none()


def _insert_location(connection, *, code: str, parent_id: str, name: str, kind: str) -> str:
    location_id = _stable_id(code)
    id_expression = _uuid_expression(connection, "id")
    parent_expression = _uuid_expression(connection, "parent_id")
    kind_expression = _location_kind_expression(connection, "kind")
    connection.execute(
        sa.text(
            "INSERT INTO locations (id, name, code, kind, parent_id) "
            f"VALUES ({id_expression}, :name, :code, {kind_expression}, {parent_expression})"
        ),
        {"id": location_id, "name": name, "code": code, "kind": kind, "parent_id": parent_id},
    )
    return location_id


def _insert_locations(connection, rows: list[dict[str, str]]) -> None:
    if not rows:
        return
    id_expression = _uuid_expression(connection, "id")
    parent_expression = _uuid_expression(connection, "parent_id")
    kind_expression = _location_kind_expression(connection, "kind")
    connection.execute(
        sa.text(
            "INSERT INTO locations (id, name, code, kind, parent_id) "
            f"VALUES ({id_expression}, :name, :code, {kind_expression}, {parent_expression})"
        ),
        rows,
    )


def _display_name(name: str) -> str:
    return " ".join(part[:1].upper() + part[1:].lower() for part in name.split())


def upgrade() -> None:
    connection = op.get_bind()
    rows = _read_and_validate_rows()

    # Load this small reference table once. Per-location SELECT/INSERT round trips
    # made first-time production setup take several minutes over the Supabase pooler.
    existing = connection.execute(
        sa.text("SELECT id, name, code, kind, parent_id FROM locations")
    ).all()
    ids_by_code: dict[str, str] = {}
    ids_by_identity: dict[tuple[str | None, str, str], str] = {}
    for location in existing:
        location_id = str(location.id)
        if location.code:
            ids_by_code[location.code] = location_id
        ids_by_identity[(
            str(location.parent_id) if location.parent_id is not None else None,
            location.name,
            str(location.kind),
        )] = location_id

    parent_codes = {item[0] for item in PROVINCES.values()}
    existing_parents = {code: ids_by_code[code] for code in parent_codes if code in ids_by_code}
    missing = parent_codes - existing_parents.keys()
    if missing:
        raise RuntimeError(f"Missing seeded Pakistan parent locations: {', '.join(sorted(missing))}")

    district_ids: dict[tuple[str, str], str] = {}
    new_districts: list[dict[str, str]] = []
    district_names = sorted({(row["province"], row["district"]) for row in rows})
    for province, district in district_names:
        province_code = PROVINCES[province][0]
        parent_id = existing_parents[province_code]
        display_name = _display_name(district)
        code = _district_code(province_code, district)
        identity = (parent_id, display_name, "district")
        location_id = ids_by_code.get(code) or ids_by_identity.get(identity)
        if location_id is None:
            location_id = _stable_id(code)
            new_districts.append(
                {"id": location_id, "name": display_name, "code": code, "kind": "district", "parent_id": parent_id}
            )
            ids_by_code[code] = location_id
            ids_by_identity[identity] = location_id
        district_ids[(province, district)] = location_id
    _insert_locations(connection, new_districts)

    new_units: list[dict[str, str]] = []
    for row in rows:
        province_code = PROVINCES[row["province"]][0]
        parent_id = district_ids[(row["province"], row["district"])]
        display_name = _display_name(row["unit"])
        code = _unit_code(province_code, row["district"], row["unit"], row["type"])
        identity = (parent_id, display_name, "tehsil")
        location_id = ids_by_code.get(code) or ids_by_identity.get(identity)
        if location_id is None:
            location_id = _stable_id(code)
            new_units.append(
                {"id": location_id, "name": display_name, "code": code, "kind": "tehsil", "parent_id": parent_id}
            )
            ids_by_code[code] = location_id
            ids_by_identity[identity] = location_id
    _insert_locations(connection, new_units)


def downgrade() -> None:
    # Keep additive reference rows on downgrade: user preferences and opportunity
    # coverage may already reference them, and deleting them would cascade data.
    pass
