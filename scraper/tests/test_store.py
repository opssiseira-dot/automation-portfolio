"""Tests for storage: upsert semantics, idempotency key, run ledger."""

from __future__ import annotations

from portalscraper.store import Store, make_key


def test_key_is_order_independent():
    a = make_key("src", {"a": 1, "b": "x"})
    b = make_key("src", {"b": "x", "a": 1})
    assert a == b


def test_key_differs_by_source_and_value():
    assert make_key("one", {"a": 1}) != make_key("two", {"a": 1})
    assert make_key("one", {"a": 1}) != make_key("one", {"a": 2})


def test_upsert_twice_does_not_duplicate(tmp_path):
    store = Store(tmp_path / "t.db")
    row = {"text": "hello", "author": "someone"}
    assert store.upsert("src", row) is True
    assert store.upsert("src", row) is False
    assert store.count("src") == 1
    seen = store.conn.execute("SELECT seen_count FROM records").fetchone()[0]
    assert seen == 2
    store.close()


def test_upsert_many_reports_only_new_rows(tmp_path):
    store = Store(tmp_path / "t.db")
    rows = [{"n": 1}, {"n": 2}, {"n": 3}]
    assert store.upsert_many("src", rows) == 3
    assert store.upsert_many("src", rows) == 0
    assert store.count("src") == 3
    store.close()


def test_reopen_keeps_data(tmp_path):
    path = tmp_path / "t.db"
    with Store(path) as store:
        store.upsert("src", {"n": 1})
    with Store(path) as store:
        assert store.count("src") == 1


def test_run_ledger_records_failure(tmp_path):
    store = Store(tmp_path / "t.db")
    run_id = store.start_run("test")
    store.finish_run(run_id, "failed", notes="boom")
    status, notes = store.conn.execute("SELECT status, notes FROM runs").fetchone()
    assert (status, notes) == ("failed", "boom")
    store.close()
