"""No-database regression tests for the Phase 2.1 migration definition."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa


MIGRATION = Path(__file__).parents[1] / "migrations" / "versions" / "d4e5f6a7b8c9_add_meta_seller_ownership.py"


def _load_migration():
    spec = importlib.util.spec_from_file_location("meta_ownership_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class FakeOp:
    def __init__(self):
        self.added_columns = []
        self.created_tables = []
        self.created_indexes = []
        self.created_fks = []
        self.dropped = []

    def create_table(self, *args, **kwargs): self.created_tables.append((args, kwargs))
    def add_column(self, table, column): self.added_columns.append((table, column))
    def create_foreign_key(self, *args, **kwargs): self.created_fks.append((args, kwargs))
    def create_index(self, *args, **kwargs): self.created_indexes.append((args, kwargs))
    def drop_index(self, *args, **kwargs): self.dropped.append(("index", args, kwargs))
    def drop_constraint(self, *args, **kwargs): self.dropped.append(("constraint", args, kwargs))
    def drop_column(self, *args, **kwargs): self.dropped.append(("column", args, kwargs))
    def drop_table(self, *args, **kwargs): self.dropped.append(("table", args, kwargs))


def test_meta_ownership_migration_constructs_expected_nullable_columns(monkeypatch):
    migration = _load_migration()
    fake = FakeOp()
    monkeypatch.setattr(migration, "op", fake)

    migration.upgrade()

    columns = {column.name: column for _, column in fake.added_columns}
    assert set(columns) == {"seller_id", "meta_integration_id", "phone_number_id", "waba_id"}
    assert isinstance(columns["seller_id"].type, sa.Integer)
    assert isinstance(columns["meta_integration_id"].type, sa.Integer)
    assert isinstance(columns["phone_number_id"].type, sa.String)
    assert isinstance(columns["waba_id"].type, sa.String)
    assert columns["phone_number_id"].type.length == 100
    assert columns["waba_id"].type.length == 100
    assert all(column.nullable for column in columns.values())


def test_meta_ownership_migration_downgrade_removes_all_added_objects(monkeypatch):
    migration = _load_migration()
    fake = FakeOp()
    monkeypatch.setattr(migration, "op", fake)

    migration.downgrade()

    dropped_columns = [args[1] for kind, args, _ in fake.dropped if kind == "column"]
    assert dropped_columns == ["seller_id", "meta_integration_id", "phone_number_id", "waba_id"]
    assert any(kind == "table" and args[0] == "meta_whatsapp_integrations" for kind, args, _ in fake.dropped)
    assert {args[0] for kind, args, _ in fake.dropped if kind == "index"} == {
        "ix_meta_webhook_events_seller_id",
        "ix_meta_webhook_events_meta_integration_id",
        "ix_meta_webhook_events_phone_number_id",
        "ix_meta_webhook_events_waba_id",
        "ix_meta_whatsapp_integrations_seller_id",
        "ix_meta_whatsapp_integrations_id",
    }
