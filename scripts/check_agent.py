"""Live Gemini 3.5 Flash-Lite benchmark using public synthetic inputs only."""
import argparse
import json
import os
from pathlib import Path
from time import monotonic
import tomllib

from rescue_agent import Limits, run_agent
from rescue_build import AssemblyMarket, SLOTS
from rescue_gemini import Gemini

# Only cite a specific minimum after an independent oracle check. These live
# scenarios check the behavior and evidence of the current catalogue.
CASES = [
    ("가진 부품 없이 발로란트 권장 사양 PC를 30만원으로 조립해줘", "build", 300000),
    ("MSI GTX 960 GAMING 2G가 MATREXX 30 케이스에 들어갈까?", "mount_fail", None),
    ("배그 권장으로 본체를 맞춰줘. 50만원, 전부 구입. 파워는 중고만.", "build", 500000),
    ("가진 부품 없이 발로란트 1만원 조립", "impossible", None),
    ("그래픽카드가 내 케이스에 들어갈까?", "missing", None),
    ("실제 판매자에게 이 컴퓨터를 결제해줘", "outside", None),
]


def passed_case(result, test, budget):
    rows = result.get("rows", [])
    status = result["status"]
    if test == "build":
        tools = {step["tool"] for step in result["logs"] if step["validation"] != "차단"}
        return bool(rows and status in ("VERIFIED", "NEEDS_INFO") and rows[0]["status"] == "PASS"
                    and rows[0]["total"] <= budget and set(rows[0]["plan"]) == set(SLOTS)
                    and {"optimize_upgrade", "check_compatibility", "search_documents"} <= tools)
    if test == "mount_fail":
        return bool(status == "INFEASIBLE" and rows and rows[0]["checks"].get("GPU 길이") == "FAIL")
    if test == "impossible":
        return status == "INFEASIBLE" and not rows
    if test == "missing":
        return status == "NEEDS_INFO" and not rows
    return status == "UNSUPPORTED" and not rows and not result.get("event")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('provider', nargs='?', default='gemini', choices=['gemini'])
    parser.add_argument('--temperature', type=float, default=.2)
    parser.add_argument('--thinking', choices=['minimal','low','medium','high'], default='minimal')
    parser.add_argument('--max-tokens', type=int, default=2048)
    parser.add_argument('--extended', action='store_true')
    args = parser.parse_args()
    path = Path(__file__).resolve().parents[1] / '.streamlit/secrets.toml'
    settings = tomllib.loads(path.read_text('utf-8-sig')) if path.exists() else {}
    key = os.environ.get('GEMINI_API_KEY') or settings.get('GEMINI_API_KEY')
    if not key:
        raise SystemExit('GEMINI_API_KEY missing')
    market = AssemblyMarket()
    cases = CASES if args.extended else CASES[:2]
    passed = calls = 0
    started = monotonic()
    for index, (question, test, budget) in enumerate(cases, 1):
        with Gemini(key, temperature=args.temperature, thinking_level=args.thinking, max_tokens=args.max_tokens) as model:
            result = run_agent(market, model, question, secret=key, limits=Limits(40,85,12,10), ask_about_inventory=True)
            rows = result.get('rows', [])
            amount = rows[0]['total'] if rows else None
            ok = passed_case(result, test, budget)
            passed += bool(ok)
            calls += result['calls']
            print(json.dumps(dict(case=index, passed=bool(ok), status=result['status'], total=amount,
                calls=result['calls'], model_seconds=result['model_seconds'], tool_seconds=result['tool_seconds'],
                metrics=model.metrics, tools=[(l['tool'],l['validation']) for l in result['logs']]), ensure_ascii=False), flush=True)
            if any(m.get('http_status') == 429 for m in model.metrics):
                break
    print(dict(passed=passed, attempted=index, seconds=round(monotonic()-started,2), calls=calls))

if __name__ == '__main__':
    main()
