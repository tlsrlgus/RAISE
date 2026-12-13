"""TESTLIST.TXT. Run normally offline, or explicitly pass --live for Gemini."""
from contextlib import nullcontext
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest
from app import recovery_options
from rescue_recovery import APPROVE, DECLINE
from rescue_agent import ProviderError, run_agent, budget_evidence
from rescue_build import AssemblyMarket, SLOTS
from test_decisions import Scripted


def decision(q, inventory="unchanged", action="continue", meta=None, **fields):
    return dict(type="goal", intent=dict(action=action, inventory=inventory, quote=q, **(meta or {})), **fields)


GPU = "MSI GeForce GTX 1050 Ti GAMING X 4G"
NORMAL = "배그 권장 사양으로 50만 원 이하 컴퓨터 맞춰줘. 가진 부품은 없어."
DELEGATE = "배그 본체 50만원 컴퓨터 잘 모르니까 그냥 네가 알아서 해줘."
OWN = f"발로란트 권장 50만원, {GPU} 가지고 있어. 이건 꼭 재사용하고 나머지 다 맞춰줘."
LOW = "배그 권장 사양으로 5만 원에 맞춰줘. 가진 부품 없어."
SAVE = "발로란트 권장 50만원 새로 맞춰줘. 가진 거 없어."
SCENARIOS = dict(
    normal=decision(NORMAL,"none",game_id="pubg",budget_krw=500000),
    delegate=decision(DELEGATE,game_id="pubg",budget_krw=500000,meta={"execution":"delegate"}),
    owned=decision(OWN,"include_missing",game_id="valorant",budget_krw=500000,
                   owned_inventory={"gpu":GPU},ownership_quotes={"gpu":OWN},
                   meta={"facts":{"gpu":"owned"},"reuse":{"gpu":"required"}}),
    low=decision(LOW,"none",game_id="pubg",budget_krw=50000),
    change=decision(LOW,"none",game_id="pubg",budget_krw=50000),
    save=decision(SAVE,"none",game_id="valorant",budget_krw=500000),
)


def decide_conditions(app, *approved):
    """Choose every proposal, then confirm the batch once."""
    index = len(app.session_state.turns) - 1
    proposals = recovery_options(app.session_state.turns[-1][1])
    if len(proposals) == 1:
        app.button(key=f"condition_{'yes' if 0 in approved else 'no'}_{index}_0").click().run()
        return
    for position in range(len(proposals)):
        app.radio(key=f"condition_decision_{index}_{position}").set_value(
            APPROVE if position in approved else DECLINE).run()
    app.button(key=f"condition_apply_{index}").click().run()


