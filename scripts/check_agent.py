"""Run synthetic agent cases locally. Only status, counts and measurements leave this script."""
import argparse
import json
import os
from pathlib import Path
from time import monotonic
import tomllib

from rescue_agent import Limits, ProviderError, run_agent
from rescue_build import AssemblyMarket
from rescue_exaone import Exaone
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


def probe(client):
    schema = {"type":"object", "properties":{"ok":{"type":"boolean"}}, "required":["ok"],
              "additionalProperties":False}
    fn = {"name":"probe", "description":"return ok true", "parameters":schema}
    for name, settings in [
        ("native", {"tools":[{"type":"function","function":fn}], "tool_choice":"required"}),
        ("structured", {"response_format":{"type":"json_schema","json_schema":{
            "name":"probe","strict":True,"schema":schema}}}),
    ]:
        try:
            message = client.request([{"role":"user","content":"Call probe if available, otherwise return JSON with ok true."}],
                                     180, **settings)
            if name == "native":
                function = message["tool_calls"][0]["function"]
                valid = function["name"] == "probe" and json.loads(function["arguments"]) == {"ok":True}
            else:
                valid = json.loads(message["content"]) == {"ok":True}
            print(name, valid, client.metrics[-1])
        except (ProviderError, TimeoutError, ValueError, IndexError, KeyError, TypeError):
            print(name, "unconfirmed", client.metrics[-1:])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", choices=["gemini","exaone"])
    parser.add_argument("--temperature", type=float, choices=[0.2,1.0], default=1.0)
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    path = Path(__file__).resolve().parents[1] / ".streamlit/secrets.toml"
    settings = tomllib.loads(path.read_text("utf-8-sig")) if path.exists() else {}
    name = args.provider.upper() + "_API_KEY"
    key = os.environ.get(name) or settings.get(name)
    if not key:
        raise SystemExit(name + " missing")
    adapter = Exaone if args.provider == "exaone" else Gemini
    if args.probe and adapter is Exaone:
        with adapter(key, temperature=args.temperature) as client:
            probe(client)
    market = AssemblyMarket()
    cases = CASES if args.extended else CASES[:2]
    limits = Limits() if adapter is Exaone else Limits(40, 85, 12, 10)
    passed = calls = 0
    started = monotonic()
    for index, (question, status, cost) in enumerate(cases, 1):
        with adapter(key, temperature=args.temperature) as model:
            result = run_agent(market, model, question, secret=key, limits=limits, ask_about_inventory=True)
            rows = result.get("rows", [])
            if result["status"] == "ERROR":
                print("error", result.get("message"))
            amount = rows[0]["total"] if rows else None
            ok = result["status"] == status and amount == cost
            if index == 2:
                ok = ok and bool(rows) and rows[0]["checks"].get("GPU 길이") == "FAIL"
            if index == 3:
                ok = ok and len(result["goal"]["owned_inventory"]) == 2
            if index == 4:
                ok = ok and set(result["goal"]["owned_inventory"]) == {"gpu"}
            if index == 5:
                ok = ok and rows[0]["plan"]["gpu"] == "L-G03" and rows[0]["plan"]["psu"] == "L-P03"
            if index == 6:
                ok = ok and result["goal"]["purchase_conditions"] == {"ram":["new"],"gpu":["used"]}
            passed += ok
            calls += result["calls"]
            tokens = {}
            for field in ("input","output","reasoning"):
                values = [item.get(field) for item in model.metrics]
                tokens[field] = sum(values) if values and None not in values else None
            print(index, ok, result["status"], amount, result["calls"], result["model_seconds"],
                  result["tool_seconds"], tokens, [(l["tool"],l["validation"]) for l in result["logs"]], flush=True)
            if adapter is Exaone:
                print([m.get("limits") for m in model.metrics])
                if any(m.get("limits", {}).get("x-day-rate-limit-remaining") == "0" for m in model.metrics):
                    break
    elapsed = round(monotonic() - started, 2)
    print(dict(passed=passed, attempted=index, seconds=elapsed, average_seconds=elapsed/index,
               calls_for_100=round(calls*100/index, 1)))


if __name__ == "__main__":
    main()
