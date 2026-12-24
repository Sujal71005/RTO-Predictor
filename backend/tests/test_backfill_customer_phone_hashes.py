from types import SimpleNamespace

import pytest

from scripts import backfill_customer_phone_hashes as script


class Query:
    def __init__(self, rows): self.rows = rows
    def filter(self, *args, **kwargs): return self
    def all(self): return self.rows


class DB:
    def __init__(self, rows): self.rows = rows; self.commits = 0; self.rollbacks = 0
    def query(self, model): return Query(self.rows)
    def commit(self): self.commits += 1
    def rollback(self): self.rollbacks += 1
    def close(self): pass


def test_inspection_counts_invalid_duplicates_and_preserves_existing(monkeypatch):
    rows = [SimpleNamespace(phone_masked="a", phone_lookup_hash=None), SimpleNamespace(phone_masked="b", phone_lookup_hash="existing"), SimpleNamespace(phone_masked="c", phone_lookup_hash=None)]
    values = {"a": "same", "b": "same", "c": None}
    monkeypatch.setattr(script, "phone_lookup_hash", lambda value: values[value])
    stats = script.inspect_seller(DB(rows), 2)
    assert stats["total_customers"] == 3
    assert stats["existing_hashes"] == 1
    assert stats["invalid_or_missing_phones"] == 1
    assert stats["duplicate_hashes"] == 1
    assert stats["eligible_for_update"] == 0
    assert rows[1].phone_lookup_hash == "existing"


def test_database_target_validation():
    script.validate_database_target("postgresql+psycopg2://user:pass@127.0.0.1:5432/rto_predictor")
    with pytest.raises(RuntimeError):
        script.validate_database_target("postgresql+psycopg2://user:pass@127.0.0.1:5432/other")
    with pytest.raises(RuntimeError):
        script.validate_database_target("postgresql+psycopg2://user:pass@localhost:5432/rto_predictor")


def test_dry_run_rolls_back_and_apply_only_updates_eligible(monkeypatch):
    rows = [SimpleNamespace(phone_masked="a", phone_lookup_hash=None), SimpleNamespace(phone_masked="b", phone_lookup_hash=None)]
    monkeypatch.setattr(script, "get_settings", lambda: SimpleNamespace(DATABASE_URL="postgresql+psycopg2://u:p@127.0.0.1:5432/rto_predictor"))
    db = DB(rows)
    monkeypatch.setattr(script, "SessionLocal", lambda: db)
    monkeypatch.setattr(script, "phone_lookup_hash", lambda value: value)
    script.run_backfill(2, apply=False)
    assert db.commits == 0 and db.rollbacks == 1
    script.run_backfill(2, apply=True)
    assert db.commits == 1 and all(row.phone_lookup_hash for row in rows)
