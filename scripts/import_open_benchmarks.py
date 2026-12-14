"""Import actual CC0 Blender Open Data measurements, never synthetic scores."""
import argparse
import csv
import datetime
import io
import json
import math
import re
import statistics
import tempfile
import zipfile
import shutil
from collections import defaultdict, Counter
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
AGG = "https://cpugpumatch.com/benchmarks/cpugpumatch-blender-aggregates.csv"
ARCHIVE = "https://opendata.blender.org/snapshots/opendata-latest.zip"
VERSION = "4.5.0"
FIELDS = ("kind","model","score","memory_gb","segment","snapshot","source_url","license","version","backend","sample_count","raw_model")

def request(url):
    return urlopen(Request(url, headers={"User-Agent":"PC-RESCUE academic CC0 benchmark importer/1.0"}), timeout=90)

def clean(name,kind):
    s = re.sub(r"\((?:R|TM)\)|[®™]","",name,flags=re.I)
    s = re.sub(r"\s+CPU(?:\s+@.*)?$","",s,flags=re.I)
    s = re.sub(r"\s+@.*$","",s)
    s = re.sub(r"\s+\d+[- ]Core(?:\s+Processor)?$","",s,flags=re.I)
    s = re.sub(r"\s+(?:Processor|Graphics Device)$","",s,flags=re.I)
    return " ".join(s.split())

def row(kind,name,score,backend,count,url,date):
    try: score=float(score)
    except (ValueError,TypeError): return None
    if kind not in ("cpu","gpu") or not name or not math.isfinite(score) or score<=0:
        return None
    return dict(kind=kind,model=clean(name,kind),score=round(score,3),memory_gb="",segment="",
                snapshot=date,source_url=url,license="CC0-1.0",version=VERSION,backend=backend,sample_count=count,raw_model=name)

def curated(date):
    with request(AGG) as f:
        rows=list(csv.DictReader(io.StringIO(f.read().decode("utf-8-sig"))))
    out=[]
    for r in rows:
        if r["blender_version"]==VERSION:
            item=row(r["device_type"].lower(),r["name"],r["median_samples_per_minute"],r["backend"],int(r["sample_size"]),AGG,date)
            if item: out.append(item)
    print("Curated source:",len(out),"backend/model records",flush=True)
    return out

def unwrap(o):
    if not isinstance(o,dict): return None
    if "data" in o and isinstance(o["data"],dict): return o["data"]
    return o

def records(o):
    if isinstance(o,list):
        for i in o: yield from records(i)
        return
    if isinstance(o,dict) and isinstance(o.get("data"),list):
        yield from records(o["data"])
        return
    d=unwrap(o)
    if not d: return
    v=d.get("blender_version")
    if isinstance(v,dict): v=v.get("version") or v.get("name")
    if str(v)!=VERSION: return
    info=d.get("device_info") or {}
    backend=d.get("device_type") or info.get("device_type") or info.get("compute_device_type")
    devices=info.get("compute_devices") or info.get("devices") or []
    name=d.get("device_name") or info.get("device_name")
    if not name and isinstance(devices,list):
        if len(devices)!=1: return
        dev=devices[0]
        if isinstance(dev,dict): name=dev.get("name") or dev.get("device_name")
    if not isinstance(name,str) or not isinstance(backend,str): return
    kind="cpu" if backend.upper()=="CPU" else "gpu"
    if backend.upper() not in ("CPU","CUDA","OPTIX","HIP","METAL","ONEAPI","OPENCL"): return
    bench=d.get("benchmark") or d.get("benchmarks") or d.get("results") or d
    if isinstance(bench,dict): bench=[bench]
    if not isinstance(bench,list): return
    for b in bench:
        if not isinstance(b,dict): continue
        scene=b.get("scene") or d.get("scene")
        if isinstance(scene,dict): scene=scene.get("name")
        stats=b.get("stats") or b.get("statistics") or d.get("stats") or b
        if not isinstance(stats,dict): continue
        score=stats.get("samples_per_minute")
        if score is None:
            try: score=60*float(stats["number_of_samples"])/float(stats["time_for_samples"])
            except (KeyError,TypeError,ValueError,ZeroDivisionError): pass
        if scene not in ("monster","junkshop","classroom"): continue
        try: score=float(score)
        except (TypeError,ValueError): continue
        if math.isfinite(score) and score>0: yield kind,name,backend.upper(),scene,score

def full(date):
    values=defaultdict(list); n=0
    with tempfile.TemporaryDirectory() as td:
        target=Path(td)/"data.zip"
        with request(ARCHIVE) as src, target.open("wb") as dst:
            shutil.copyfileobj(src,dst,1024*1024)
        print("Archive bytes:",target.stat().st_size,flush=True)
        with zipfile.ZipFile(target) as z:
            for member in z.namelist():
                if not member.endswith((".jsonl",".ndjson",".json")): continue
                with z.open(member) as stream:
                    for line in stream:
                        try: obj=json.loads(line)
                        except (ValueError,UnicodeError): continue
                        if n==0: print("First snapshot keys:",list(obj)[:30] if isinstance(obj,dict) else type(obj).__name__,flush=True)
                        if n==0 or ("4.5.0" in str(obj) and not getattr(full,"printed",False)):
                            d=unwrap(obj)
                            print("Snapshot sample:",repr({k:v for k,v in d.items() if k in ("blender_version","device_info","benchmark","scene","stats","results","device_name","device_type","data")})[:4500],flush=True)
                            if "4.5.0" in str(obj): full.printed=True
                        n+=1
                        for kind,name,backend,scene,score in records(obj):
                            values[kind,name,backend,scene].append(score)
    out=[]
    groups={(k,m,b) for k,m,b,s in values}
    for k,m,b in groups:
        scenes=[values.get((k,m,b,s),[]) for s in ("monster","junkshop","classroom")]
        if all(scenes):
            item=row(k,m,sum(statistics.median(x) for x in scenes),b,min(map(len,scenes)),ARCHIVE,date)
            if item: out.append(item)
    print("Official raw rows:",n,"aggregates:",len(out),flush=True)
    if len(out)<200: raise ValueError("Official snapshot parser produced insufficient rows")
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--full",action="store_true")
    p.add_argument("--output",type=Path,default=ROOT/"data/open_benchmarks.csv")
    args=p.parse_args()
    date=datetime.date.today().isoformat()
    rows=curated(date)
    if args.full: rows+=full(date)
    # One same-version representative per exact model; select fastest supported
    # rendering backend, prefer more samples on a tie. Preserve raw backend.
    best={}
    for r in rows:
        key=(r["kind"],re.sub(r"[^a-z0-9+]","",r["model"].casefold()))
        old=best.get(key)
        if not old or (r["score"],r["sample_count"])>(old["score"],old["sample_count"]): best[key]=r
    rows=sorted(best.values(),key=lambda r:(r["kind"],r["model"].casefold()))
    print("Model totals:",dict(Counter(r["kind"] for r in rows)),flush=True)
    if len(rows)<130: raise ValueError("Insufficient validated real benchmark models")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temp=args.output.with_suffix(".tmp")
    with temp.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    temp.replace(args.output)

if __name__=="__main__": main()
