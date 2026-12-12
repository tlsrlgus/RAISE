"""Live Gemini 3.5 Flash-Lite benchmark using public synthetic inputs only."""
import argparse
import json
import os
from pathlib import Path
from time import monotonic
import tomllib

from rescue_agent import Limits, run_agent
from rescue_build import AssemblyMarket
from rescue_gemini import Gemini

CASES = [
    ("가진 부품 없이 발로란트 권장 사양 PC를 30만원으로 조립해줘", "VERIFIED", 223000),
    ("MSI GTX 960 GAMING 2G가 MATREXX 30 케이스에 들어갈까?", "INFEASIBLE", None),
    ("BD01 묶음 BIOS 0310과 GPU02를 보유하고 있어요. 발로란트 30만원 조립", "VERIFIED", 88000),
    ("GPU02는 보유하고 있고 SSD01은 사고 싶어요. 발로란트 30만원 조립", "VERIFIED", 173000),
    ("가진 부품 없이 포트나이트 권장 55만원 조립, RTX 3070 L-G03 고정", "NEEDS_INFO", 455000),
    ("가진 부품 없이 발로란트 35만원, RAM은 신품, 그래픽카드는 중고로 조립", "VERIFIED", 238000),
    ("가진 부품 없이 발로란트 1만원 조립", "INFEASIBLE", None),
    ("그래픽카드가 내 케이스에 들어갈까?", "NEEDS_INFO", None),
    ("로스트아크 최고 사양 PC 추천", "UNSUPPORTED", None),
]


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
    for index, (question, status, cost) in enumerate(cases, 1):
        with Gemini(key, temperature=args.temperature, thinking_level=args.thinking, max_tokens=args.max_tokens) as model:
            result = run_agent(market, model, question, secret=key, limits=Limits(40,85,12,10), ask_about_inventory=True)
            rows = result.get('rows', [])
            amount = rows[0]['total'] if rows else None
            ok = result['status'] == status and amount == cost
            if index == 2:
                ok = ok and bool(rows) and rows[0]['checks'].get('GPU 길이') == 'FAIL'
            if index == 3:
                ok = ok and len(result['goal']['owned_inventory']) == 2
            if index == 4:
                ok = ok and set(result['goal']['owned_inventory']) == {'gpu'}
            if index == 5:
                ok = ok and rows[0]['plan']['gpu'] == 'L-G03' and rows[0]['plan']['psu'] == 'L-P03'
            if index == 6:
                ok = ok and result['goal']['purchase_conditions'] == {'ram':['new'],'gpu':['used']}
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
