"""Run an actual Waitress process against temporary storage."""

import csv
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect, sync_playwright


def read_api(url):
    with urlopen(url + "/api/catalog", timeout=3) as response:
        return json.load(response)


@contextmanager
def server(tmp_path, **options):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = dict(
        os.environ,
        DB_PATH=str(tmp_path / "db"),
        DEMO="1",
        HOST="127.0.0.1",
        PORT=str(port),
        SCHEDULER="0",
        STALE_HOURS="18",
    )
    env.update(options)
    proc = subprocess.Popen([sys.executable, "app.py"], env=env)
    try:
        for _ in range(100):
            try:
                read_api(url)
                break
            except OSError:
                time.sleep(0.05)
        else:
            pytest.fail("HTTP не запустился")
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_persistence_and_schedule(tmp_path):
    path = tmp_path / "offers.csv"
    with open("example.csv") as f:
        reader = csv.DictReader(f)
        row = next(reader)
    row["checked_at"] = datetime.now(UTC).isoformat()
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=row.keys())
        writer.writeheader()
        writer.writerow(row)
    opts = {"DEMO": "0", "CSV_PATH": str(path)}
    with server(tmp_path, **opts, SCHEDULER="1", IMPORT_INTERVAL_SECONDS="1") as url:
        data = read_api(url)
        assert not data["demo"] and data["items"][0]["price"] == 6499000
        for _ in range(50):
            time.sleep(0.1)
            if read_api(url)["latest"]["id"] > data["latest"]["id"]:
                break
        else:
            pytest.fail("Нет повторного импорта")
    with server(tmp_path) as url:
        assert len(read_api(url)["items"]) == 12
    path.rename(tmp_path / "moved.csv")
    with server(tmp_path, **opts) as url:
        restored = read_api(url)
        assert restored["items"] == data["items"]
        assert restored["latest"]["status"] == "failed"


@pytest.mark.parametrize("width", [1440, 390])
def test_browser(tmp_path, width):
    with server(tmp_path) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.set_default_timeout(15000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "console",
            lambda msg: errors.append(msg.text) if msg.type == "error" else None,
        )
        page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
        page.on("requestfailed", lambda r: errors.append(r.url))
        page.goto(url)
        cards = page.locator(".card")
        expect(cards).to_have_count(12)
        expect(page.locator("#demo")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.fill("[name=q]", "15")
        if width < 600:
            page.click("#toggle")
        page.fill("[name=min]", "70000")
        page.fill("[name=max]", "82000")
        page.select_option("[name=gpu]", label="GeForce RTX 4050")
        page.click('[data-key=ram][value="16"]')
        if width < 600:
            page.click("#apply")
        expect(cards).to_have_count(1)
        expect(cards).to_contain_text("Cyborg")
        page.reload()
        expect(cards).to_have_count(1)
        expect(cards).to_contain_text("Cyborg")
        cards.click()
        expect(page.locator("tbody tr")).to_have_count(4)
        page.goto(page.url.split("?")[0])
        expect(page.locator("h1")).to_contain_text("Cyborg")
        expect(page.locator(".wins")).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors
        browser.close()
