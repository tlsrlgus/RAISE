"""Build project-relative indices from hardware specifications, not third-party scores."""
import csv
import io
import json
import math
import re
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path
from urllib.request import urlopen, Request
import shutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rescue_games import anchor_keys

TECH="c731536329f65a802d88aec8ed17219684484f97"
ARCHIVE=f"https://codeload.github.com/GetTechAPI/TechAPI/tar.gz/{TECH}"
DATE="2026-12-14"
FIELDS=("kind","model","single","multi","gpu_index","method","snapshot")
# Independently chosen calibration anchors in arbitrary project units.
# GPU anchors are relative raster-performance estimates, not published benchmark values.
NVIDIA="""8400 GS:3;9500 GT:5;9600 GT:8;9800 GT:10;GT 210:2;GT 220:5;GT 240:8;GT 430:8;GT 520:5;GT 610:5;GT 620:7;GT 630:9;GT 640:12;GT 710:7;GT 730:11;GT 740:16;GT 1030:22;GTS 250:12;GTS 450:15;GTX 260:14;GTX 275:17;GTX 280:18;GTX 285:20;GTX 460:22;GTX 465:20;GTX 470:26;GTX 480:30;GTX 550 Ti:19;GTX 560:25;GTX 560 Ti:29;GTX 570:33;GTX 580:38;GTX 650:23;GTX 650 Ti:31;GTX 650 Ti Boost:38;GTX 660:41;GTX 660 Ti:47;GTX 670:53;GTX 680:60;GTX 750:33;GTX 750 Ti:39;GTX 760:48;GTX 770:60;GTX 780:72;GTX 780 Ti:86;GTX 950:47;GTX 960:60;GTX 970:93;GTX 980:112;GTX 980 Ti:141;GTX 1050:50;GTX 1050 Ti:65;GTX 1060:100;GTX 1060 3GB:88;GTX 1060 5GB:94;GTX 1060 6GB:100;GTX 1070:142;GTX 1070 Ti:166;GTX 1080:184;GTX 1080 Ti:232;GTX 1630:43;GTX 1650:74;GTX 1650 SUPER:105;GTX 1660:124;GTX 1660 SUPER:141;GTX 1660 Ti:147;RTX 2060:170;RTX 2060 SUPER:196;RTX 2070:209;RTX 2070 SUPER:239;RTX 2080:263;RTX 2080 SUPER:281;RTX 2080 Ti:338;RTX 3050:135;RTX 3050 6GB:108;RTX 3050 8GB:135;RTX 3060:224;RTX 3060 8GB:195;RTX 3060 12GB:224;RTX 3060 Ti:290;RTX 3070:330;RTX 3070 Ti:356;RTX 3080:445;RTX 3080 10GB:445;RTX 3080 12GB:470;RTX 3080 Ti:496;RTX 3090:515;RTX 3090 Ti:566;RTX 4060:257;RTX 4060 Ti:325;RTX 4070:416;RTX 4070 SUPER:492;RTX 4070 Ti:545;RTX 4070 Ti SUPER:585;RTX 4080:668;RTX 4080 SUPER:691;RTX 4090:882;RTX 5050:259;RTX 5060:313;RTX 5060 Ti:389;RTX 5070:491;RTX 5070 Ti:654;RTX 5080:755;RTX 5090:1100;Titan X:144;Titan Xp:248;GTX Titan:76;GTX Titan Black:91;GTX Titan Z:100;RTX Titan:351"""
RADEON="""HD 3450:3;HD 4350:4;HD 4670:8;HD 4850:12;HD 4870:15;HD 5450:4;HD 5550:6;HD 5570:8;HD 5670:11;HD 5750:14;HD 5770:17;HD 5850:23;HD 5870:28;HD 6450:5;HD 6570:9;HD 6670:12;HD 6750:14;HD 6770:17;HD 6850:21;HD 6870:27;HD 6950:32;HD 6970:36;HD 7750:20;HD 7770:26;HD 7790:33;HD 7850:37;HD 7870:45;HD 7950:54;HD 7970:64;R5 220:6;R7 240:12;R7 250:20;R7 250X:26;R7 260:28;R7 260X:34;R7 265:40;R7 360:32;R7 370:45;R9 270:45;R9 270X:49;R9 280:55;R9 280X:64;R9 285:61;R9 290:85;R9 290X:94;R9 380:66;R9 380X:74;R9 390:98;R9 390X:108;R9 Fury:119;R9 Fury X:131;RX 460:48;RX 470:82;RX 480:98;RX 550:33;RX 560:51;RX 570:86;RX 580:102;RX 590:114;RX Vega 56:153;RX Vega 64:176;VII:234;RX 5500 XT:99;RX 5600 XT:159;RX 5700:189;RX 5700 XT:211;RX 6400:64;RX 6500 XT:82;RX 6600:200;RX 6600 XT:244;RX 6650 XT:259;RX 6700:277;RX 6700 XT:310;RX 6750 XT:329;RX 6800:385;RX 6800 XT:457;RX 6900 XT:498;RX 6950 XT:530;RX 7600:252;RX 7600 XT:263;RX 7700 XT:374;RX 7800 XT:458;RX 7900 GRE:501;RX 7900 XT:590;RX 7900 XTX:686;RX 9060 XT:363;RX 9070:575;RX 9070 XT:675;RX Vega 8:31;RX Vega 11:39;680M:57;780M:77;890M:99"""
INTELGPU="""Arc A310:57;Arc A380:73;Arc A580:177;Arc A750:217;Arc A770:231;Arc B570:235;Arc B580:273;HD Graphics 2000:4;HD Graphics 3000:6;HD Graphics 4000:10;HD Graphics 4400:13;HD Graphics 4600:15;HD Graphics 520:15;HD Graphics 530:17;HD Graphics 630:20;UHD Graphics 620:20;UHD Graphics 630:21;UHD Graphics 730:25;UHD Graphics 770:31;Iris Xe Graphics:43;Iris Plus Graphics:30"""
def anchors():
    result={}
    for prefix,values in (("GeForce ",NVIDIA),("Radeon ",RADEON),("",INTELGPU)):
        for pair in values.split(";"):
            label,score=pair.split(":")
            result[next(iter(anchor_keys(prefix+label,"gpu")))]=int(score)
    return result
