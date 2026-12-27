"""HTTP-оболочка и единая точка входа для загрузки CSV."""

import argparse
import json
import logging
import os
import sqlite3
from pathlib import Path
from threading import Thread
from time import sleep

from flask import Flask, jsonify
from waitress import serve

from backend import catalog, ingest, latest

app = Flask(__name__)
DEMO = os.getenv("DEMO", "1")
if DEMO not in ("0", "1"):
    raise ValueError("DEMO должен быть 0 или 1")
demo = DEMO == "1"
if not 0 < float(os.getenv("STALE_HOURS", "18")) <= 876000 or os.getenv(
    "SCHEDULER", "1"
) not in ("0", "1"):
    raise ValueError("Проверьте STALE_HOURS и SCHEDULER")
interval = int(os.getenv("IMPORT_INTERVAL_SECONDS", "21600"))
if not 1 <= interval <= 31536000:
    raise ValueError("Недопустимый интервал импорта")


@app.after_request
def secure(response):
    response.headers.update(
        {
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        }
    )
    return response


@app.get("/")
@app.get("/laptop/<int:identifier>")
def index(identifier=None):
    return app.send_static_file("index.html")


@app.get("/api/catalog")
def api():
    items = catalog(demo)
    for index, item in enumerate(
        sorted(items, key=lambda x: (x["price"] is None, x["price"]))
    ):
        item["image"] = index % 6 if demo else 3
    return jsonify(items=items, latest=latest(demo), demo=demo)


def refresh():
    path = (
        str(Path(__file__).with_name("demo.csv"))
        if demo
        else os.getenv("CSV_PATH", "data/offers.csv")
    )
    result = ingest(path, "demo" if demo else "csv", demo)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return result["status"] == "success"


def schedule():
    while True:
        sleep(interval)
        try:
            refresh()
        except (OSError, sqlite3.Error):
            logging.getLogger(__name__).error(
                "Плановый импорт прерван. Проверьте доступность базы."
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["serve", "import"], default="serve", nargs="?"
    )
    args = parser.parse_args()
    if args.command == "import":
        raise SystemExit(0 if refresh() else 1)
    if args.command == "serve":
        refresh()
        if os.getenv("SCHEDULER", "1") == "1":
            Thread(target=schedule, daemon=True).start()
        serve(
            app,
            host=os.getenv("HOST", "127.0.0.1"),
            port=int(os.getenv("PORT", "8000")),
        )
