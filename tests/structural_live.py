"""Opt-in live Gemini and Streamlit checks for the two structural regressions."""
import argparse
import json
import time
from pathlib import Path
from unittest.mock import patch

from final_stress import describe
from rescue_agent import ProviderError
from rescue_gemini import Gemini
from test_testlist import TestList


GROUPS = [
    ["롤 권장 사양으로 보유품 없이 전부 구매할 본체 50만원 안에서 견적 내줘."],
    ["배틀그라운드용 컴퓨터를 구매하고 싶어요", "예산은 200만원입니다", "ASUS GTX 1060 3GB를 갖고 있어요",
     "다른 보유 부품은 없고 나머지는 전부 구매할게", "특별히 선호하는 조건은 없어. 알아서 골라줘",
     "가성비 중심으로 견적을 내줘", "성능 중심으로 다시 맞춰줘", "예산은 150만원으로 줄여줘"],
]


def main(output, intake=False):
    original = Gemini.__call__
    calls, errors, choices = [], [], []

    def observe(model, *args):
        calls.append(args[-1])
        try:
            out = original(model, *args)
        except ProviderError as exc:
            code = model.metrics[-1].get("http_status") if model.metrics else None
            errors.append([code, exc.retryable, exc.cause])
            raise
        if args[-1] == "goal":
            intent = out.get("intent") or {}
            choices.append(dict(type=out.get("type"), action=intent.get("action"),
                                ownership_fields=list(out.get("owned_inventory") or {}),
                                facts=intent.get("facts"), inventory=intent.get("inventory"),
                                reuse=intent.get("reuse"), objective=intent.get("objective")))
        return out

    TestList.setUpClass()
    test = TestList()
    with patch.object(Gemini, "__call__", observe), output.open("x", encoding="utf8") as ledger:
        for group in ([GROUPS[1][:5]] if intake else GROUPS):
            app, _ = test.session({}, True)
            app.run()
            for text in group:
                calls.clear()
                errors.clear()
                choices.clear()
                start = time.monotonic()
                app.chat_input[0].set_value(text).run(timeout=150)
                test.assertFalse(app.exception)
                result = app.session_state.turns[-1][1]
                goal = result.get("goal") or {}
                row = describe(result)
                row.update(input=text, calls=len(calls), seconds=round(time.monotonic()-start, 3),
                           transport=errors, decisions=choices, owned=goal.get("owned_inventory"),
                           reported=goal.get("reported_inventory"), basis=goal.get("performance_basis"),
                           chart=bool(result.get("chart")))
                if result.get("rows"):
                    try:
                        test.verified(app)
                        row["verified"] = True
                    except AssertionError:
                        row["verified"] = False
                    row["comparison"] = [e["value"] for e in result["rows"][0].get("evidence", [])
                                         if e["rule_id"].startswith("RULE_G3D_")]
                print(json.dumps(row, ensure_ascii=False), file=ledger, flush=True)
                if any(code in (401, 403, 404, 429) and not retry for code, retry, _ in errors):
                    raise SystemExit(2)
                time.sleep(max(1, len(calls)*4.6 - row["seconds"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", required=True, type=Path, help="New JSONL file for quota-limited API requests")
    parser.add_argument("--intake", action="store_true", help="Run only the five-turn intake regression")
    options = parser.parse_args()
    main(options.live, options.intake)