GPU_ANCHORS=anchors()
GPU_ANCHORS.update({"rtx5090d":1080,"rtx5090dv2":1050,"rx9060":310,"rx9070gre":490,"rx9070gre16gb":490,"rtx5070super":535,"rtx5070tisuper":680,"rtx5080super":790})
CPU_CALIBRATION = {"ultra5225":[177,1240],"ultra5225f":[177,1240],"ultra5225t":[163,1020],"ultra5235":[181,1510],"ultra5235t":[169,1180],"ultra5245":[189,1540],"ultra5245t":[176,1220],"ultra5245k":[196,1640],"ultra5245kf":[196,1640],"ultra5250kplus":[205,2090],"ultra5250kfplus":[205,2090],"ultra7265":[200,2300],"ultra7265f":[200,2300],"ultra7265t":[185,1740],"ultra7265k":[208,2450],"ultra7265kf":[208,2450],"ultra7270kplus":[216,2890],"ultra9285":[214,2840],"ultra9285t":[194,2150],"ultra9285k":[221,2990],"ultra9285kf":[221,2990],"ryzen99950x3d2":[252,4230],"ryzen99950x3d2dualedition":[252,4230],"ultra5318h":[178,855],"ultra5322":[170,760],"ultra5325":[176,840],"ultra5332":[177,920],"ultra5335":[181,1020],"ultra5336h":[185,1080],"ultra5338h":[190,1140],"ultra7355":[193,1290],"ultra7356h":[195,1390],"ultra7358h":[201,1480],"ultra7358hx":[209,1870],"ultra7365":[196,1390],"ultra7366h":[199,1510],"ultra9386h":[208,1640],"ultra9388h":[212,1740]}

