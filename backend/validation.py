"""CSV boundary and conservative matching."""

import json
import re
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urlsplit

FIELDS = {
    "external_id",
    "brand",
    "model",
    "sku",
    "cpu",
    "gpu",
    "ram",
    "ssd",
    "screen",
    "store",
    "seller",
    "region",
    "price",
    "special",
    "currency",
    "available",
    "delivery",
    "url",
    "checked_at",
    "price_confirmed",
    "stock_confirmed",
}


def money(value: str, allow_zero: bool) -> int:
    if not re.fullmatch(r"[0-9]{1,10}([.,][0-9]{1,2})?", value):
        raise ValueError
    cents = int(Decimal(value.replace(",", ".")) * 100)
    if cents == 0 and not allow_zero:
        raise ValueError
    return cents


def parse(row: dict, demo: bool, now: datetime) -> dict:
    if row.keys() != FIELDS or None in row.values():
        raise ValueError
    result: dict = {}
    for key, raw in row.items():
        if len(raw) > (2048 if key == "url" else 200) or not raw.isprintable():
            raise ValueError
        result[key] = raw.strip() or None
    if not all(
        result[k] for k in ("external_id", "store", "region", "model", "checked_at")
    ):
        raise ValueError
    if (result["brand"] or "").upper() != "MSI" or result["currency"] != "RUB":
        raise ValueError
    result["brand"] = "MSI"
    url = result["url"]
    if url:
        parts = urlsplit(url)
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username is not None
            or "\\" in url
            or re.search(r"\s", url)
            or "%" in parts.netloc
        ):
            raise ValueError
        parts.hostname.encode("idna")
        _ = parts.port
    elif not demo:
        raise ValueError

    for key in ("price", "special", "delivery"):
        if result[key] is not None:
            result[key] = money(result[key], key == "delivery")
    for key in ("available", "price_confirmed", "stock_confirmed"):
        if result[key] is not None:
            if result[key] not in ("1", "0"):
                raise ValueError
            result[key] = int(result[key])
    for key in ("ram", "ssd"):
        if result[key] is not None:
            if not re.fullmatch("[1-9][0-9]{0,6}", result[key]):
                raise ValueError
            result[key] = int(result[key])
    if result["screen"] is not None:
        if not re.fullmatch(r"[1-9][0-9]?([.,][0-9]{1,3})?", result["screen"]):
            raise ValueError
        result["screen"] = float(result["screen"].replace(",", "."))
    for key in ("sku", "cpu", "gpu", "seller"):
        if normalized(result[key]) is None:
            result[key] = None
    stamp = result["checked_at"]
    checked = now if demo and stamp == "NOW" else datetime.fromisoformat(stamp)
    if checked.tzinfo is None or checked > now:
        raise ValueError
    result["checked_at"] = checked.astimezone(UTC).isoformat(timespec="microseconds")
    return result


def normalized(value: str | None) -> str | None:
    if not value:
        return None
    clean = " ".join(value.casefold().split())
    if clean in {
        "нет",
        "null",
        "n.d.",
        "н/д",
        "не указан",
        "б/н",
        "нет артикула",
        "не указано",
        "none",
        "–",
        "н.д.",
        "-",
        "—",
        "?",
        "unknown",
        "нет данных",
        "неизвестно",
        "n/a",
    }:
        return None
    return clean


def identity(row: dict, source_id: int) -> str:
    gpu = normalized(row["gpu"])
    if gpu:
        gpu = re.sub(r"^(?:nvidia )?(?:geforce )?rtx[ -]*(?=[0-9])", "rtx ", gpu)
    specs = [
        normalized(row["sku"]),
        normalized(row["model"]),
        normalized(row["cpu"]),
        gpu,
        row["ram"],
        row["ssd"],
        row["screen"],
    ]
    # Incomplete configurations remain private to an offer.
    if None in specs:
        specs.extend([source_id, row["external_id"]])
    return json.dumps(specs)
