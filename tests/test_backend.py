"""Acceptance tests against real CSV files, the public API and fresh SQLite files."""

import csv
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier

import pytest

import backend


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    path = tmp_path / "offers.db"
    monkeypatch.setenv("DB_PATH", str(path))
    monkeypatch.setenv("STALE_HOURS", "18")
    return path


def ago(hours):
    return (datetime.now(UTC) - timedelta(hours=hours)).isoformat()


def row(key="A", **changes):
    values = {
        "external_id": key,
        "brand": "MSI",
        "model": "Katana 15",
        "sku": "AB-123",
        "cpu": "Core i7-13620H",
        "gpu": "RTX 4060",
        "ram": "16",
        "ssd": "512",
        "screen": "15.6",
        "store": f"Магазин {key}",
        "seller": f"Продавец {key}",
        "region": "Москва",
        "price": "90000,37",
        "special": "80000",
        "currency": "RUB",
        "available": "1",
        "delivery": "450",
        "url": f"https://example.org/item/{key}",
        "checked_at": ago(1),
        "price_confirmed": "1",
        "stock_confirmed": "1",
    }
    assert changes.keys() <= values.keys()
    return values | changes


def write(folder: Path, *rows):
    path = folder / "offers.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=row().keys())
        writer.writeheader()
        writer.writerows(rows)
    return str(path)


def load(folder, *rows, **options):
    result = backend.ingest(write(folder, *rows), **options)
    assert result["status"] == "success", result
    assert result["processed"] == len(rows)
    return backend.catalog(options.get("demo", False))


def test_normalized_match_across_stores_and_card_price(tmp_path):
    (item,) = load(
        tmp_path,
        row(),
        row(
            "B",
            gpu="NVIDIA GeForce RTX4060",
            screen="15,60",
            sku=" ab-123 ",
            price="85000",
            delivery="10000",
        ),
    )
    assert (item["count"], item["price"]) == (2, 8_500_000)
    assert {offer["seller"] for offer in item["offers"]} == {"Продавец A", "Продавец B"}
    assert sorted(offer["price"] for offer in item["offers"]) == [8_500_000, 9_000_037]


@pytest.mark.parametrize(
    "changes",
    [
        {"model": "Katana 17"},
        {"cpu": "Core i9-14900HX"},
        {"gpu": "RTX 4070"},
        {"ram": "32"},
        {"ssd": "1024"},
        {"screen": "17.3"},
    ],
)
def test_conflicting_specs_are_separate_and_flagged(tmp_path, changes):
    items = load(tmp_path, row(), row("B", **changes))
    assert len(items) == 2
    assert all(item["conflict"] and len(item["offers"]) == 1 for item in items)


def test_different_skus(tmp_path):
    assert len(load(tmp_path, row(), row("B", sku="AB-124"))) == 2


@pytest.mark.parametrize("field", ["sku", "cpu", "gpu", "ram", "ssd", "screen"])
def test_missing_specs_do_not_imply_a_match(tmp_path, field):
    missing = {field: ""}
    assert len(load(tmp_path, row(**missing), row("B", **missing))) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"price": "", "price_confirmed": "0"},
        {"price_confirmed": "0"},
        {"available": "0"},
        {"available": ""},
        {"stock_confirmed": "0"},
        {"stock_confirmed": ""},
        {"region": "Московская область"},
        {"checked_at": ago(19)},
    ],
)
def test_no_eligible_offers(tmp_path, changes):
    (item,) = load(tmp_path, row(**changes))
    assert item["price"] is None and item["count"] == 0
    assert not item["offers"][0]["eligible"]


def test_staleness_is_recomputed_without_reimport(tmp_path, monkeypatch):
    (item,) = load(tmp_path, row(checked_at=ago(7)))
    assert item["price"] == 9_000_037
    monkeypatch.setenv("STALE_HOURS", "6")
    (updated,) = backend.catalog(False)
    assert updated["offers"][0]["stale"]
    assert updated["price"] is None


def test_failed_import_preserves_other_sources_and_dates(tmp_path):
    load(tmp_path, row(), source="one")
    before = load(tmp_path, row(price="50000"), source="two")
    assert before[0]["count"] == 2
    result = backend.ingest(str(tmp_path / "missing.csv"), source="two")
    assert result["status"] == "failed"
    assert backend.catalog(False) == before
    latest = backend.latest(False)
    assert latest["source"] == "two" and latest["status"] == "failed"
    assert latest["errors"] and latest["finished_at"]