def num(v,default=0):
    try:
        x=float(v)
        return x if math.isfinite(x) and x>0 else default
    except (ValueError,TypeError): return default

def year(d):
    try: return min(2026,max(1980,int(str(d.get("release_date",""))[:4])))
    except (ValueError,TypeError): return 2012

def name_clean(s):
    s=re.sub(r"\((?:R|TM)\)|[®™]","",s,flags=re.I)
    s=re.sub(r"\s+CPU(?:\s+@.*)?$","",s,flags=re.I)
    s=re.sub(r"\s+@.*$","",s)
    s=re.sub(r"\s+\d+[- ]Core(?:\s+Processor)?$","",s,flags=re.I)
    return " ".join(s.split())

def cpuscore(d,name,y):
    # Annual trend used only if architectural data are absent. Core throughput and clock
    # are independently weighted; desktop and mobile suffixes are not interchangeable.
    k=next(iter(anchor_keys(name,"cpu")))
    if k in CPU_CALIBRATION:
        single,multi=CPU_CALIBRATION[k]
        return single,multi,"calibration"
    s=1.0; cores=num(d.get("cores")); threads=num(d.get("threads"))
    boost=num(d.get("boost_clock_ghz"),num(d.get("base_clock_ghz")))
    arch=str(d.get("architecture") or "").casefold()
    fallback=False
    m=re.fullmatch(r"i([3579])(\d{3,5})([a-z]*)",k)
    ry=re.fullmatch(r"ryzen([3579])(\d{4})([a-z0-9]*)",k)
    if m:
        tier,digits,suf=int(m[1]),m[2],m[3]
        gen=int(digits[:2]) if len(digits)==5 else int(digits[0]) if len(digits)==4 else 1
        gen=max(1,min(15,gen))
        ipc=[0,.48,.62,.70,.78,.83,.89,.94,.99,1.02,1.05,1.15,1.35,1.43,1.45,1.55][gen]
        y=max(y,2008+gen)
        if not cores:
            fallback=True
            cores=({3:2,5:4,7:4,9:8}[tier] if gen<=7 else {3:4,5:6,7:8,9:10}[tier] if gen<=11 else {3:4,5:10,7:16,9:24}[tier])
        if not threads: threads=cores*(1.5 if tier>=7 or gen>=10 else 1)
        if not boost: boost=(3.0+gen*.13+(tier-3)*.09)*(.80 if suf in ("u","y") else 1)
        s=ipc
    elif ry:
        tier,digits,suf=int(ry[1]),ry[2],ry[3]
        gen=int(digits[0])
        s={1:.81,2:.87,3:1.04,4:1.04,5:1.23,6:1.24,7:1.46,8:1.40,9:1.63}.get(gen,1.0)
        if "zen 4" in arch:s=1.46
        elif "zen 5" in arch:s=1.63
        elif "zen 3" in arch:s=1.23
        elif "zen 2" in arch:s=1.04
        if not cores: cores={3:4,5:6,7:8,9:12}[tier];fallback=True
        if not threads:threads=cores*2
        if not boost:boost=3.5+gen*.18+(tier-3)*.08
    else:
        s=max(.09,min(1.7,.43*1.075**(y-2008)))
        for term,v in (("netburst",.24),("k8",.34),("k10",.48),("bulldozer",.50),("piledriver",.57),("steamroller",.62),("excavator",.67),("goldmont",.51),("silvermont",.38),("tremont",.65),("gracemont",.91),("conroe",.43),("penryn",.46),("nehalem",.49),("sandy bridge",.62),("ivy bridge",.70),("haswell",.78),("skylake",.89),("zen 5",1.63),("zen 4",1.46),("zen 3",1.23),("zen 2",1.04)):
            if term in arch:s=v;break
        if not cores:
            fallback=True
            if "core2quad" in k or "phenomx4" in k or "phenomiix4" in k or "athlonx4" in k:cores=4
            elif "phenomiix6" in k:cores=6
            elif "core2duo" in k or "athlon64x2" in k or "athlon iix2" in k:cores=2
            elif re.search(r"fx[4689]\d{3}",k):cores=int(re.search(r"fx([4689])",k)[1]);s=.55
            elif "celeron" in k or "pentium" in k:cores=2 if y>=2006 else 1
            else:cores=4 if y>=2013 else 2 if y>=2005 else 1
        if not threads:threads=cores
        if not boost:boost=min(4.7,max(.45,2.6+(y-2010)*.10))
    if "x3d" in k:s*=1.13
    if re.search(r"(?:u|y)$",k) and not num(d.get("boost_clock_ghz")):boost*=.85
    single=max(1,round(24*s*boost))
    pcores=num(d.get("p_cores")); ecores=num(d.get("e_cores"))
    effective=(pcores+.52*ecores) if pcores and ecores else cores
    multi=max(single,round(single*effective*(1+.32*max(0,min(1,threads/max(1,cores)-1)))*.79))
    return single,multi,"family-estimate" if fallback or not d else "spec-estimate"

