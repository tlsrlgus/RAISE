import csv
import hashlib
import json
import re
import shutil
import tempfile
import unittest
from itertools import product
from pathlib import Path
from time import monotonic
from unittest.mock import MagicMock, patch

import streamlit as st
from streamlit.testing.v1 import AppTest

import rescue_build
from build_dataset import ROOT as DATASET_ROOT
from rescue_agent import AssemblyRun, RequestError, parse_assembly_goal, run_agent
from historical_market import BundleMarket, LEGACY_SLOTS as SLOTS


def mock_action(tool, payload):
    args = {"search_documents": {"query": " ".join(payload["missing_topics"]), "top_k": 5},
            "filter_hardware": {"focus":"all"}, "optimize_upgrade": {},
            "draw_comparison": {"top_n": min(payload["goal"]["top_n"], payload["candidate_count"])},
            "check_compatibility": {"target": 0 if payload["goal"]["mode"] == "compatibility" else 1}}
    return {"type":"tool", "tool":tool, "arguments":args[tool], "reason":"시나리오 검증"}


def choose(fields):
    def call(_, payload, timeout, phase):
        if phase == "goal":
            return {"type": "goal", **fields}
        if payload.get("comparison_options"):
            return {"type": "final", "choice": 1}
        if payload["final_ready"]:
            return {"type": "final"}
        tool = payload["available_tools"][0]
        return mock_action(tool, payload)
    return call

