"""Explicit AppTest stress runner. Uses the actual configured Gemini only with --live."""
from argparse import ArgumentParser
from collections import Counter
from contextlib import nullcontext
from copy import deepcopy
import csv
import json
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch

from test_testlist import TestList, SCENARIOS, GPU
import rescue_agent
from rescue_gemini import Gemini


VARIANTS = {
    "normal": [
        "PUBG 권장용 본체, 가진 부품 없이 50만원까지로 맞춰줘.",
        "배틀그라운드 권장으로 본체 한 대 찾아줘. 상한 500,000원이고 전부 사야 해.",
        "오십만 원 대신 정확히 500000원까지 쓸 수 있어. 배그 권장 사양, 재사용품 없어.",
    ],
    "delegate": [
        "PUBG 본체에 50만원 있어. 어떤 부품을 넣을지는 그냥 맡길게. 견적 내줘.",
        "배틀그라운드 본체 예산 500,000원. 내가 잘 모르니 부품 고르는 건 네 판단에 맡겨.",
        "배그 할 데스크톱 50만 원 안에서 사야 해. 부품이랑 매물은 알아서 골라줘.",
    ],
    "owned": [
        f"발로란트 권장용이고 예산은 500,000원. 보유한 {GPU}만은 꼭 그대로 쓰고, 나머지만 사야 해.",
        f"내 {GPU}는 구매 목록에서 빼고 반드시 재사용해줘. 발로 50만원 권장 견적.",
        f"발로란트 권장 맞추고 싶어. {GPU}를 갖고 있으니 이건 고정하고 50만원으로 나머지 사 줘.",
    ],
    "low": [
        "배틀그라운드 권장 기준. 재사용 부품 없고 새로 구성할 본체 비용은 50,000원이 전부야.",
        "가진 건 없는데 5만원 이내로 PUBG 권장 사양 PC를 전부 사고 싶어.",
        "배그 권장으로 부품 모두 구매해. 예산은 50000원까지만 가능해.",
    ],
    "change": [
        "PUBG 권장 본체를 처음부터 주문한다고 가정하고 5만원 안에서 찾아줘. 가진 부품은 없어.",
        "재사용 없이 배그 권장 PC를 조립하려고 해. 쓸 수 있는 건 50,000원까지.",
        "배틀그라운드 권장, 전부 구입, 예산 5만 원. 가상 매물로 견적 보여줘.",
    ],
    "save": [
        "발로란트 권장으로 전부 사야 해. 50만 원 안에서 본체 견적 내줘.",
        "VALORANT 권장용 데스크톱, 상한 500000원. 재사용할 부품은 없어.",
        "발로 권장으로 견적 받아볼래. 보유 부품 없고 예산은 500,000원이야.",
    ],
}


def scenario(tester, name, question, live):
    raw = deepcopy(SCENARIOS[name])
    if not live:
        raw["intent"]["quote"] = question
        if "ownership_quotes" in raw:
            raw["ownership_quotes"] = dict.fromkeys(raw["ownership_quotes"], question)
    app, context = tester.session(raw, live)
    with context:
        app.run()
        app.chat_input[0].set_value(question).run()
        first = app.session_state.turns[-1][1]
        tester.assertFalse(app.exception)
        tester.assertTrue(first.get("goal"), first["status"])
        tester.assertEqual(first["goal"]["budget_krw"], 50000 if name in ("low", "change") else 500000)
        tester.assertEqual(first["goal"]["game_id"], raw["game_id"])
        tester.assertNotIn("quote", app.session_state)
        if name == "owned":
            tester.assertEqual(first.get("needs"), "confirm_parts")
            app.button(key="confirm_parts_0").click().run()
        if name in ("low", "change"):
            tester.assertFalse(first.get("rows"))
            comparison = first["budget_comparison"]
            tester.assertGreater(comparison["gap"], 0)
            tester.assertEqual(comparison["gap"], comparison["total"] - 50000)
            app.button(key="condition_no_0_0")
            app.button(key="condition_yes_0_0")
            if name == "change":
                app.button(key="condition_yes_0_0").click().run()
                tester.assertEqual(app.session_state.goal["budget_krw"], comparison["total"])
        if name != "low":
            row = tester.verified(app)
            result = app.session_state.turns[-1][1]
            tester.assertTrue(result.get("chart"))
            for point, candidate in zip(result["chart"], result["rows"]):
                purchase = [tester.offers[ref] for ref in candidate["plan"].values() if not ref.startswith("OWN-")]
                tester.assertEqual(point["total"], sum(int(offer["price_krw"]) for offer in purchase))
                tester.assertEqual(point["total"], sum(point["costs"].values()))
            tester.assertIn("search_documents", [step["tool"] for step in result["logs"]])
            if name == "owned":
                tester.assertEqual(row["plan"]["gpu"], "OWN-GPU")
                tester.assertEqual(row["costs"]["gpu"], 0)
            if name == "save":
                app.button(key="choose_0").click().run()
                tester.assertNotIn("quote", app.session_state)
                app.button(key="approve_quote_0").click().run()
                tester.assertEqual(app.session_state.quote, row)
                app.button(key="view_quote_2").click().run()
                tester.assertFalse(app.text_area)
        tester.assertFalse(app.exception)
        for _, reply in app.session_state.turns:
            tester.assertEqual([step["tool"] for step in reply.get("activity", []) if step["tool"]],
                               [step["tool"] for step in reply["logs"] if step["validation"].startswith("허용")])