def gpuscore(d,name,y):
    key=next(iter(anchor_keys(name,"gpu")))
    if key in GPU_ANCHORS:return GPU_ANCHORS[key],"calibration"
    # Actual model name preserved. Only a suffix on a known family gets the family estimate.
    matches=[(k,v) for k,v in GPU_ANCHORS.items() if key.startswith(k) and re.fullmatch(r"(?:\d+gb|laptop(?:gpu)?|mobile|m|ddr[345]|gddr[356x]+|oem|oc|m?maxq)",key[len(k):])]
    if matches:
        k,val=max(matches,key=lambda x:len(x[0]));suffix=key[len(k):]
        factor=.72 if "laptop" in suffix or "mobile" in suffix or suffix=="m" else .70 if "maxq" in suffix else .67 if "ddr4" in suffix else 1
        return max(1,round(val*factor)),"family-estimate"
    arch=str(d.get("architecture") or "").casefold()
    cores=num(d.get("cuda_cores"),num(d.get("stream_processors"),num(d.get("shader_cores"))))
    clk=num(d.get("boost_clock_mhz"),num(d.get("base_clock_mhz")))
    bw=num(d.get("memory_bandwidth_gbps"))
    mem=num(d.get("memory_gb"))
    fp=num(d.get("fp32_tflops"),cores*clk*2/1e6 if cores and clk else 0)
    if fp:
        # Architecture efficiency and bandwidth temper raw compute throughput.
        coef=1.0
        for term,v in (("blackwell",1.17),("ada",1.28),("ampere",1.0),("turing",1.12),("pascal",1.0),("maxwell",.92),("kepler",.70),("fermi",.56),("rdna 4",1.25),("rdna 3",1.08),("rdna 2",1.15),("rdna",.98),("vega",.72),("gcn",.68),("polaris",.76),("alchemist",.86),("battlemage",1.03)):
            if term in arch:coef=v;break
        score=100*(fp/4.3)**.77*coef
        if bw:score*=max(.65,min(1.18,(bw/192)**.12))
        if mem and mem<3:score*=.80
        return max(1,round(score)),"spec-estimate"
    # Missing specs: use conservative historical baseline adjusted by explicit product segment.
    v=max(1,12*1.16**(y-2008))
    if any(x in key for x in ("integrated","uhd","iris","gma","hdgraphics","mobile")):v*=.35
    if any(x in key for x in ("quadro","firepro","tesla","radeonpro")):v*=.85
    return max(1,round(v)),"family-estimate"

