"""Inspect publicly licensed source formats and save only valid real Blender aggregates."""
import csv
import io
import re
import json
from urllib.request import Request,urlopen
from pathlib import Path

URLS=[
"https://fpshq.com/data/cpu-rating.csv",
"https://fpshq.com/en/data/cpu-rating/",
"https://fpshq.com/en/data/cpu-rating.csv",
"https://fpshq.com/data/cpu-rating.json",
"https://fpshq.com/api/v1/cpus?page=1&per_page=100",
"https://fpshq.com/api/v1/cpus/?page=1&per_page=100",
"https://www.fpshq.com/api/v1/cpus?page=1&per_page=100",
"https://calculatebottleneck.com/api/dataset?format=csv&type=gpu",
"https://calculatebottleneck.com/api/dataset?format=csv&type=cpu",
"https://cpugpumatch.com/benchmarks/cpugpumatch-blender-aggregates.csv",
"https://opendata.blender.org/download/",
"https://opendata.blender.org/benchmarks/query/?group_by=device_name",
]
for url in URLS:
    try:
        with urlopen(Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"*/*"}),timeout=12) as r:
            data=r.read(4_000_000).decode("utf-8-sig",errors="replace")
            print("SOURCE",url,"FINAL",r.url,"TYPE",r.headers.get("Content-Type"),"BYTES",len(data),"HEAD",repr(data[:300]),flush=True)
            for link in re.findall(r'href=["\']([^"\']+)["\']',data):
                if any(k in link.lower() for k in (".csv",".json",".zip",".gz","/download/","/api/")):
                    print("LINK",link[:350],flush=True)
            if "cpugpumatch-blender-aggregates.csv" in url:
                rows=list(csv.DictReader(io.StringIO(data)))
                if len(rows)>300 and "median_samples_per_minute" in rows[0]:
                    Path("data/blender_benchmarks.csv").write_text(data,encoding="utf-8")
                    print("VALID BLENDER ROWS",len(rows),flush=True)
    except Exception as exc:
        print("ERROR",url,str(exc),flush=True)
