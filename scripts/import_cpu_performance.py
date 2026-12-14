"""Import a permission-cleared PassMark CSV snapshot, never scrape a website.

Input columns: model,single,multi,snapshot,url. A local-only merged dataset is
written outside tracked data; supply the same authorized file on deployment.
"""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rescue_games import anchor_keys


def merge(base, rows):
    def key(row):
        keys = anchor_keys(row["model"], "cpu") - {""}
        if len(keys) != 1:
            raise ValueError("invalid model name")
        return next(iter(keys))

    merged = {key(row): row for row in base["records"]}
    seen = set()
    for raw in rows:
        row = {field: raw[field].strip() for field in ("model", "single", "multi", "snapshot", "url")}
        identity = key(row)
        if identity in seen:
            raise ValueError("duplicate model: " + row["model"])
        seen.add(identity)
        if not row["model"] or urlsplit(row["url"]).hostname != "www.cpubenchmark.net" or urlsplit(row["url"]).scheme != "https":
            raise ValueError("invalid source")
        date.fromisoformat(row["snapshot"])
        for field in ("single", "multi"):
            row[field] = int(row[field].replace(",", ""))
            if row[field] <= 0:
                raise ValueError("invalid score")
        if identity not in merged or row["snapshot"] >= merged[identity]["snapshot"]:
            merged[identity] = row
    return {**base, "records": sorted(merged.values(), key=lambda row: row["model"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--authorized", action="store_true", help="confirm permission to use this dataset")
    args = parser.parse_args()
    if not args.authorized:
        parser.error("confirm source permission with --authorized")
    base = json.loads((ROOT / "data/cpu_performance.json").read_text(encoding="utf-8"))
    with args.csv.open(encoding="utf-8-sig", newline="") as handle:
        dataset = merge(base, csv.DictReader(handle))
    models = set()
    with (ROOT / "data/cpus.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            models.update(anchor_keys(row["model"], "cpu") - {""})
    covered = set().union(*(anchor_keys(row["model"], "cpu") for row in dataset["records"]))
    out = ROOT / "data/cpu_performance.local.json"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out)
    print(f"CPU samples: {len(dataset['records'])}; catalog coverage: {len(models & covered)}/{len(models)}")
    print("Uncovered:", ", ".join(sorted(models - covered)))


if __name__ == "__main__":
    main()
