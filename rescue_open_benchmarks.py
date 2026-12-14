"""Licensed external game-performance index, independent of physical purchase SKUs."""
import csv
import math
import re
from collections import defaultdict

LICENSE = "CC0-1.0"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
SOURCE_URL = "https://opendata.blender.org/"


def source(kind):
    return dict(title="Blender Open Data 4.5.0 · " + kind.upper() + " (CC0)",
                url=SOURCE_URL, location="Blender 4.5.0 장면 렌더링 실측 점수",
                source_kind="independent_benchmark", checked_date="2026-12-14")


def gpu_values(scores, key):
    # Preserve suffixes, mobile designations and memory variants.
    if not key:
        return []
    values = [scores[key]] if key in scores else []
    if not key.endswith("gb"):
        values.extend(v for k, v in scores.items()
                      if k.startswith(key) and re.fullmatch(r"\d+gb", k[len(key):]))
    if not values and key.endswith("gb"):
        base = re.sub(r"\d+gb$", "", key)
        # Only fall back to a known exact chip when its model prefix is unique.
        matches = [k for k in scores if key.startswith(k) and re.fullmatch(r"\d+gb", key[len(k):])]
        if len(matches) == 1 and key.startswith(("gtx","rtx","rx","arc","radeon")):
            values = [scores[matches[0]]]
    return values


def load_rankings(root, anchor_keys):
    cpus, gpus, history = {}, {}, {}
    path = root / "data/open_benchmarks.csv"
    if not path.exists():
        return source("cpu"), cpus, source("gpu"), gpus, history
    candidates = {"cpu": defaultdict(list), "gpu": defaultdict(list)}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            kind = row["kind"]
            if kind not in candidates or row["license"] != LICENSE or not row["model"].strip():
                raise ValueError("Invalid open benchmark provenance")
            score = float(row["score"])
            if not math.isfinite(score) or score <= 0:
                raise ValueError("Invalid open benchmark score")
            row["score"] = int(score) if score.is_integer() else score
            row["url"] = row["source_url"]
            key, = anchor_keys(row["model"], kind)
            if not key:
                continue
            candidates[kind][key].append(row)
            if kind == "gpu":
                memory = row.get("memory_gb", "").strip()
                if memory.isdecimal() and not key.endswith("gb"):
                    candidates[kind][key + memory + "gb"].append(row)
    # Duplicate names with genuinely different scores remain ambiguous, not fabricated averages.
    for kind, groups in candidates.items():
        for key, rows in groups.items():
            if len({row["score"] for row in rows}) != 1:
                continue
            row = rows[0]
            if kind == "cpu":
                cpus[key] = row
            else:
                gpus[key] = row["score"]
                history[key] = row
    return source("cpu"), cpus, source("gpu"), gpus, history
