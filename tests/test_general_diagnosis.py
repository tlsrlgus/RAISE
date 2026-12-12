"""General symptom guidance cannot manufacture a game profile or buying recommendation."""
import unittest

from rescue_agent import run_agent, safe_text
from rescue_build import AssemblyMarket
from rescue_context import recent_history
from test_decisions import Scripted


def general(game, message):
    return {"type": "general_diagnosis", "game": game, "message": message}


class GeneralDiagnosisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def test_synthetic_multi_turn_with_unregistered_game(self):
        turns = []
        goal = None
        messages = [
            ("롤토체스를 하려고 하는데 렉이 걸려",
             "롤토체스의 사양 자료가 없어요. 화면이 끊기나요, 클릭하고 나서 반응이 늦나요?"),
            ("teamfight",
             "롤토체스 이야기로 이어갈게요. 게임을 시작할 때와 전투 중 어느 때 더 끊기나요?"),
            ("캐릭터가 순간이동하고 입력이 한참 뒤에 먹혀",
             "입력 반응이 밀린다면 연결 상태부터 확인해 볼 수 있어요. 다른 온라인 게임에서도 비슷한 일이 있나요?"),
        ]
        for question, text in messages:
            with self.subTest(question=question):
                reply = general("롤토체스", text)
                if goal is None:
                    reply["symptom_quote"] = "렉이 걸려"
                result = run_agent(self.market, Scripted(reply), question,
                                   previous_goal=goal, history=recent_history(turns, {}, safe_text))
                self.assertEqual(result["status"], "NEEDS_INFO")
                self.assertEqual(result["message"], text)
                self.assertEqual(result["calls"], 1)
                self.assertEqual(result["goal"]["general_diagnosis"], {"game": "롤토체스"})
                self.assertFalse(result["logs"])
                self.assertFalse(result.get("rows"))
                goal = result["goal"]
                turns.append((question, result))

    def test_retry_an_unsupported_goal_without_losing_safety(self):
        class Retry(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if not state.get("goal_repair"):
                    return {"type": "unsupported"}
                return self.goal

        reply = general("미등록체스", "미등록체스 사양 자료가 없어요. 시작할 때에도 화면이 끊기나요?")
        reply["symptom_quote"] = "끊겨요"
        result = run_agent(self.market, Retry(reply), "미등록체스가 끊겨요")
        self.assertEqual(result["message"], reply["message"])
        self.assertEqual(result["calls"], 2)
        self.assertNotIn("rows", result)

    def test_alternate_spelling_preserves_general_question(self):
        first = "롤토체스 사양 자료가 없어요. 게임 중 언제 끊기나요?"
        second = "롤토체스 이야기군요. 움직임이 뚝뚝 끊기나요, 아니면 클릭이 늦게 먹나요?"
        class Rewrite(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if state.get("goal_repair"):
                    return general("롤토체스", second)
                return {"type": "clarify", "question": first}
        prior = {"general_diagnosis": {"game": "롤토체스"}, "owned_inventory": {}}
        r = run_agent(self.market, Rewrite({}), "teamfight", previous_goal=prior,
                      history=[{"user": "롤토체스가 끊겨", "assistant": first}])
        self.assertEqual(r["message"], second)
        self.assertEqual(r["goal"], prior)
        self.assertEqual(r["calls"], 2)
        self.assertEqual(r["goal_validation_errors"][0]["code"], "INVALID_REPEATED_DIAGNOSIS")

    def test_purchase_is_grounded_in_buying_context(self):
        question = "롤토체스를 하려고 하는데 컴을 어떻게 사는게 좋을까"
        wording = "롤토체스 사양 자료가 아직 없어요. 컴퓨터 본체에 얼마까지 쓰실 생각인가요?"
        purchase = {"type": "general_purchase", "game": "롤토체스", "message": wording}

        class CorrectIntent(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if not state.get("goal_repair"):
                    return {**general("롤토체스", "화면이 끊기나요?"), "symptom_quote": "화면이 끊겨"}
                return purchase

        result = run_agent(self.market, CorrectIntent({}), question)
        self.assertEqual(result["message"], wording)
        self.assertEqual(result["needs"], "general_purchase")
        self.assertEqual(result["goal"], {"owned_inventory": {}, "general_purchase": {"game": "롤토체스"}})
        self.assertEqual(result["goal_validation_errors"][0]["code"], "INVALID_DIAGNOSIS_SYMPTOM")
        self.assertFalse(result.get("rows"))

        next_wording = "본체 예산 40만 원을 확인했어요. 모니터도 같이 사셔야 하나요?"

        class RetainContext(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if not state.get("goal_repair"):
                    return {"type": "goal", "mode": "optimize", "budget_krw": 400000}
                return {**purchase, "message": next_wording}

        after = run_agent(self.market, RetainContext({}), "본체 40만원 정도", previous_goal=result["goal"])
        self.assertEqual(after["needs"], "general_purchase")
        self.assertEqual(after["message"], next_wording)
        self.assertEqual(after["goal_validation_errors"][0]["code"], "INVALID_GENERAL_CONTEXT")
        self.assertFalse(after.get("rows"))

    def test_registered_purchase_recovers_from_previous_incorrect_turn(self):
        question = "배틀그라운드용 컴퓨터를 사려고 해"
        followup = "새 pc를 구매하려고 해"
        query = "본체에 얼마까지 쓰실 생각인가요?"
        wrong = "이 게임에 적용할 사양 자료가 부족해요. 새 PC를 구매하려는 건지 알려주세요."

        class RecoverRegistered(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if not state.get("goal_repair"):
                    return {"type": "general_purchase", "game": "배틀그라운드", "message": wrong}
                assert any(g["game_id"] == "pubg" for g in state["game_candidates"])
                wording = query if state["question"] == question else "예산을 알려주세요."
                return {"type": "goal", "game_id": "pubg",
                        "intent": {"action": "ask", "need": "budget", "question": wording,
                                   "quote": state["question"]}}

        for request, history in [
            (question, []),
            (followup, [{"user": question, "assistant": wrong}, {"user": followup, "assistant": wrong}]),
        ]:
            with self.subTest(request=request):
                result = run_agent(self.market, RecoverRegistered({}), request, history=history,
                                   ask_about_inventory=True)
                self.assertEqual(result["needs"], "budget")
                self.assertEqual(result["goal"]["game_id"], "pubg")
                expected = query if request == question else "컴퓨터에 얼마까지 쓰실 생각인가요?"
                self.assertEqual(result["message"], expected)
                self.assertEqual(result["calls"], 2)
                self.assertEqual(result["goal_validation_errors"][0]["code"], "INVALID_REGISTERED_GAME_FALLBACK")

    def test_reject_invented_game_number_and_purchase_fields(self):
        for reply in [
            general("다른게임", "자료가 부족해요. 어떤 증상이 있나요?"),
            {**general("미등록체스", "RTX 4090이면 240FPS가 나와요."), "symptom_quote": "끊겨요"},
            {**general("미등록체스", "게임 사양을 확인할 수 없어요."), "budget_krw": 200000},
        ]:
            with self.subTest(reply=reply):
                result = run_agent(self.market, Scripted(reply), "미등록체스가 끊겨요")
                self.assertNotEqual(result.get("message"), reply["message"])
                self.assertFalse(result.get("rows"))
                self.assertFalse((result.get("goal") or {}).get("owned_inventory"))
                self.assertEqual(result["calls"], 2)

    def test_recognized_game_leaves_general_context(self):
        old = {"general_diagnosis": {"game": "롤토체스"}, "owned_inventory": {}}
        question = "그 대신 발로란트 예산 1만원으로 맞춰줘. 가진 부품은 없어"
        class Explain(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "action" and state["final_ready"]:
                    return dict(type="final", reference=state["result_reference"],
                                message="가진 부품이 없다는 조건으로 살펴봤어요.")
                return super().__call__(prompt, state, timeout, phase)
        raw = dict(type="goal", game_id="valorant", budget_krw=10000,
                   intent=dict(action="continue", quote=question, inventory="none"))
        result = run_agent(self.market, Explain(raw), question, previous_goal=old)
        self.assertEqual(result["status"], "INFEASIBLE")
        self.assertEqual(result["narration"], "가진 부품이 없다는 조건으로 살펴봤어요.")
        self.assertEqual(result["goal"]["game_id"], "valorant")
        self.assertNotIn("general_diagnosis", result["goal"])
