"""Fetch official / fallback Mark Six draws and persist raw JSON."""
from __future__ import annotations
import csv, json, re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import requests
from .schema import Draw

ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"

# Official HKJC content-server endpoints (often 404 as of late 2026).
HKJC_CANDIDATES = [
    "https://bet.hkjc.com/contentserver/jcbw/cmc/last30draw.json",
    "https://bet.hkjc.com/contentserver/jcbw/cmc/last30draw.js",
]

# Legacy community CSV (may 404).
HKJC_HISTORY_CSV_CANDIDATES = [
    "https://raw.githubusercontent.com/sleepingarhat/hk-mark-six-2002-now/main/data/mark-six.csv",
]

# Active community / mirror sources (CC BY 4.0 where applicable).
ALT_JSON_CANDIDATES = [
    # 369777 free HK history (~2020 onward)
    ("https://369777.cc/api/history-hk.json", "alt369777_history_hk"),
    ("https://369777.cc/api/latest.json", "alt369777_latest"),
    # marksixdata GitHub dataset (HK JSON list)
    (
        "https://raw.githubusercontent.com/marksixdata/marksix-draws-dataset/main/data/hkjc.json",
        "marksixdata_hkjc",
    ),
]

USER_AGENT = "marksix-rd/0.1 research-bot (+https://github.com/stevetsang852/marksix-rd)"


