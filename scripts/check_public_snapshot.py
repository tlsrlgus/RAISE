"""Check tracked text files for common exposed tokens and private file paths.
Not a guarantee of absence of secrets or personal information; no secret values printed.
"""
import re
import subprocess
from pathlib import Path

root=Path(__file__).resolve().parents[1]
tracked=subprocess.check_output(["git","ls-files","-z"],cwd=root).decode().split("\0")
patterns={
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "GitHub token": re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"),
    "OpenAI-style key": re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{32,}"),
    "Private key header": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
issues=[]
for name in filter(None,tracked):
    p=root/name
    if p.name in {".env","secrets.toml"} or (p.suffix.lower()==".pdf" and "기말프로젝트_안내" in p.name):
        issues.append((name,"restricted file"))
    if p.name in {"passmark_cpu_snapshot.csv","passmark_gpu_snapshot.csv","cpu_performance.json","gpu_performance.json"}:
        issues.append((name,"removed performance data"))
    if p.suffix.lower() not in {".py",".txt",".md",".csv",".json",".jsonl",".toml",".yaml",".yml",".html",".js",".css"} or name=="scripts/check_public_snapshot.py":
        continue
    try: body=p.read_text(encoding="utf-8-sig")
    except (UnicodeError,OSError): continue
    for label,pattern in patterns.items():
        if pattern.search(body):issues.append((name,label))
for name,issue in issues:print(name,issue)
print("Tracked-file checks:",len(issues),"potential findings; history and manual privacy review excluded")
raise SystemExit(bool(issues))
