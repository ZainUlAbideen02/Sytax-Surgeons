import csv
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import bindparam, create_engine, text
from app.config import get_settings


EXPECTED = {
    "PK-PB": (36, 146),
    "PK-SD": (30, 138),
    "PK-KP": (35, 148),
    "PK-BA": (34, 158),
    "PK-ICT": (1, 1),
}


def _migration_module():
    migration_path = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "0006_pakistan_locations_census_2023.py"
    )
    spec = spec_from_file_location("census_2023_location_migration_for_test", migration_path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_census_2023_location_seed_counts_parents_and_idempotence(
    tmp_path, monkeypatch, request
) -> None:
    get_settings.cache_clear()
    request.addfinalizer(get_settings.cache_clear)
    db_url = f"sqlite:///{tmp_path / 'location_seed.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "0005_supabase_rls")
    command.upgrade(alembic_cfg, "0006_locations_census_2023")

    engine = create_engine(db_url)
    with engine.connect() as connection:
        top_level_codes = {
            row[0]
            for row in connection.execute(
                text("SELECT code FROM locations WHERE code IN ('PK', 'PK-FED', 'PK-PB', 'PK-SD', 'PK-KP', 'PK-BA', 'PK-ICT', 'PK-AJK', 'PK-GB')")
            )
        }
        assert top_level_codes == {
            "PK",
            "PK-FED",
            "PK-PB",
            "PK-SD",
            "PK-KP",
            "PK-BA",
            "PK-ICT",
            "PK-AJK",
            "PK-GB",
        }

        for parent_code, (expected_districts, expected_units) in EXPECTED.items():
            parent_id = connection.execute(
                text("SELECT id FROM locations WHERE code = :code"), {"code": parent_code}
            ).scalar_one()
            districts = connection.execute(
                text(
                    "SELECT id FROM locations "
                    "WHERE parent_id = :parent_id AND kind = 'district'"
                ),
                {"parent_id": parent_id},
            ).scalars().all()
            assert len(districts) == expected_districts
            tehsil_count = connection.execute(
                text(
                    "SELECT count(*) FROM locations "
                    "WHERE parent_id IN :district_ids AND kind = 'tehsil'"
                ).bindparams(bindparam("district_ids", expanding=True)),
                {"district_ids": districts},
            ).scalar_one()
            assert tehsil_count == expected_units

        invalid_parent_count = connection.execute(
            text(
                "SELECT count(*) FROM locations child "
                "LEFT JOIN locations parent ON parent.id = child.parent_id "
                "WHERE (child.kind = 'district' AND parent.kind NOT IN ('province', 'territory')) "
                "OR (child.kind = 'tehsil' AND parent.kind != 'district')"
            )
        ).scalar_one()
        assert invalid_parent_count == 0

        unsupported_children = connection.execute(
            text(
                "SELECT count(*) FROM locations child "
                "JOIN locations parent ON parent.id = child.parent_id "
                "WHERE parent.code IN ('PK-AJK', 'PK-GB') "
                "AND child.kind IN ('district', 'tehsil')"
            )
        ).scalar_one()
        assert unsupported_children == 0

        source_path = backend_dir / "migrations" / "data" / "pakistan_locations_census_2023.csv"
        with source_path.open(encoding="utf-8-sig", newline="") as source_file:
            source_rows = list(csv.DictReader(source_file))
        province_codes = {
            "Punjab": "PK-PB",
            "Sindh": "PK-SD",
            "Khyber Pakhtunkhwa": "PK-KP",
            "Balochistan": "PK-BA",
            "Islamabad Capital Territory": "PK-ICT",
        }
        expected_hierarchy = {
            (
                " ".join(part[:1].upper() + part[1:].lower() for part in row["unit"].split()),
                " ".join(part[:1].upper() + part[1:].lower() for part in row["district"].split()),
                province_codes[row["province"]],
            )
            for row in source_rows
        }
        actual_hierarchy = set(
            connection.execute(
                text(
                    "SELECT unit.name, district.name, province.code "
                    "FROM locations AS unit "
                    "JOIN locations AS district ON district.id = unit.parent_id "
                    "JOIN locations AS province ON province.id = district.parent_id "
                    "WHERE unit.kind = 'tehsil'"
                )
            ).all()
        )
        assert actual_hierarchy == expected_hierarchy

        total_seed_rows = connection.execute(
            text("SELECT count(*) FROM locations WHERE kind IN ('district', 'tehsil')")
        ).scalar_one()
        assert total_seed_rows == 136 + 591

    migration = _migration_module()
    with engine.begin() as connection:
        monkeypatch.setattr(migration.op, "get_bind", lambda: connection)
        migration.upgrade()
        count_after_repeat = connection.execute(
            text("SELECT count(*) FROM locations WHERE kind IN ('district', 'tehsil')")
        ).scalar_one()
    assert count_after_repeat == 136 + 591
    engine.dispose()