def fetch_raw(url, timeout=30):
    r = requests.get(
        url,
        timeout=timeout,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json,text/plain,*/*"},
        allow_redirects=True,
    )
    return r.status_code, r.headers.get("content-type", ""), r.content


def save_raw_snapshot(payload, label="hkjc"):
    DATA_RAW.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = DATA_RAW / f"{label}_{day}.bin"
    path.write_bytes(payload)
    (DATA_RAW / f"{label}_{day}.txt").write_text(
        payload.decode("utf-8", errors="replace"), encoding="utf-8"
    )
    return path


def _as_int(v):
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    m = re.search(r"\d+", s)
    return int(m.group()) if m else None


def _draw_from_item(item: dict, source: str) -> Draw | None:
    """Build a Draw from dicts that use n1..n6 OR numbers:[6]."""
    if not isinstance(item, dict):
        return None

    nums: list[int | None] = []
    # Prefer explicit numbers list (369777 / marksixdata)
    if isinstance(item.get("numbers"), list) and len(item["numbers"]) >= 6:
        nums = [_as_int(x) for x in item["numbers"][:6]]
    else:
        for i in range(1, 7):
            val = None
            for k in (f"n{i}", f"no{i}", f"num{i}", f"number{i}", f"N{i}"):
                if k in item:
                    val = _as_int(item[k])
                    break
            if val is None and isinstance(item.get("nos"), list) and len(item["nos"]) >= i:
                val = _as_int(item["nos"][i - 1])
            nums.append(val)

    special = None
    for k in ("specialNumber", "special", "sno", "extra", "sNo", "spNo"):
        if k in item:
            special = _as_int(item[k])
            break

    issue = str(
        item.get("id")
        or item.get("issue")
        or item.get("issueNo")
        or item.get("drawNo")
        or item.get("period")
        or ""
    )
    date = str(item.get("date") or item.get("drawDate") or item.get("openDate") or item.get("draw_time") or "")
    # draw_time may be "YYYY-MM-DD HH:MM:SS"
    if len(date) >= 10:
        date = date[:10]

    if all(n is not None for n in nums) and special is not None:
        return Draw(
            issue=issue,
            date=date,
            n1=nums[0],
            n2=nums[1],
            n3=nums[2],
            n4=nums[3],
            n5=nums[4],
            n6=nums[5],
            special=special,
            source=source,
        )
    return None


def parse_hkjc_last30(obj, source: str = "hkjc"):
    if isinstance(obj, list):
        rows = obj
    elif isinstance(obj, dict):
        for key in ("last30Draw", "lastDraw", "data", "draws", "results"):
            if isinstance(obj.get(key), list):
                rows = obj[key]
                break
        else:
            rows = [obj]
    else:
        return []
    out = []
    for item in rows:
        d = _draw_from_item(item, source=source)
        if d:
            out.append(d)
    return out


def parse_alt_json_bytes(payload: bytes, source: str) -> list[Draw]:
    """Parse 369777 / marksixdata style JSON (list or {draws:[...]} or latest)."""
    text = payload.decode("utf-8", errors="replace").strip().lstrip("\ufeff")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return []

    rows: list[Any] = []
    if isinstance(obj, list):
        rows = obj
    elif isinstance(obj, dict):
        # history-hk.json: { lottery, count, draws: [...] }
        if isinstance(obj.get("draws"), list):
            rows = obj["draws"]
        # latest.json: { hong_kong: {...}, macau: {...} }
        elif isinstance(obj.get("hong_kong"), dict):
            rows = [obj["hong_kong"]]
        elif isinstance(obj.get("data"), list):
            rows = obj["data"]
        else:
            rows = [obj]
    out = []
    for item in rows:
        d = _draw_from_item(item, source=source)
        if d:
            out.append(d)
    return out


def parse_any_json_bytes(payload):
    text = payload.decode("utf-8", errors="replace").strip().lstrip("\ufeff")
    if text.startswith("callback(") or text.startswith("jQuery"):
        text = text[text.find("(") + 1 : text.rfind(")")]
    try:
        return parse_hkjc_last30(json.loads(text))
    except json.JSONDecodeError:
        return []


def load_csv(path, source="csv"):
    draws = []
    with path.open(newline="", encoding="utf-8") as f:
        draws.extend(parse_csv_rows(csv.DictReader(f), source=source))
    return draws


def parse_csv_rows(rows, source="csv"):
    draws = []
    for row in rows:
        nums = []
        for i in range(1, 7):
            val = None
            for k in (f"n{i}", f"N{i}", f"no{i}", f"num{i}"):
                if k in row and row[k]:
                    val = int(row[k])
                    break
            nums.append(val)
        special = None
        for k in ("special", "specialNumber", "extra", "sno"):
            if k in row and row[k]:
                special = int(row[k])
                break
        if all(nums) and special:
            draws.append(
                Draw(
                    issue=str(row.get("issue") or row.get("id") or row.get("draw") or ""),
                    date=str(row.get("date") or row.get("drawDate") or "")[:10],
                    n1=nums[0],
                    n2=nums[1],
                    n3=nums[2],
                    n4=nums[3],
                    n5=nums[4],
                    n6=nums[5],
                    special=special,
                    source=source,
                )
            )
    return draws


def parse_history_csv_bytes(payload, source="hkjc-history-csv"):
    text = payload.decode("utf-8-sig", errors="replace")
    return parse_csv_rows(csv.DictReader(text.splitlines()), source=source)


def load_cached_history_csv():
    draws = []
    if not DATA_RAW.exists():
        return draws
    for path in sorted(DATA_RAW.glob("hkjc_history_2002_now*.csv")) + sorted(
        DATA_RAW.glob("hkjc_history_2002_now*.txt")
    ):
        draws.extend(parse_history_csv_bytes(path.read_bytes(), source="hkjc-history-cache"))
    return _dedupe(draws)


def _dedupe(draws):
    seen, out = set(), []
    for d in draws:
        key = d.issue or f"{d.date}-{d.mains}-{d.special}"
        if key in seen:
            continue
        seen.add(key)
        out.append(d)
    out.sort(key=lambda d: (d.date, d.issue))
    return out


def write_processed(draws):
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    path = DATA_PROCESSED / "draws.json"
    path.write_text(
        json.dumps([d.to_dict() for d in _dedupe(draws)], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def load_processed():
    draws = []
    path = DATA_PROCESSED / "draws.json"
    if path.exists() and path.stat().st_size > 2:
        raw = json.loads(path.read_text(encoding="utf-8"))
        draws.extend(
            [
                Draw(
                    issue=r["issue"],
                    date=r["date"],
                    n1=int(r["n1"]),
                    n2=int(r["n2"]),
                    n3=int(r["n3"]),
                    n4=int(r["n4"]),
                    n5=int(r["n5"]),
                    n6=int(r["n6"]),
                    special=int(r["special"]),
                    source=r.get("source", "processed"),
                )
                for r in raw
            ]
        )
    for name, src in (("sample_draws.csv", "sample"), ("gen5_draws.csv", "gen5-seed")):
        p = ROOT / "data" / name
        if p.exists():
            draws.extend(load_csv(p, source=src))
    return _dedupe(draws)


def era_counts(draws):
    from .era import GENS, filter_era

    counts = {key: len(filter_era(draws, key)) for key in GENS}
    counts["all"] = len(draws)
    return counts


def ingest_cli():
    meta: dict[str, Any] = {"tried": [], "parsed": 0, "ok": False}
    all_draws: list[Draw] = []

    # 1) Official HKJC last-30 candidates
    for url in HKJC_CANDIDATES:
        try:
            status, ctype, body = fetch_raw(url)
            snap = save_raw_snapshot(body, label="hkjc")
            meta["tried"].append(
                {
                    "url": url,
                    "status": status,
                    "content_type": ctype,
                    "bytes": len(body),
                    "snap": str(snap),
                }
            )
            parsed = parse_any_json_bytes(body)
            if parsed:
                all_draws.extend(parsed)
                meta["ok"] = True
        except requests.RequestException as exc:
            meta["tried"].append({"url": url, "error": str(exc)})

    # 2) Legacy history CSV
    for url in HKJC_HISTORY_CSV_CANDIDATES:
        try:
            status, ctype, body = fetch_raw(url, timeout=60)
            snap = save_raw_snapshot(body, label="hkjc_history_2002_now")
            parsed = parse_history_csv_bytes(body)
            meta["tried"].append(
                {
                    "url": url,
                    "status": status,
                    "content_type": ctype,
                    "bytes": len(body),
                    "snap": str(snap),
                    "parsed": len(parsed),
                }
            )
            if parsed:
                all_draws.extend(parsed)
                meta["ok"] = True
        except requests.RequestException as exc:
            meta["tried"].append({"url": url, "error": str(exc)})

    # 3) Active alt JSON sources (369777 + marksixdata)
    for url, label in ALT_JSON_CANDIDATES:
        try:
            status, ctype, body = fetch_raw(url, timeout=60)
            snap = save_raw_snapshot(body, label=label)
            parsed = parse_alt_json_bytes(body, source=label)
            meta["tried"].append(
                {
                    "url": url,
                    "status": status,
                    "content_type": ctype,
                    "bytes": len(body),
                    "snap": str(snap),
                    "parsed": len(parsed),
                    "label": label,
                }
            )
            if parsed:
                all_draws.extend(parsed)
                meta["ok"] = True
        except requests.RequestException as exc:
            meta["tried"].append({"url": url, "label": label, "error": str(exc)})

    # 4) Local cached history blobs
    cached = load_cached_history_csv()
    if cached:
        all_draws.extend(cached)
        meta["ok"] = True
        meta["cached_history_csv"] = len(cached)

    merged = _dedupe(all_draws + load_processed())
    write_processed(merged)
    meta["parsed"] = len(all_draws)
    meta["total"] = len(merged)
    meta["era_counts"] = era_counts(merged)
    meta["range"] = {
        "first": merged[0].date if merged else None,
        "last": merged[-1].date if merged else None,
    }
    DATA_RAW.mkdir(parents=True, exist_ok=True)
    (DATA_RAW / "last_ingest_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meta


if __name__ == "__main__":
    print(json.dumps(ingest_cli(), ensure_ascii=False, indent=2))