class TestList(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def run_goal(self, raw, previous=None, model=Scripted):
        return run_agent(self.market,model(raw),raw["intent"]["quote"],previous_goal=previous,ask_about_inventory=True)

    def session(self, raw, live=False):
        self.client = MagicMock()
        self.client.return_value.__enter__.return_value = Scripted(raw)
        a = AppTest.from_file(str(ROOT / "app.py"),default_timeout=120)
        if not live:
            a.secrets["GEMINI_API_KEY"]="test-placeholder"
        return a, nullcontext() if live else patch("rescue_gemini.Gemini",self.client)

    def verified(self,a):
        self.assertFalse(a.exception)
        r=a.session_state.turns[-1][1]
        self.assertTrue(r.get("rows"),r.get("needs") or r["status"])
        row=r["rows"][0]
        self.assertEqual(row["status"],"PASS")
        self.assertEqual(set(row["plan"]),set(SLOTS))
        self.assertLessEqual(row["total"],r["goal"]["budget_krw"])
        self.assertEqual(sum(p["cost"] for p in row["parts"]),row["total"])
        for p in row["parts"]:
            if p["origin"]=="보유":
                self.assertEqual(p["cost"],0)
                continue
            offer=self.market.offers.loc[p["option"]]
            self.assertEqual((int(offer.price_krw),offer.seller,offer.platform,
                              self.market.product_name(offer.kind,offer.product_id)),
                             (p["cost"],p["seller"],p["platform"],p["after"]))
        self.assertIn("check_compatibility",[x["tool"] for x in r["logs"]])
        self.assertTrue(a.button(key=f"choose_{len(a.session_state.turns)-1}"))
        return row

    def scenario(self,name,live=False):
        raw=SCENARIOS[name]
        a,ctx=self.session(raw,live)
        with ctx:
            a.run()
            a.chat_input[0].set_value(raw["intent"]["quote"]).run()
            first=a.session_state.turns[0][1]
            if name=="owned":
                a.button(key="confirm_parts_0").click().run()
            if name in ("low","change"):
                self.assertFalse(first.get("rows"))
                comp=first["budget_comparison"]
                self.assertEqual(comp["gap"],comp["total"]-50000)
                self.assertGreater(comp["gap"],0)
                self.assertTrue(recovery_options(first))
                if name=="change":
                    decide_conditions(a, 0)
                    self.assertEqual(a.session_state.goal["budget_krw"],comp["total"])
            if name!="low":
                row=self.verified(a)
                if name=="owned":
                    self.assertEqual(row["plan"]["gpu"],"OWN-GPU")
                if name=="save":
                    a.button(key="choose_0").click().run()
                    self.assertNotIn("quote",a.session_state)
                    a.button(key="approve_quote_0").click().run()
                    self.assertEqual(a.session_state.quote,row)
                    a.button(key="view_quote_2").click().run()
                    self.assertFalse(a.text_area)
            self.assertFalse(a.exception)
            calls=0
            for _,r in a.session_state.turns:
                calls+=r.get("calls",0)
                self.assertEqual([x["tool"] for x in r.get("activity",[]) if x["tool"]],
                                 [x["tool"] for x in r["logs"] if x["validation"].startswith("허용")])
            return calls

    def test_20_six_sessions(self):
        for name in SCENARIOS:
            with self.subTest(name=name):
                self.scenario(name)

    def test_02_03_07_missing_information_then_delegate(self):
        q="발로란트 하고 싶은데 뭘 바꿔야 할지 모르겠어."
        first=self.run_goal(decision(q,action="diagnose",game_id="valorant"))
        self.assertEqual(first["needs"],"inventory")
        self.assertNotIn("optimize_upgrade",[x["tool"] for x in first["logs"]])
        q="배그 권장 사양으로 5만 원에 맞춰줘."
        first=self.run_goal(decision(q,game_id="pubg",budget_krw=50000))
        self.assertEqual(first["needs"],"inventory")
        second=self.run_goal(decision("컴퓨터 잘 모르니까 그냥 네가 알아서 해줘.",
                                      meta={"execution":"delegate"}),first["goal"])
        self.assertGreater(second["budget_comparison"]["gap"],0)
        self.assertEqual(len(recovery_options(second)),2)

    def test_04_ambiguous_label_then_full_model(self):
        q="RTX 3060 가지고 있어. 배그 할 건데 나머지만 30만 원 이하로 맞춰줘."
        meta={"facts":{"gpu":"owned"},"reuse":{"gpu":"required"}}
        first=self.run_goal(decision(q,"include_missing",game_id="pubg",budget_krw=300000,
                             owned_inventory={"gpu":"RTX 3060"},ownership_quotes={"gpu":q},meta=meta))
        self.assertEqual(first["needs"],"part_model")
        self.assertFalse(first.get("rows"))
        label=self.market.product_name("gpu","GPU07")
        second=self.run_goal(decision(label,owned_inventory={"gpu":label},ownership_quotes={"gpu":label},
                                      meta=meta),first["goal"])
        self.assertEqual(second["needs"],"confirm_parts")
        goal=dict(second["goal"],confirmed_parts={"gpu":"GPU07"})
        result=run_agent(self.market,Scripted({}),"보유 확인",previous_goal=goal,goal_change={},ask_about_inventory=True)
        self.assertTrue(result.get("complete"))
        self.assertEqual(set(self.market.options(result["goal"])["gpu"]),{"OWN-GPU"})
        for row in result["rows"]:
            self.assertEqual(row["costs"]["gpu"],0)
            self.assertEqual(row["status"],"PASS")
        self.assertTrue(result["rows"] or recovery_options(result))

    def test_04_noop_platform_defaults_preserve_ownership(self):
        raw=deepcopy(SCENARIOS["owned"])
        raw["intent"]["platforms"]={"당근마켓":"allow","번개장터":"allow","중고나라":"allow"}
        raw["intent"]["chip_brands"]={"cpu":"any","gpu":"any"}
        result=self.run_goal(raw)
        self.assertEqual(result["needs"],"confirm_parts")
        self.assertEqual(result["goal"]["reuse"],{"gpu":"required"})
        prior={**result["goal"],"excluded_platforms":["당근마켓"]}
        result=self.run_goal(raw,prior)
        self.assertEqual(result["goal"]["excluded_platforms"],["당근마켓"])
        self.assertEqual(result["goal_validation_errors"][0]["code"],"INVALID_CONSTRAINT_QUOTE")

    def test_05_10_inspection_not_purchase(self):
        for q,cpu,board,meta,expected in (
            ("라이젠 3600에 B450 메인보드 쓰는데 CPU만 업그레이드하고 싶어.",
             "라이젠 3600","B450 메인보드",{"replace_slot":"cpu"},"UNKNOWN"),
            ("라이젠 5600이랑 B760 메인보드로 컴퓨터 맞춰줘.","라이젠 5600","B760",{},"FAIL"),
        ):
            r=self.run_goal(decision(q,mode="compatibility",compatibility_plan={"cpu":cpu,"board":board},meta=meta))
            self.assertEqual(r["rows"][0]["checks"]["CPU 소켓"],expected)
            self.assertIsNone(r["rows"][0]["total"])
            self.assertNotIn("optimize_upgrade",[x["tool"] for x in r["logs"]])
        r=self.run_goal(decision("CPU03에 AB01을 쓰는데 CPU만 바꾸고 싶어",mode="compatibility",
                                compatibility_plan={"cpu":"CPU03","board":"AB01"},meta={"replace_slot":"cpu"}))
        candidates=r["rows"][0]["replacement_candidates"]
        self.assertTrue(candidates)
        self.assertTrue(all(c["bios_reference"] and c["part"]["part"]=="CPU" for c in candidates))

    def test_05_compatibility_can_use_references_without_ownership(self):
        q="라이젠 3600에 B450 메인보드 쓰는데 CPU만 업그레이드하고 싶어."
        r=self.run_goal(decision(q,mode="compatibility",
                                compatibility_plan={"cpu":"라이젠 3600","board":"B450 메인보드"},
                                meta={"facts":{"cpu":"owned","board":"owned"},"replace_slot":"cpu"}))
        self.assertEqual(r["goal"]["owned_inventory"],{})
        self.assertEqual(r["rows"][0]["checks"]["CPU 소켓"],"UNKNOWN")
        self.assertIn("check_compatibility",[step["tool"] for step in r["logs"]])

    def test_14_performance_uses_higher_official_profile(self):
        r=self.run_goal(decision("발로란트 50만원 권장 사양만 충족하면 되니까 무조건 가장 싸게 맞춰줘.",
                                "none",game_id="valorant",budget_krw=500000,meta={"objective":"cost"}))
        self.assertTrue(r["rows"])
        s=self.run_goal(decision("이번에는 같은 예산에서 성능이 가장 좋게 맞춰줘.",
                                 meta={"objective":"performance"}),r["goal"])
        self.assertEqual(s["goal"]["budget_krw"],500000)
        self.assertEqual(s["goal"]["target_level"],"high")
        self.assertIn("optimize_upgrade",[step["tool"] for step in s["logs"]])

    def test_17_contradictory_text(self):
        from rescue_dialogue import consistent_narration
        explanation="예산을 충족하는 구성을 찾지 못했습니다."
        self.assertEqual(consistent_narration(explanation,{"verified_build":False}),explanation)
        class Incorrect(Scripted):
            def __call__(self,prompt,state,timeout,phase):
                if state.get("final_ready"):
                    return dict(type="final",reference=state["result_reference"],
                                message="호환성 검증이 끝났고 예산을 충족한 견적을 찾았어요.")
                return super().__call__(prompt,state,timeout,phase)
        result=self.run_goal(SCENARIOS["low"],model=Incorrect)
        self.assertFalse(result.get("narration"))
        self.assertTrue(recovery_options(result))

    def test_19_read_only(self):
        prior=self.run_goal(SCENARIOS["normal"])["goal"]
        for q,kind,message in (
            ("배그가 자꾸 튕겨.","conversation","오류 문구가 보이나요?"),
            ("CPU가 뭐야?","conversation","컴퓨터에서 명령을 처리하는 부품이에요."),
            ("3060이랑 4060 차이가 뭐야?","conversation","서로 다른 세대의 그래픽카드예요."),
            ("오늘 점심 뭐 먹지?","unsupported","PC 관련 질문을 도와드릴 수 있어요."),
        ):
            r=run_agent(self.market,Scripted(dict(type=kind,message=message)),q,previous_goal=prior)
            self.assertEqual(r["goal"],prior)
            self.assertEqual(r["message"],message)
            self.assertEqual(r["logs"],[])

    def test_budget_units(self):
        self.assertTrue(budget_evidence(500000,"0.5백만원"))
        self.assertFalse(budget_evidence(300000,"-30만원"))

    def test_11_unknown_not_global_failure(self):
        r=self.run_goal(SCENARIOS["normal"])
        self.assertEqual(r["status"],"NEEDS_INFO")
        self.assertTrue(r["unknown"])
        self.assertTrue(r["complete"])
        self.assertTrue(r["rows"])
        for row in r["rows"]:
            self.assertEqual(set(row["checks"].values()),{"PASS"})

    def test_12_18_data_only(self):
        from rescue_context import compact_goal
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for folder in ("data","knowledge","docs"):
                shutil.copytree(ROOT/folder,root/folder)
            data=root/"data"
            example=deepcopy(self.market.games.games["pubg"])
            example.update(id="test_sample",name="Test Sample",ko="테스트상담",aliases=["테스트상댬"])
            for profile in example["profiles"]:
                profile["id"]="test_sample."+profile["level"]
            (data/"games"/"synthetic.json").write_text(json.dumps([example]),encoding="utf8")
            for filename,row in (
                ("coolers.csv","CLTEST,Test Cube 102,AM4,125,ASM_U9S"),
                ("listings.csv","L-TEST,cooler,CLTEST,15000,used,available,번개장터,ASM_SIM,테스트,"),
            ):
                path=data/"assembly"/filename
                with path.open("a",encoding="utf8") as f:
                    f.write("\n"+row+"\n")
            manifest=data/"manifest.json"
            index=json.loads(manifest.read_text(encoding="utf8"))
            for rel in index["sha256"]:
                if rel in ("data/assembly/coolers.csv","data/assembly/listings.csv"):
                    index["sha256"][rel]=hashlib.sha256((root/rel).read_bytes()).hexdigest()
            manifest.write_text(json.dumps(index),encoding="utf8")
            market=AssemblyMarket(root)
            self.assertEqual(market.games.mentions("테스트상댬 해볼래"),[{"test_sample"}])
            self.assertEqual(market.match_product("cooler","test-cube102"),"CLTEST")
            catalog={k:{pid:market.product_name(k,pid) for pid in market.products(k)} for k in SLOTS}
            for kind in ("gpu","cpu"):
                for pid in (next(iter(catalog[kind])),list(catalog[kind])[-1]):
                    question=catalog[kind][pid].replace("-"," ")+" 있어요"
                    self.assertIn(pid,compact_goal(dict(task="assembly",question=question,
                                                       part_catalog=catalog))["part_catalog"][kind])
            for name in ("테스트상담","테스트상댬"):
                q=f"{name} 본체 50만원 전부 구입"
                raw=decision(q,"none",game_id="test_sample",budget_krw=500000)
                r=run_agent(market,Scripted(raw),q,ask_about_inventory=True)
                self.assertTrue(r.get("complete"),r.get("message"))
                self.assertIn("L-TEST",market.options(r["goal"])["cooler"])
                self.assertTrue(r["requirement_evidence"])

    def test_17_retry_after_approved_change(self):
        a,ctx=self.session(SCENARIOS["low"])
        class Outage(Scripted):
            def __call__(self,*args):
                raise ProviderError("429")
        with ctx:
            a.run()
            a.chat_input[0].set_value(LOW).run()
            total=a.session_state.turns[0][1]["budget_comparison"]["total"]
            self.client.return_value.__enter__.return_value=Outage({})
            decide_conditions(a, 0)
            self.assertEqual(a.session_state.goal["budget_krw"],total)
            self.assertEqual(a.session_state.turns[-1][1]["status"],"ERROR")
            self.client.return_value.__enter__.return_value=Scripted({})
            a.button(key="retry_chat_1").click().run()
            self.assertEqual(self.verified(a)["total"],total)

    def test_17_search_outage(self):
        original=self.market.search
        attempts=[]
        def intermittent(*args):
            attempts.append(True)
            if len(attempts)==1:
                raise OSError("private-search-details")
            return original(*args)
        with patch.object(self.market,"search",intermittent):
            result=self.run_goal(SCENARIOS["normal"])
        self.assertTrue(result.get("rows"))
        self.assertNotIn("private-search-details",str(result))
        self.assertIn("TOOL_FAILED",[log["observation"] for log in result["logs"]])
        self.assertLessEqual(result["calls"],12)

    def test_08_09_decline_then_recompute(self):
        raw=SCENARIOS["low"]
        a,ctx=self.session(raw)
        with ctx:
            a.run()
            a.chat_input[0].set_value(LOW).run()
            calls = self.client.call_count
            a.radio(key="condition_decision_0_0").set_value(DECLINE).run()
            self.assertEqual(a.session_state.goal["budget_krw"],50000)
            self.assertEqual(self.client.call_count, calls)
            self.assertTrue(a.button(key="condition_apply_0").disabled)
            a.radio(key="condition_decision_0_1").set_value(APPROVE).run()
            self.assertEqual(self.client.call_count, calls)
            self.assertEqual(len(a.session_state.turns), 1)
            a.button(key="condition_apply_0").click().run()
            self.assertEqual(self.client.call_count, calls + 1)
            r=a.session_state.turns[-1][1]
            self.assertEqual(r["goal"]["budget_krw"],50000)
            self.assertEqual(r["goal"]["game_targets"][0]["profile_id"],"pubg.minimum")
            self.assertIn("optimize_upgrade",[x["tool"] for x in r["logs"]])
            self.assertFalse(r["rows"])
            self.assertFalse(recovery_options(r))
            self.assertGreater(r["budget_comparison"]["gap"],0)
            self.assertTrue(a.chat_input)

    def test_09_approved_profile_and_budget_apply_together(self):
        a,ctx=self.session(SCENARIOS["low"])
        with ctx:
            a.run()
            a.chat_input[0].set_value(LOW).run()
            original=a.session_state.turns[0][1]
            calls = self.client.call_count
            decide_conditions(a, 0, 1)
            revised=a.session_state.turns[-1][1]
            self.assertEqual(self.client.call_count, calls + 1)
            self.assertEqual(revised["goal"]["budget_krw"], original["budget_comparison"]["total"])
            self.assertEqual(revised["goal"]["game_targets"][0]["profile_id"], "pubg.minimum")
            self.assertLessEqual(self.verified(a)["total"], revised["goal"]["budget_krw"])

    def test_16_cancel_then_new_quote(self):
        a,ctx=self.session(SCENARIOS["normal"])
        with ctx:
            a.run()
            a.chat_input[0].set_value(NORMAL).run()
            old=self.verified(a)
            a.button(key="choose_0").click().run()
            a.button(key="cancel_quote_0").click().run()
            self.assertNotIn("quote",a.session_state)
            self.client.return_value.__enter__.return_value=Scripted(
                decision(SAVE,"none",game_id="valorant",budget_krw=500000,
                         game_targets=[{"game_id":"valorant","profile_id":"valorant.recommended"}]))
            a.chat_input[0].set_value(SAVE).run()
            new=self.verified(a)
            self.assertNotEqual(old["plan"],new["plan"])
            a.button(key="choose_3").click().run()
            self.assertNotIn("quote",a.session_state)
            a.button(key="approve_quote_3").click().run()
            self.assertEqual(a.session_state.quote,new)
            a.button(key="view_quote_5").click().run()
            self.assertFalse(a.exception)
            self.assertFalse(a.text_area)

    def test_06_multiple_constraints(self):
        q="배그랑 옵치 할 거야. 50만 원 이하로 CPU는 AMD, 그래픽카드는 NVIDIA, 파워는 새 제품으로 하고 당근 매물은 제외해."
        raw=decision(q,game_targets=[{"game_id":"pubg"},{"game_id":"overwatch_2"}],
                     purchase_conditions={"psu":["new"]},budget_krw=500000,
                     meta={"chip_brands":{"cpu":"AMD","gpu":"NVIDIA"},"platforms":{"당근마켓":"exclude"}})
        first=self.run_goal(raw)
        self.assertEqual(first.get("needs"),"inventory")
        r=self.run_goal(decision("가진 거 없어","none"),first["goal"])
        self.assertEqual(len(r["goal"]["game_targets"]),2)
        options=self.market.options(r["goal"])
        self.assertTrue(all(options.values()))
        for kind,group in options.items():
            for item in group.values():
                self.assertNotEqual(item["platform"],"당근마켓")
                prod=self.market.products(kind)[item["product"]]
                if kind=="cpu": self.assertTrue(prod["model"].startswith("AMD"))
                if kind=="gpu": self.assertTrue(prod["gpu_chip"].startswith(("GeForce","NVIDIA")))
                if kind=="psu": self.assertEqual(item["condition"],"new")
        self.assertTrue(r.get("complete"))
        self.assertTrue(r.get("rows") or recovery_options(r))

    def test_13_five_turns(self):
        first=self.run_goal(decision("배그 50만원",game_id="pubg",budget_krw=500000))
        second=self.run_goal(decision("40만원으로 변경",budget_krw=400000,change_quotes={"budget_krw":"40만원"}),first["goal"])
        q="그래픽카드 "+GPU+" 가지고 있어"
        third=self.run_goal(decision(q,owned_inventory={"gpu":GPU},ownership_quotes={"gpu":q},
                             meta={"facts":{"gpu":"owned"}}),second["goal"])
        fourth=self.run_goal(decision("발로란트로 바꿔",game_id="valorant",change_quotes={"game_id":"발로란트"}),third["goal"])
        final=self.run_goal(decision("그래픽카드 재사용 취소",meta={"reuse":{"gpu":"exclude"}}),fourth["goal"])
        for r in (second,third,fourth,final): self.assertEqual(r["goal"]["budget_krw"],400000)
        for r in (third,fourth,final): self.assertEqual(r["goal"]["owned_inventory"],{"gpu":"GPU02"})
        self.assertEqual(third["goal"]["game_id"],"pubg")
        self.assertEqual(fourth["goal"]["game_id"],"valorant")
        self.assertNotEqual(final["rows"][0]["plan"]["gpu"],"OWN-GPU")

    def test_17_failed_final(self):
        for error in (TimeoutError(),ProviderError("429"),None,{}):
            class Broken(Scripted):
                def __call__(self,prompt,state,timeout,phase):
                    if state.get("final_ready"):
                        if isinstance(error,Exception): raise error
                        return error
                    return super().__call__(prompt,state,timeout,phase)
            with self.subTest(error=type(error)):
                r=self.run_goal(SCENARIOS["normal"],model=Broken)
                self.assertEqual(r["rows"][0]["status"],"PASS")
                self.assertTrue(r["narration_unavailable"])


def run_live():
    # Observe the actual SDK without changing its responses, provider or quota.
    from rescue_gemini import Gemini
    original=Gemini.__call__
    codes=[]
    def observe(client,*args,**kwargs):
        try:
            return original(client,*args,**kwargs)
        except ProviderError as error:
            status=(client.metrics or [{}])[-1].get("http_status")
            codes.append((status,error.retryable))
            raise
    TestList.setUpClass()
    failures=0
    with patch.object(Gemini,"__call__",observe):
        for i in range(5):
            for name in SCENARIOS:
                start=time.monotonic()
                codes.clear()
                try:
                    calls=TestList().scenario(name,True)
                    print(i+1,name,"OK",calls,round(time.monotonic()-start,1),codes,flush=True)
                except Exception as exc:
                    failures+=1
                    print(i+1,name,"FAILED",type(exc).__name__,codes,flush=True)
                if any(not retryable and code in (401,403,404,429) for code,retryable in codes):
                    return 2
                if any(code==429 for code,_ in codes):
                    time.sleep(60)
    return int(bool(failures))


if __name__=="__main__":
    if "--live" in sys.argv:
        sys.exit(run_live())
    unittest.main()

