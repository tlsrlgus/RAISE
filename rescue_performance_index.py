"""Load the project-relative CPU/GPU indices; preserve exact model identity."""
import csv
import re
from collections import defaultdict

URL = "https://github.com/tlsrlgus/RAISE/blob/main/data/PERFORMANCE_INDEX.md"

def source(kind):
    return dict(title=f"PC RESCUE {kind.upper()} 상대 성능 지표", url=URL,
                location="data/performance_index.csv / 모델별 비교 지수",
                source_kind="project_policy", checked_date="2026-12-14")

def load_index(root, anchor_keys):
    cpus, gpus, history = {}, {}, {}
    path = root / "data/performance_index.csv"
    if not path.exists():
        return source("cpu"), cpus, source("gpu"), gpus, history
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            kind, name = row["kind"], row["model"]
            if kind not in ("cpu","gpu") or not name:
                raise ValueError("Invalid performance index row")
            key, = anchor_keys(name, kind)
            if not key:
                continue
            if kind=="cpu":
                single,multi=int(row["single"]),int(row["multi"])
                if min(single,multi)<=0: raise ValueError("Invalid CPU index")
                item=dict(model=name,single=single,multi=multi,snapshot=row["snapshot"],url=URL)
                if key in cpus: raise ValueError("Duplicate CPU index key: "+key)
                cpus[key]=item
            else:
                score=int(row["gpu_index"])
                if score<=0: raise ValueError("Invalid GPU index")
                if key in gpus: raise ValueError("Duplicate GPU index key: "+key)
                gpus[key]=score
                history[key]=dict(snapshot=row["snapshot"])
    return source("cpu"),cpus,source("gpu"),gpus,history