def test_replay_and_price_history(tmp_path, database):
    path = write(tmp_path, row(checked_at=ago(2)))
    assert backend.ingest(path)["added"] == 1
    assert backend.ingest(path)["added"] == 0
    assert backend.ingest(write(tmp_path, row(price="77777.13")))["updated"] == 1
    (item,) = backend.catalog(False)
    assert len(item["offers"]) == 1 and item["price"] == 7_777_713
    with sqlite3.connect(database) as db:
        assert db.execute(
            "SELECT price FROM history ORDER BY checked_at"
        ).fetchall() == [(9_000_037,), (7_777_713,)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_demo_isolation_even_for_identical_keys(tmp_path):
    real = load(tmp_path, row())
    (demo,) = load(tmp_path, row(price="1", checked_at="NOW", url=""), demo=True)
    assert demo["price"] == 100
    assert backend.catalog(False) == real and real[0]["price"] == 9_000_037


@pytest.mark.parametrize(
    "bad",
    [
        {"url": "javascript:alert(1)"},
        {"url": "https://user:secret@example.org"},
        {"price": "NaN"},
        {"price": "-10"},
        {"price": "0.001"},
        {"currency": "USD"},
        {"checked_at": "NOW"},
        {"checked_at": ago(-1)},
        {"brand": "Other"},
    ],
)
def test_invalid_row_does_not_abort_valid_neighbor(tmp_path, bad):
    path = write(tmp_path, row(**bad), row("B"))
    result = backend.ingest(path)
    assert result["status"] == "partial" and result["errors"] == 1
    assert "secret" not in str(backend.latest(False))
    (item,) = backend.catalog(False)
    assert len(item["offers"]) == 1 and item["offers"][0]["store"] == "Магазин B"


def test_competing_imports_are_safe_on_first_run(tmp_path, database):
    path = write(tmp_path, *(row(str(i)) for i in range(100)))
    barrier = Barrier(4)

    def start(_):
        barrier.wait(timeout=10)
        return backend.ingest(path)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(start, range(4)))
    assert all(run["status"] in {"success", "busy"} for run in results)
    assert sum(run["added"] for run in results if run["status"] == "success") == 100
    (item,) = backend.catalog(False)
    assert len(item["offers"]) == 100
    with sqlite3.connect(database) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_old_feed_does_not_replace_recent_check(tmp_path):
    before = load(tmp_path, row())
    path = write(tmp_path, row(checked_at=ago(3), price="1"))
    result = backend.ingest(path)
    assert result["status"] == "failed"
    assert backend.catalog(False) == before


def test_invalid_csv_rolls_back_batch_including_valid_prefix(tmp_path):
    before = load(tmp_path, row())
    path = write(tmp_path, row("B"))
    with open(path, "a", encoding="utf-8") as file:
        file.write('"unterminated')
    result = backend.ingest(path)
    assert result["status"] == "failed"
    assert result["added"] == 0
    assert backend.catalog(False) == before


def test_duplicate_external_id_is_reported(tmp_path):
    result = backend.ingest(write(tmp_path, row(), row(price="1")))
    assert result["status"] == "partial"
    assert result["added"] == 1 and result["errors"] == 1
    (item,) = backend.catalog(False)
    assert item["count"] == 1 and item["price"] == 9_000_037


def test_lock_contention_is_reported_without_changes(tmp_path, database):
    before = load(tmp_path, row())
    with sqlite3.connect(database) as db:
        db.execute("BEGIN IMMEDIATE")
        result = backend.ingest(write(tmp_path, row("B")))
        assert result["status"] == "busy"
    assert backend.catalog(False) == before


def test_eligible_price_after_cheaper_unavailable_or_stale_offers(tmp_path):
    (item,) = load(
        tmp_path,
        row(),
        row("B", price="200", checked_at=ago(19)),
        row("C", price="300", stock_confirmed="0"),
        row("D", price="100", region="Тула"),
        row("E", price="50", price_confirmed="0"),
    )
    assert item["price"] == 9_000_037 and item["count"] == 1
    assert [offer["price"] for offer in item["offers"] if offer["price_confirmed"]] == [
        10_000,
        20_000,
        30_000,
        9_000_037,
    ]


def test_placeholder_sku_cannot_identify_configuration(tmp_path):
    items = load(tmp_path, row(sku="Н/Д"), row("B", sku="н/д"))
    assert len(items) == 2
