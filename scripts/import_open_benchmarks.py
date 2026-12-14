"""Download openly licensed FPSHQ rankings and paginated catalog; write compact offline RAG table."""
import argparse
import csv
import datetime
import io
import json
import math
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://fpshq.com"
LICENSE = "CC BY 4.0"
FIELDS = ("kind","model","score","memory_gb","segment","snapshot","source_url","license")


def get(url):
    if urlsplit(url).hostname != "fpshq.com":
        raise ValueError("Unexpected source")
    req = Request(url, headers={"User-Agent": "PC-RESCUE academic open-data importer/1.0",
                                "Accept": "application/json,text/csv,*/*"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as response:
                return response.read(8_000_001).decode("utf-8-sig")
        except (HTTPError, OSError) as exc:
            if attempt == 2:
                raise
            time.sleep(4 * (attempt + 1))


def items(payload, kind):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in (kind + "s", "items", "results", "data", "rows", "catalog"):
            if key in payload:
                try:
                    return items(payload[key], kind)
                except ValueError:
                    pass
    raise ValueError("No catalog rows in API response")


def parse_row(raw, kind, url, snapshot):
    if not isinstance(raw, dict):
        return
    model = next((raw.get(k) for k in (kind, "name", "model", "title", "full_name") if isinstance(raw.get(k), str) and raw[k].strip()), None)
    if not model:
        return
    score_key = "gaming_score" if kind == "cpu" else "bench_score"
    score = raw.get(score_key)
    try:
        score = float(str(score).replace(" ", "").replace(",", ""))
    except (ValueError, TypeError):
        return
    if not math.isfinite(score) or score <= 0:
        return
    memory = raw.get("memory_gb", raw.get("vram_gb", "")) if kind == "gpu" else ""
    try:
        memory = str(int(float(memory))) if float(memory).is_integer() and float(memory) > 0 else ""
    except (ValueError, TypeError, OverflowError):
        memory = ""
    segment = str(raw.get("segment", raw.get("type", "")) or "")
    if segment.lower() in ("laptop", "mobile", "notebook") and not re.search(r"laptop|mobile|notebook|[0-9]m\b", model, re.I) and kind == "gpu":
        model += " Laptop GPU"
    return dict(kind=kind, model=model.strip(), score=int(score) if score.is_integer() else score,
                memory_gb=memory, segment=segment, snapshot=snapshot, source_url=url, license=LICENSE)


def download(kind, snapshot):
    rows = []
    ranking_url = f"{BASE}/data/{kind}-rating.csv"
    try:
        csv_rows = list(csv.DictReader(io.StringIO(get(ranking_url))))
        rows.extend(filter(None, (parse_row(r, kind, f"{BASE}/en/data/{kind}-rating/", snapshot) for r in csv_rows)))
        print(kind, "ranking rows", len(rows), flush=True)
    except Exception as exc:
        print(kind, "ranking unavailable:", str(exc), flush=True)
    seen_pages = set()
    for page in range(1, 81):
        url = f"{BASE}/api/v1/{kind}s?page={page}&per_page=100"
        try:
            raw = items(json.loads(get(url)), kind)
        except Exception as exc:
            print(kind, "API stopped at page", page, str(exc), flush=True)
            break
        signature = json.dumps(raw, sort_keys=True)
        if not raw or signature in seen_pages:
            break
        seen_pages.add(signature)
        count = len(rows)
        rows.extend(filter(None, (parse_row(r, kind, url, snapshot) for r in raw)))
        print(kind, "page", page, "scored", len(rows)-count, flush=True)
        if len(raw) < 100:
            break
        time.sleep(2.2)
    # Ranking and catalog can overlap. Prefer explicit named ranking rows, preserve distinct VRAM variants.
    unique = {}
    for row in rows:
        key = (re.sub(r"[^a-z0-9+]", "", row["model"].lower()), row["memory_gb"])
        unique.setdefault(key, row)
    return list(unique.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data/open_benchmarks.csv")
    args = parser.parse_args()
    date = datetime.date.today().isoformat()
    rows = []
    for kind, minimum in (("cpu", 350), ("gpu", 150)):
        current = download(kind, date)
        if len(current) < minimum:
            raise SystemExit(f"{kind}: only {len(current)} scored rows, refusing incomplete snapshot")
        rows += current
    rows.sort(key=lambda row: (row["kind"], row["model"].casefold(), row["memory_gb"]))
    path = args.output
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)
    print(f"Saved {len(rows)} actual source index rows to {path}")


if __name__ == "__main__":
    main()