def main():
    rows={}
    def add(kind,d,name=None,priority=1):
        name=name_clean(name or d.get("name") or "")
        if not name:return
        key=next(iter(anchor_keys(name,kind)))
        if not key:return
        y=year(d)
        if kind=="cpu":
            s,m,method=cpuscore(d,name,y);g=""
        else:
            g,method=gpuscore(d,name,y);s=m=""
        row=dict(kind=kind,model=name,single=s,multi=m,gpu_index=g,method=method,snapshot=DATE)
        strength={"calibration":3,"spec-estimate":2,"family-estimate":1}[method]
        rank=(strength,priority)
        old=rows.get((kind,key))
        if old is None or rank>old[0]:rows[kind,key]=(rank,row)
    with tempfile.TemporaryDirectory() as td:
        archive=Path(td)/"techapi.tgz"
        with urlopen(Request(ARCHIVE,headers={"User-Agent":"PC-RESCUE course project"}),timeout=120) as src,archive.open("wb") as out:
            shutil.copyfileobj(src,out)
        print("Catalog archive bytes",archive.stat().st_size,flush=True)
        with tarfile.open(archive,"r:gz") as t:
            for member in t:
                parts=member.name.split("/")
                if len(parts)<5 or parts[1]!="data" or parts[2] not in ("cpu","gpu") or not member.name.endswith(".json") or not member.isfile():continue
                try:
                    raw=json.load(t.extractfile(member))
                except (ValueError,OSError):continue
                if not isinstance(raw,dict):continue
                # Explicit whitelist: third-party benchmark fields are not imported or read.
                fields=("name","release_date","architecture","cores","threads","p_cores","e_cores","boost_clock_ghz","base_clock_ghz","cuda_cores","stream_processors","shader_cores","boost_clock_mhz","base_clock_mhz","memory_bandwidth_gbps","memory_gb","fp32_tflops")
                d={k:raw[k] for k in fields if k in raw}
                if not d.get("release_date") and len(parts)>4 and parts[4].isdigit():d["release_date"]=parts[4]
                add(parts[2],d)
    # Cover every exact model already in the app catalog without treating it as an actual SKU.
    for kind,table,col in (("cpu","cpus","model"),("gpu","gpus","gpu_chip")):
        with (ROOT/"data"/(table+".csv")).open(encoding="utf-8-sig",newline="") as f:
            for d in csv.DictReader(f):
                name=d[col];key=next(iter(anchor_keys(name,kind)))
                if (kind,key) not in rows:add(kind,{},name,0)
    for prefix,values in (("GeForce ",NVIDIA),("Radeon ",RADEON),("",INTELGPU)):
        for pair in values.split(";"):
            name,score=pair.split(":")
            add("gpu",{},prefix+name,0)
    # Chip-only GPU entries derive from explicit variants; preserve both variant and bare keys.
    for (kind,key),(rank,row) in list(rows.items()):
        if kind!="gpu":continue
        m=re.fullmatch(r"(.*?)(?:\s+|\()(\d+)\s*GB\)?",row["model"],re.I)
        if not m:continue
        base=m[1].strip();k=next(iter(anchor_keys(base,"gpu")))
        if (kind,k) not in rows:
            copy=dict(row,model=base,method="family-estimate")
            rows[kind,k]=((0,0),copy)
        elif rows[kind,k][0]==(0,0) and rows[kind,k][1]["gpu_index"]>row["gpu_index"]:
            rows[kind,k][1]["gpu_index"]=row["gpu_index"]
    out=sorted((v[1] for v in rows.values()),key=lambda r:(r["kind"],r["model"].casefold()))
    print("Model counts",dict(Counter(r["kind"] for r in out)),flush=True)
    print("Method counts",dict(Counter(r["method"] for r in out)),flush=True)
    counts=Counter(r["kind"] for r in out)
    if counts["cpu"]<4500 or counts["gpu"]<1800:raise ValueError("Catalog coverage below minimum")
    path=ROOT/"data/performance_index.csv"
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(out)

if __name__=="__main__":main()