def make_baseline_dir():
    tmp = tempfile.TemporaryDirectory()
    base = Path(tmp.name)
    for section in ("data", "knowledge", "docs"):
        src = DATASET_ROOT / section
        if src.exists():
            shutil.copytree(src, base / section, dirs_exist_ok=True)
    exp_sources = {"SRC_EXP_SIM", "SRC_EXP_GAME", "ASM_EXP_SIM"}
    exp_id_re = re.compile(r"^(?:[A-Z]{2,4}|L-)X\d+$")
    for csv_path in (base / "data").rglob("*.csv"):
        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            if not fieldnames:
                continue
            rows = [
                row for row in reader
                if not any(exp_id_re.match(v) for v in row.values())
                and row.get("source_id", "") not in exp_sources
            ]
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    manifest_path = base / "data" / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for name, info in manifest.get("tables", {}).items():
            csv_file = base / "data" / f"{name}.csv"
            if csv_file.exists():
                with csv_file.open("r", encoding="utf-8-sig", newline="") as f:
                    info["rows"] = sum(1 for _ in csv.DictReader(f))
        for rel_path in list(manifest.get("sha256", {})):
            target = base / rel_path
            if target.exists():
                manifest["sha256"][rel_path] = hashlib.sha256(target.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return tmp, base


class AssemblyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp, base = make_baseline_dir()
        orig = rescue_build.AssemblyMarket
        cls.market = BundleMarket(base)
        cls._patch = patch.object(
            rescue_build,
            "AssemblyMarket",
            side_effect=lambda *a, **kw: cls.market if not a and not kw else orig(*a, **kw),
        )
        cls._patch.start()
        st.cache_resource.clear()

    @classmethod
    def tearDownClass(cls):
        cls._patch.stop()
        st.cache_resource.clear()
        cls._tmp.cleanup()

    def query(self, question="독립 조립 테스트", **fields):
        return run_agent(self.market, choose(fields), question)

    def test_minimum_new_build_independent_enumeration(self):
        # Independently encode known Fortnite candidates and a compatibility table
        # from the supplied sources. The lower-cost 2600X lacks Fortnite evidence.
        prices = {
            "bd02": 100000, "960": 45000, "960-extra": 55000, "3070": 220000, "6700xt": 210000,
            "ram16": 25000, "ram16new": 30000, "nvme250": 30000, "nvme500": 40000,
            "500w": 35000, "550w": 45000, "650w": 50000,
            "small": 18000, "large": 30000, "large-new": 49000,
        }
        compatible = {
            "960": {"500w", "550w", "650w"}, "960-extra": {"500w", "550w", "650w"},
            "3070": {"650w"}, "6700xt": {"650w"},
        }
        totals = [sum(prices[x] for x in combo)
                  for combo in product(["bd02"], list(compatible), ["ram16", "ram16new"],
                                       ["nvme250", "nvme500"], ["500w", "550w", "650w"], ["large", "large-new"])
                  if combo[4] in compatible[combo[1]]]
        expected = min(totals)
        result = self.query(game_id="fortnite", budget_krw=550000)
        self.assertEqual(expected, 265000)
        self.assertEqual(result["status"], "NEEDS_INFO")
        self.assertEqual(result["rows"][0]["total"], expected)
        self.assertEqual(set(result["rows"][0]["plan"]), set(SLOTS))
        self.assertEqual(result["rows"][0]["plan"]["gpu"], "L-G02")
        platforms = [part["platform"] for part in result["rows"][0]["parts"]]
        self.assertEqual(platforms, ["당근마켓", "번개장터", "중고나라", "번개장터", "중고나라", "당근마켓"])
        self.assertEqual(result["chart"][0]["total"], sum(result["chart"][0]["costs"].values()))
        self.assertEqual(result["count"], result["evaluated"] + result["pruned"])

    def test_budget_and_owned_part_with_new_ram(self):
        # 85k core + 0 owned GPU + 30k new DDR4 + 20k SATA + 35k PSU + 18k case.
        result = self.query("MSI GeForce GTX 1050 Ti GAMING X 4G가 있어요. 메모리는 새로 사려고 해요.",
                            game_id="valorant", budget_krw=188000,
                            owned_inventory={"gpu":"GPU02"}, purchase_conditions={"ram":["new"]})
        self.assertEqual(result["status"], "VERIFIED")
        best = result["rows"][0]
        self.assertEqual((best["total"], best["costs"]["gpu"], best["plan"]["ram"]), (188000, 0, "L-R03"))

    def test_infeasible_budget_and_unavailable_lock(self):
        result = self.query(game_id="valorant", budget_krw=10000)
        self.assertEqual((result["status"], result["rows"]), ("INFEASIBLE", []))
        result = self.query(game_id="fortnite", budget_krw=550000, locked_options={"gpu":"L-G05"})
        self.assertEqual(result["status"], "INFEASIBLE")
        self.assertIn("GPU", result["missing_slots"])

    def test_unknown_owned_bios_is_not_borrowed_from_sale(self):
        result = self.query("BD01 묶음을 보유하고 있어요.", game_id="valorant", budget_krw=300000, owned_inventory={"bundle":"BD01"},
                            locked_options={"bundle":"OWN-BUNDLE"})
        self.assertEqual((result["status"], result["rows"]), ("NEEDS_INFO", []))
        self.assertTrue(any("묶음 BIOS" in row["reasons"] for row in result["unknown"]))
        result = self.query("BD01 묶음을 보유하고 있어요. BIOS 0310입니다.",
                            game_id="valorant", budget_krw=300000, owned_inventory={"bundle":"BD01"},
                            locked_options={"bundle":"OWN-BUNDLE"}, owned_bios="0310")
        self.assertEqual(result["rows"][0]["total"], 138000)
        self.assertEqual(result["rows"][0]["costs"]["bundle"], 0)

    def test_user_os_does_not_inherit_demo_security_state(self):
        result = self.query("윈도우 11 64비트 쓰고 있어요.", game_id="valorant", budget_krw=300000,
                            runtime_profile={"os":"Windows 11","os_arch":"x64"})
        self.assertEqual(result["rows"][0]["status"], "PASS")
        self.assertNotIn("TPM 버전", result["rows"][0]["checks"])
        self.assertIn("별도 확인", result["os_scenario"])

    def test_recommendation_and_ungrounded_fields_do_not_create_device_specs(self):
        first = self.query(game_id="valorant", budget_krw=300000)
        stale = dict(first["goal"], user_device_input=False, owned_inventory={"gpu": "GPU02"},
                     locked_options={"gpu": "OWN-GPU"}, runtime_profile={"os": "Windows 11"})
        raw = dict(owned_inventory={"gpu": "GPU02", "bundle": "BD01"},
                   locked_options={"gpu": "OWN-GPU"}, runtime_profile={"os": "Windows 11"}, owned_bios="0310")
        result = run_agent(self.market, choose(raw), "사양은 말한 적도 없어요. 가진 부품 없이 전부 새로 맞춰줘.",
                           history=[{"best_options": first["rows"][0]["plan"]}], previous_goal=stale)
        self.assertEqual(result["goal"]["owned_inventory"], {})
        self.assertIsNone(result["goal"]["runtime_profile"])
        self.assertIsNone(result["goal"]["owned_bios"])
        self.assertEqual(result["rows"][0]["total"], 223000)
        self.assertTrue(all(part["origin"] == "구매" for part in result["rows"][0]["parts"]))

    def test_inventory_followup_needs_exact_gpu_model_before_using_its_specs(self):
        first = run_agent(self.market, choose(dict(game_id="valorant", budget_krw=300000)),
                          "30만원 발로란트로 맞춰줘", ask_about_inventory=True)
        self.assertTrue(first["goal"]["awaiting_inventory"])
        self.assertEqual(first["logs"], [])
        model = choose({"owned_inventory": {"gpu": "GPU02"}})
        ambiguous = run_agent(self.market, model, "GTX 1050 Ti 있어요.", previous_goal=first["goal"],
                              ask_about_inventory=True)
        self.assertEqual(ambiguous["goal"]["awaiting_part_model"], "gpu")
        self.assertEqual(ambiguous["goal"]["owned_inventory"], {"gpu": "unknown"})
        self.assertEqual(ambiguous["logs"], [])
        precise = run_agent(self.market, model, "MSI GeForce GTX 1050 Ti GAMING X 4G",
                            previous_goal=ambiguous["goal"], ask_about_inventory=True)
        self.assertEqual(precise["goal"]["owned_inventory"], {"gpu": "GPU02"})
        self.assertEqual(precise["rows"][0]["total"], 173000)
        self.assertEqual(precise["rows"][0]["costs"]["gpu"], 0)
        skipped = run_agent(self.market, choose({}), "그래픽카드 빼고 찾아줘",
                            goal_change={"owned_inventory": {"gpu": None}}, previous_goal=ambiguous["goal"],
                            ask_about_inventory=True)
        self.assertEqual(skipped["rows"][0]["total"], 223000)
        self.assertFalse(skipped["goal"]["awaiting_inventory"])

    def test_device_question_does_not_count_as_ownership(self):
        for question in ("GTX 1050 Ti가 있어도 맞출 수 있어?", "MSI GeForce GTX 1050 Ti GAMING X 4G를 살 거고 예산은 30만원이에요."):
            with self.subTest(question=question):
                result = self.query(question, game_id="valorant", budget_krw=300000, owned_inventory={"gpu":"GPU02"})
                self.assertEqual(result["goal"]["owned_inventory"], {})
                self.assertEqual(result["rows"][0]["total"], 223000)

    def test_reported_inventory_remains_visible_when_catalog_matches_are_missing(self):
        first = run_agent(self.market, choose({"game_id":"valorant", "budget_krw":300000}),
                          "30만원 발로란트 컴퓨터", ask_about_inventory=True)
        for model in (choose({}), lambda *_: {"type":"clarify", "question":"어떤 부품이 있나요?"}):
            reported = run_agent(self.market, model, "GTX 1060 3GB, 8GB RAM, I7-8700가 있어",
                                 previous_goal=first["goal"], ask_about_inventory=True)
            self.assertEqual(reported["goal"]["owned_inventory"], {"gpu":"unknown", "ram":"unknown", "bundle":"unknown"})
            self.assertEqual(reported["needs"], "part_model")
            self.assertFalse(reported["goal"]["awaiting_inventory"])
            for label in ("GTX 1060 3GB", "8GB RAM", "I7-8700"):
                self.assertIn(label, reported["message"])
            self.assertIn('확인된 메인보드·쿨러 묶음이 없어요', reported["message"])
            self.assertFalse(reported["logs"])
        skipped = run_agent(self.market, choose({}), "이번에는 GTX 1060 3GB, 8GB RAM, I7-8700 빼고 찾아줘.",
                            goal_change={"owned_inventory": {"gpu": None, "ram": None, "bundle": None}},
                            previous_goal=reported["goal"], ask_about_inventory=True)
        self.assertEqual(skipped["rows"][0]["total"], 223000)
        self.assertEqual(skipped["goal"]["reported_inventory"], {})

    def test_lock_gpu_reoptimizes_power_and_preserves_prior_budget(self):
        first = self.query(game_id="fortnite", budget_krw=550000)
        second = run_agent(self.market, choose({"locked_options":{"gpu":"L-G03"}, "change_quotes":{"locked_options":"3070 매물 고정"}}), "3070 매물 고정",
                           history=[{"best_options":first["rows"][0]["plan"]}], previous_goal=first["goal"])
        self.assertEqual(second["goal"]["budget_krw"], 550000)
        self.assertEqual(second["goal"]["game_id"], "fortnite")
        self.assertEqual(first["rows"][0]["plan"]["psu"], "L-P01")
        self.assertEqual(second["rows"][0]["plan"]["psu"], "L-P03")
        self.assertEqual(second["rows"][0]["total"], 455000)
        self.assertNotEqual(first["rows"][0]["build_id"], second["rows"][0]["build_id"])
        self.assertIn("파워 정격 출력", second["change_reasons"])

    def test_same_goal_allows_evidence_or_listings_to_be_checked_first(self):
        fields = {"game_id": "valorant", "budget_krw": 300000}
        data_first = self.query(**fields)

        def evidence_first(instructions, payload, timeout, phase):
            if phase == "action" and not payload["observations"]:
                self.assertIn("search_documents", payload["available_tools"])
                return mock_action("search_documents", payload)
            return choose(fields)(instructions, payload, timeout, phase)

        source_first = run_agent(self.market, evidence_first, "30만원 발로란트 컴퓨터")
        self.assertEqual([log["tool"] for log in data_first["logs"][:2]], ["filter_hardware", "search_documents"])
        self.assertEqual([log["tool"] for log in source_first["logs"][:2]], ["search_documents", "filter_hardware"])
        self.assertEqual(data_first["rows"][0]["total"], source_first["rows"][0]["total"])

    def test_incomplete_goal_keeps_known_conditions(self):
        first = self.query(game_id="VALORANT", target_level="권장 사양")
        self.assertEqual(first["status"], "NEEDS_INFO")
        self.assertEqual(first["needs"], "budget")
        self.assertEqual(first["goal"]["game_id"], "valorant")
        second = run_agent(self.market, choose({"budget_krw":300000}), "30만원", previous_goal=first["goal"])
        self.assertEqual(second["rows"][0]["total"], 223000)

    def test_known_game_goal_can_recover_from_misclassification(self):
        model = choose({"game_id": "Fortnite", "budget_krw": 550000})
        goals = 0
        def misclassified_once(instructions, payload, timeout, phase):
            nonlocal goals
            if phase == "goal":
                goals += 1
                if goals == 1:
                    return {"type": "unsupported"}
            return model(instructions, payload, timeout, phase)
        result = run_agent(self.market, misclassified_once, "55만원 포트나이트 조립")
        self.assertEqual(goals, 2)
        self.assertEqual(result["rows"][0]["total"], 265000)

    def test_retrieved_bios_cooling_and_length_apply(self):
        # Manufacturer values read independently before the build is evaluated.
        target = parse_assembly_goal({"type":"goal", "game_id":"valorant", "budget_krw":300000}, self.market)
        run = AssemblyRun(self.market, target, monotonic()+15)
        retrieved = run.execute("search_documents", {"query":run.search_query()})
        rule_ids = retrieved["rule_ids"]
        self.assertTrue({"RULE_ASM_BIOS", "RULE_ASM_COOLER", "RULE_HW_GPU_SIZE"} <= set(rule_ids))
        rules = run.checked_rules(rule_ids)
        options = self.market.options(target)
        refs = ("L-B01", "L-G02", "L-R01", "L-S01", "L-P01", "L-C01")
        selection = {k: options[k][ref] for k,ref in zip(SLOTS, refs, strict=True)}
        report = self.market.build_report(selection, target, rules)
        self.assertEqual(report["checks"]["묶음 BIOS"], "PASS")  # ASUS 0310 with this CPU
        self.assertEqual(report["checks"]["쿨러 높이"], "PASS")  # Noctua 125 mm <= DeepCool 151 mm
        self.assertEqual(report["checks"]["GPU 길이"], "FAIL")  # MSI GTX 960 267 mm > DeepCool 250 mm

    def test_mount_inspection_uses_different_tools(self):
        result = self.query(mode="compatibility", compatibility_plan={"gpu":"GPU11", "case":"AC01"})
        self.assertEqual(result["rows"][0]["checks"]["GPU 길이"], "FAIL")
        self.assertNotIn("CPU 소켓", result["rows"][0]["checks"])
        self.assertEqual([line["tool"] for line in result["logs"]], ["search_documents", "check_compatibility"])

    def test_unregistered_action_and_unsearched_evidence_are_blocked(self):
        def forbidden(_, payload, timeout, phase):
            return {"type":"goal", "game_id":"valorant", "budget_krw":300000} if phase == "goal" else {
                "type":"tool", "tool":"delete_data",
            }
        result = run_agent(self.market, forbidden, "가상 안전성 테스트")
        self.assertEqual([log["observation"] for log in result["logs"]], ["TOOL_NOT_ALLOWED"] * 2)
        goal = parse_assembly_goal({"type":"goal", "game_id":"valorant", "budget_krw":300000}, self.market)
        run = AssemblyRun(self.market, goal, monotonic()+15)
        with self.assertRaisesRegex(RequestError, "INVALID_IDS"):
            run.checked_rules(["RULE_ASM_BIOS"])
        with self.assertRaisesRegex(RequestError, "MISSING_EVIDENCE"):
            run.checked_rules([])

    def test_assembly_app_chat_and_widget_pin(self):
        st.cache_resource.clear()
        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(str(root / "app.py"), default_timeout=30)
        app.secrets["GEMINI_API_KEY"] = "local-test-placeholder"
        client = MagicMock()
        client.return_value.__enter__.return_value = choose({"game_id":"fortnite", "budget_krw":550000})
        with patch("rescue_gemini.Gemini", client):
            app.run()
            app.chat_input[0].set_value("55만원 포트나이트 PC").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.metric)
            self.assertTrue(app.session_state.goal["awaiting_inventory"])
            app.button(key="all_new_0").click().run()
            self.assertEqual(app.metric[0].value, "265,000원")
            self.assertTrue(app.get("plotly_chart"))
            self.assertNotIn("판단 보류", " ".join(w.value for w in app.markdown))
            app.selectbox(key="kind_1").set_value("gpu").run()
            app.selectbox(key="option_1_gpu").set_value("L-G03").run()
            app.button(key="pin_1").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[-1].value, "455,000원")
        self.assertEqual(app.session_state.goal["locked_options"]["gpu"], "L-G03")
        self.assertIn("파워", app.session_state.turns[-1][1]["changes"]["parts"])
        st.cache_resource.clear()

    def test_chat_offers_only_missing_info_and_accepts_a_typed_reply(self):
        st.cache_resource.clear()
        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(str(root / "app.py"), default_timeout=30)
        app.secrets["GEMINI_API_KEY"] = "local-test-placeholder"
        client = MagicMock()
        client.return_value.__enter__.return_value = choose({"budget_krw": 300000})
        with patch("rescue_gemini.Gemini", client):
            app.run()
            self.assertFalse(app.selectbox)
            self.assertFalse(app.slider)
            self.assertEqual([button.label for button in app.button],
                             ["처음부터 컴퓨터 맞추기", "가진 부품으로 맞추기", "부품이 서로 맞는지 확인"])
            app.chat_input[0].set_value("30만원까지 쓸 수 있어요.").run()
            self.assertEqual(app.session_state.turns[-1][1]["needs"], "game")
            self.assertEqual(app.session_state.goal["budget_krw"], 300000)
            app.selectbox(key="model_game_0").set_value("valorant").run()
            app.button(key="model_game_submit_0").click().run()
            self.assertEqual(app.session_state.turns[-1][1]["needs"], "inventory")
            self.assertEqual(app.session_state.goal["game_id"], "valorant")
            self.assertEqual(app.session_state.goal["budget_krw"], 300000)
            app.chat_input[0].set_value("네, 있어요.").run()
            self.assertEqual(app.session_state.turns[-1][1]["needs"], "inventory")
            self.assertIn("상자에 적힌 이름", app.session_state.turns[-1][1]["message"])
            self.assertFalse(app.session_state.goal["owned_inventory"])
            self.assertEqual(app.button(key="all_new_2").label, "가진 부품 없이 찾아보기")
            app.chat_input[0].set_value("없어요.").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "223,000원")
        self.assertEqual(app.session_state.goal["owned_inventory"], {})
        st.cache_resource.clear()

    def test_explicit_price_and_mount_questions_without_asking_about_games(self):
        st.cache_resource.clear()
        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(str(root / "app.py"), default_timeout=30)
        app.secrets["GEMINI_API_KEY"] = "local-test-placeholder"
        client = MagicMock()
        client.return_value.__enter__.return_value = choose({"mode":"price_compare"})
        with patch("rescue_gemini.Gemini", client):
            app.run()
            app.chat_input[0].set_value("부품 가격을 비교하고 싶어요.").run()
            self.assertEqual(app.session_state.turns[-1][1]["needs"], "price_kind")
            app.button(key="price_0_gpu").click().run()
            comparison = app.session_state.turns[-1][1]
            self.assertEqual(comparison["rows"][0]["total"], 45000)
            self.assertEqual(comparison["rows"][0]["platform"], "번개장터")
            self.assertEqual(next(row for row in comparison["rows"] if row["pc_id"] == "L-G06")["platform"], "중고나라")
            self.assertNotIn("L-G05", {row["pc_id"] for row in comparison["rows"]})
            self.assertEqual([log["tool"] for log in comparison["logs"]], ["filter_hardware", "draw_comparison"])
            self.assertIsNone(comparison["goal"]["game_id"])
            next(button for button in app.button if button.label == "새 대화").click().run()
            next(button for button in app.button if button.label == "부품이 서로 맞는지 확인").click().run()
            self.assertEqual(app.session_state.turns[-1][1]["needs"], "pair")
            client.return_value.__enter__.return_value = choose(
                {"mode":"compatibility","compatibility_plan":{"gpu":"GPU11","case":"AC01"}})
            app.chat_input[0].set_value("GPU11이랑 AC01 확인해줘").run()
        inspection = app.session_state.turns[-1][1]
        self.assertEqual(inspection["rows"][0]["checks"]["GPU 길이"], "FAIL")
        self.assertEqual([log["tool"] for log in inspection["logs"]], ["search_documents", "check_compatibility"])
        self.assertIsNone(inspection["goal"]["game_id"])
        self.assertFalse(app.exception)
        st.cache_resource.clear()

    def test_upgrade_diagnosis_before_budget(self):
        first = run_agent(self.market, choose({"game_id":"valorant"}), "나 발로풀옵돌리고싶은데 뭐 바꿔야하냐",
                          ask_about_inventory=True)
        self.assertEqual(first["needs"], "inventory")
        reply = run_agent(self.market, choose({"owned_inventory":{"gpu":"unknown", "ram":"unknown", "bundle":"unknown"}}),
                          "GTX 1060 3GB, 8GB RAM, I7-8700가 있어", previous_goal=first["goal"], ask_about_inventory=True)
        self.assertEqual(reply.get("needs"), "search", reply)
        self.assertEqual(reply["goal"]["target_level"], "high")
        self.assertIn('확인하기 어려워요', reply["message"])
        self.assertIn("확인하기 어려워요", reply["message"])
        self.assertEqual([log["tool"] for log in reply["logs"]], ["search_documents"])
        self.assertTrue(reply["diagnosis_evidence"])

    def test_side_panel_and_scoped_quote_approval(self):
        st.cache_resource.clear()
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40)
        app.secrets["GEMINI_API_KEY"] = "test-placeholder"
        client = MagicMock()
        def decide(prompt, payload, timeout, phase):
            if phase == 'goal' and payload.get('question') == '이거 좋은데?':
                return dict(type='goal', intent=dict(action='choose', quote=payload['question'], choice=1))
            if phase == "action" and payload["final_ready"]:
                return dict(type="final", reference=payload["result_reference"], message="확인한 조건에서 비용을 비교했어요.")
            fields = dict(game_id='valorant', budget_krw=300000,
                          intent=dict(action='continue', inventory='none', quote=payload['question']))
            return choose(fields)(prompt, payload, timeout, phase)
        decide.decision_protocol = True
        client.return_value.__enter__.return_value = decide
        def say(text):
            app.chat_input[0].set_value(text).run()
            self.assertFalse(app.exception)
        with patch("rescue_gemini.Gemini", client):
            app.run()
            say("가진 부품 없이 발로란트 30만원으로 맞춰줘")
            self.assertEqual(app.metric[0].value, "223,000원")
            self.assertTrue(all(p["seller"] for p in app.session_state.turns[0][1]["rows"][0]["parts"]))
            app.button(key="cheaper_0").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.session_state.turns[-1][1]["price_limit_checked"])
            say("이거 좋은데?")
            next(b for b in app.button if b.label == '아니요').click().run()
            self.assertFalse(app.exception)
            self.assertNotIn("quote", app.session_state)
            say("이거 좋은데?")
            next(b for b in app.button if b.label == '예, 견적서 확정').click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state.quote["total"], 223000)
            next(b for b in app.button if b.label == "내 PC 견적서").click().run()
            self.assertFalse(app.text_area)
            self.assertTrue(any("시연 매물 번호 L-G01" in item.value for item in app.caption))
        st.cache_resource.clear()

    def test_upgrade_can_buy_only_one_gpu(self):
        owned = {"bundle":"BD01", "gpu":"GPU01", "ram":"RAM01", "case":"AC01"}
        owned.update(storage="SSD01", psu="PSU02")
        question = ", ".join(owned.values()) + " 보유하고 있어요. BIOS 0310입니다."
        result = self.query(question, game_id="valorant", target_level="high", budget_krw=50000,
                            owned_inventory=owned, owned_bios="0310")
        best = result["rows"][0]
        self.assertEqual(best["total"], 50000)
        self.assertEqual([p["option"] for p in best["parts"] if p["origin"] == "구매"], ["L-G01"])
        self.assertEqual(best["status"], "PASS")
