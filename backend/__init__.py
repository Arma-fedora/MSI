"""Transactional local imports and read-only views of current prices."""

import csv
import io
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .validation import FIELDS, identity, normalized, parse


def connect() -> sqlite3.Connection:
    path = Path(os.getenv("DB_PATH", "data/msi.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=2, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        db.executescript(
            Path(__file__).with_name("001.sql").read_text(encoding="utf-8")
        )
    elif version != 1:
        raise RuntimeError("Неподдерживаемая версия БД")
    return db


def reference(db: sqlite3.Connection, table: str, **fields) -> int:
    # Only internal constants are used as SQL identifiers.
    where = " AND ".join(f"{key}=:{key}" for key in fields)
    found = db.execute(f"SELECT id FROM {table} WHERE {where}", fields).fetchone()
    if found:
        return found[0]
    slots = ",".join(":" + key for key in fields)
    return db.execute(
        f"INSERT INTO {table} ({','.join(fields)}) VALUES ({slots}) RETURNING id",
        fields,
    ).fetchone()[0]


def configuration(db: sqlite3.Connection, item: dict) -> int:
    item["identity"] = identity(item, item["source_id"])
    item["sku_key"] = normalized(item["sku"])
    existing = db.execute(
        "SELECT id FROM configs WHERE demo=:demo AND identity=:identity", item
    ).fetchone()
    if existing:
        return existing[0]
    item["conflict"] = False
    if item["sku_key"]:
        specs = json.loads(item["identity"])[:7]
        for other in db.execute(
            "SELECT id,identity FROM configs WHERE demo=:demo AND sku_key=:sku_key",
            item,
        ):
            paired = zip(specs, json.loads(other["identity"]))
            if any(a != b for a, b in paired if a is not None and b is not None):
                item["conflict"] = True
                db.execute("UPDATE configs SET conflict=1 WHERE id=?", (other["id"],))
    return db.execute(
        """
        INSERT INTO configs(demo,identity,sku_key,brand,model,sku,cpu,gpu,ram,ssd,screen,conflict)
        VALUES(:demo,:identity,:sku_key,:brand,:model,:sku,:cpu,:gpu,:ram,:ssd,:screen,:conflict)
        RETURNING id""",
        item,
    ).fetchone()[0]


def save(db: sqlite3.Connection, item: dict) -> str | None:
    old = db.execute(
        """
        SELECT * FROM offers WHERE source_id=:source_id AND external_id=:external_id
    """,
        item,
    ).fetchone()
    if old and item["checked_at"] < old["checked_at"]:
        raise ValueError
    item["config_id"] = configuration(db, item)
    item["store_id"] = reference(db, "stores", name=item["store"])
    item["seller_id"] = None
    if item["seller"]:
        item["seller_id"] = reference(
            db, "sellers", store_id=item["store_id"], name=item["seller"]
        )
    if old and all(item[k] == old[k] for k in dict(old) if k != "id"):
        return None
    item["offer_id"] = db.execute(
        """
        INSERT INTO offers(source_id,external_id,config_id,store_id,seller_id,region,price,special,
                           currency,available,delivery,url,checked_at,price_confirmed,stock_confirmed)
        VALUES(:source_id,:external_id,:config_id,:store_id,:seller_id,:region,:price,:special,
               :currency,:available,:delivery,:url,:checked_at,:price_confirmed,:stock_confirmed)
        ON CONFLICT(source_id,external_id) DO UPDATE SET
          config_id=excluded.config_id,store_id=excluded.store_id,seller_id=excluded.seller_id,
          region=excluded.region,price=excluded.price,special=excluded.special,currency=excluded.currency,
          available=excluded.available,delivery=excluded.delivery,url=excluded.url,
          checked_at=excluded.checked_at,price_confirmed=excluded.price_confirmed,
          stock_confirmed=excluded.stock_confirmed
        RETURNING id""",
        item,
    ).fetchone()[0]
    db.execute(
        """
        INSERT OR REPLACE INTO history
        VALUES(:offer_id,:checked_at,:config_id,:price,:special,:available,:price_confirmed,:stock_confirmed)
    """,
        item,
    )
    return "updated" if old else "added"


def read_rows(path: str) -> csv.DictReader:
    file = Path(path)
    if not file.is_file():
        raise OSError
    limit = 5 * 1024 * 1024
    with file.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    headers = rows.fieldnames or []
    if len(headers) != len(FIELDS) or set(headers) != FIELDS:
        raise ValueError
    return rows


def import_rows(
    db: sqlite3.Connection, path: str, demo: bool, run: dict, now: datetime
) -> None:
    deadline = time.monotonic() + 30
    rows = read_rows(path)
    seen = set()
    invalid: list[str] = []
    for row in rows:
        if run["processed"] >= 10000 or time.monotonic() >= deadline:
            raise TimeoutError
        run["processed"] += 1
        try:
            item = parse(row, demo, now)
            if item["external_id"] in seen:
                raise ValueError
            seen.add(item["external_id"])
            change = save(db, dict(item, demo=demo, source_id=run["source_id"]))
            if change:
                run[change] += 1
        except (ValueError, OverflowError):
            run["errors"] += 1
            if len(invalid) < 10:
                invalid.append(str(rows.line_num))
    if not run["processed"]:
        raise ValueError
    if invalid:
        run["message"] = "Отклонены строки " + ", ".join(invalid)
        run["status"] = "partial" if run["errors"] < run["processed"] else "failed"


def ingest(path: str, source: str = "csv", demo: bool = False) -> dict:
    if not re.fullmatch(r"[\w.-]{1,80}", source):
        raise ValueError("Недопустимое имя источника")
    now = datetime.now(UTC)
    run: dict = {
        "source": source,
        "started_at": now.isoformat(),
        "status": "success",
        "processed": 0,
        "added": 0,
        "updated": 0,
        "errors": 0,
        "message": "",
    }
    try:
        with closing(connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            run["source_id"] = reference(db, "sources", name=source, demo=demo)
            db.execute("SAVEPOINT batch")
            try:
                import_rows(db, path, demo, run, now)
            except (OSError, ValueError, csv.Error) as exc:
                db.execute("ROLLBACK TO batch")
                run.update(
                    status="failed",
                    added=0,
                    updated=0,
                    errors=run["errors"] + 1,
                    message="Ошибка чтения, формата или лимита CSV ("
                    + type(exc).__name__
                    + ")",
                )
            run["finished_at"] = datetime.now(UTC).isoformat()
            run["id"] = db.execute(
                """
                INSERT INTO runs(source_id,started_at,finished_at,status,processed,added,updated,errors,message)
                VALUES(:source_id,:started_at,:finished_at,:status,:processed,:added,:updated,:errors,:message)
                RETURNING id""",
                run,
            ).fetchone()[0]
            db.commit()
    except sqlite3.OperationalError as exc:
        if getattr(exc, "sqlite_errorcode", None) not in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
        ):
            raise
        run.update(
            status="busy",
            added=0,
            updated=0,
            errors=1,
            finished_at=datetime.now(UTC).isoformat(),
            message="База занята",
        )
    return run


def latest(demo: bool) -> dict | None:
    with closing(connect()) as db:
        row = db.execute(
            """
            SELECT runs.*,sources.name AS source FROM runs JOIN sources ON sources.id=runs.source_id
            WHERE sources.demo=? ORDER BY runs.id DESC LIMIT 1
        """,
            (demo,),
        ).fetchone()
        return dict(row) if row else None


def catalog(demo: bool) -> list[dict]:
    cutoff = datetime.now(UTC) - timedelta(hours=float(os.getenv("STALE_HOURS", "18")))
    with closing(connect()) as db:
        db.execute("BEGIN")
        configs: dict[int, dict] = {
            row["id"]: dict(row, offers=[], count=0, price=None)
            for row in db.execute(
                """
            SELECT id,brand,model,sku,cpu,gpu,ram,ssd,screen,conflict FROM configs
            WHERE demo=? AND EXISTS (SELECT 1 FROM offers WHERE config_id=configs.id)
            ORDER BY id
        """,
                (demo,),
            )
        }
        for row in db.execute(
            """
            SELECT o.*,stores.name AS store,sellers.name AS seller,sources.name AS source
            FROM offers o JOIN stores ON stores.id=o.store_id LEFT JOIN sellers ON sellers.id=o.seller_id
            JOIN sources ON sources.id=o.source_id WHERE sources.demo=?
            ORDER BY CASE WHEN price_confirmed AND price IS NOT NULL THEN 0 ELSE 1 END, price, o.id
        """,
            (demo,),
        ):
            offer = dict(row)
            config = configs[offer["config_id"]]
            offer["stale"] = datetime.fromisoformat(offer["checked_at"]) < cutoff
            offer["eligible"] = all(
                (
                    not offer["stale"],
                    normalized(offer["region"]) == "москва",
                    offer["available"],
                    offer["stock_confirmed"],
                    offer["price_confirmed"],
                    offer["price"] is not None,
                )
            )
            config["offers"].append(offer)
            if offer["eligible"]:
                config["count"] += 1
                if config["price"] is None:
                    config["price"] = offer["price"]
        return list(configs.values())