def describe(reply):
    goal = reply.get("goal") or {}
    row = (reply.get("rows") or [{}])[0]
    message = reply.get("message")
    return {
        "status": reply.get("status"),
        "needs": reply.get("needs"),
        "budget": goal.get("budget_krw"),
        "reuse": goal.get("reuse"),
        "targets": goal.get("game_targets") or [goal.get("game_id")],
        "total": row.get("total"),
        "plan": row.get("plan"),
        "quote_status": row.get("status"),
        "budget_comparison": reply.get("budget_comparison"),
        "tool_events": [x["tool"] for x in reply.get("activity", []) if x["tool"]],
        "logs": [[x["tool"], x.get("validation"), x.get("observation")] for x in reply.get("logs", [])],
        "corrections": reply.get("goal_validation_errors"),
        "message": rescue_agent.safe_text(message[:350], 350)
        if isinstance(message, str) and message[:350].strip() else None,
        "calls": reply.get("calls", 0),
    }


def run(args):
    model_call = Gemini.__call__
    agent_call = rescue_agent.run_agent
    outcomes = []
    transport = []
    goal_decisions = []

    def observe_model(client, instructions, payload, timeout, phase):
        before = len(client.metrics)
        try:
            decision = model_call(client, instructions, payload, timeout, phase)
            if phase == "goal" and isinstance(decision, dict):
                goal_decisions.append({
                    "type": decision.get("type"),
                    "review": payload.get("goal_repair", {}).get("code"),
                })
            return decision
        except rescue_agent.ProviderError as error:
            status = client.metrics[-1].get("http_status") if len(client.metrics) > before else None
            transport.append({"phase": phase, "status": status, "retryable": error.retryable})
            raise

    def observe_agent(*a, **kw):
        reply = agent_call(*a, **kw)
        outcomes.append(reply)
        return reply

    TestList.setUpClass()
    tester = TestList()
    root = Path(__file__).resolve().parents[1]
    with (root / "data/assembly/listings.csv").open(encoding="utf-8-sig", newline="") as data:
        tester.offers = {offer["listing_id"]: offer for offer in csv.DictReader(data)}
    names = args.scenario or list(SCENARIOS)
    attempts, successes = Counter(), Counter()
    with args.output.open("x", encoding="utf-8") as output:
        with patch("rescue_agent.run_agent", observe_agent), (
            patch.object(Gemini, "__call__", observe_model) if args.live else nullcontext()
        ):
            for round_index in range(args.max_attempts):
                for name in names:
                    if successes[name] >= args.successes:
                        continue
                    outcomes.clear()
                    transport.clear()
                    goal_decisions.clear()
                    attempts[name] += 1
                    question = SCENARIOS[name]["intent"]["quote"]
                    if round_index:
                        question = VARIANTS[name][(round_index - 1) % len(VARIANTS[name])]
                    start = monotonic()
                    failure = None
                    try:
                        scenario(tester, name, question, args.live)
                    except (AssertionError, KeyError, TypeError, RuntimeError) as error:
                        failure = f"{type(error).__name__}: {str(error)[:200]}"
                    seconds = monotonic() - start
                    if failure is None:
                        successes[name] += 1
                    stages = [describe(reply) for reply in outcomes]
                    calls = sum(stage["calls"] for stage in stages)
                    entry = dict(scenario=name, attempt=attempts[name], question=question,
                                 engine="gemini" if args.live else "scripted", success=failure is None,
                                 failure=failure, seconds=round(seconds, 3), api_calls=calls if args.live else 0,
                                 tool_calls=sum(len(x["tool_events"]) for x in stages),
                                 tool_attempts=sum(len(x["logs"]) for x in stages), transport=transport,
                                 goal_decisions=goal_decisions, turns=stages)
                    output.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
                    output.flush()
                    print(name, attempts[name], successes[name], f"{seconds:.1f}s", calls,
                          failure or "PASS", transport, flush=True)
                    if any(e["status"] in (401, 403, 404, 429) and not e["retryable"] for e in transport):
                        return 2
                    if args.live and not all(successes[n] >= args.successes for n in names):
                        delay = max(0, calls * 4.8 - seconds)
                        sleep(max(delay, 55 if any(e["status"] == 429 for e in transport) else 0))
    return int(any(successes[n] < args.successes for n in names))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scenario", action="append", choices=SCENARIOS)
    parser.add_argument("--successes", type=int, default=5)
    parser.add_argument("--max-attempts", type=int, default=9)
    raise SystemExit(run(parser.parse_args()))

