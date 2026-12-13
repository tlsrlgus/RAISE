"""Conversational Streamlit interface for the read-only PC RESCUE agent."""
import base64
import os
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from rescue_activity import Activity, timeline
from rescue_agent import Limits, ProviderError, run_agent, safe_text
from rescue_build import AssemblyMarket, SLOTS, SLOT_LABELS
from rescue_context import private_text, recent_history
from rescue_decisions import session_view, short_polarity
from rescue_dialogue import GENERAL_RESPONSES, checked_ui
from rescue_gemini import DEFAULT_MODEL, Gemini
from rescue_recovery import APPROVE, DECLINE, UNDECIDED, combine_proposals, proposal_key

ROOT = Path(__file__).resolve().parent
EXAMPLES = (
    ("처음부터 컴퓨터 맞추기", "가진 부품 없이 예산에 맞춰 컴퓨터를 맞추고 싶어요.", {"mode": "optimize"}),
    ("가진 부품으로 맞추기", "가진 부품을 쓰면서 예산에 맞춰 컴퓨터를 맞추고 싶어요.", {"mode": "optimize"}),
    ("부품이 서로 맞는지 확인", "두 부품을 함께 쓸 수 있는지 알고 싶어요.", {"mode": "compatibility"}),
)
GAME_NAMES = {"valorant": "발로란트", "fortnite": "포트나이트"}
LEVELS = {
    "minimum": "최소 사양",
    "recommended": "권장 사양",
    "high": "고사양 기준",
}
PART_NAMES = {
    "bundle": "기본 부품 묶음",
    "cpu": "CPU", "board": "메인보드", "cooler": "CPU 냉각 장치",
    "gpu": "그래픽카드",
    "ram": "메모리 (RAM)",
    "storage": "저장장치 (SSD)",
    "psu": "전원 장치",
    "case": "케이스 (본체 상자)",
}
PART_HELP = {
    "bundle": "CPU, 메인보드, 냉각 장치가 함께 들어 있어요.",
    "cpu": "프로그램과 게임의 명령을 처리해요.",
    "board": "CPU와 다른 부품을 연결하는 기판이에요.",
    "cooler": "CPU에서 생긴 열을 식혀요.",
    "gpu": "게임 화면을 그리는 부품이에요.",
    "ram": "게임을 켠 동안 필요한 데이터를 잠시 담아두는 곳이에요.",
    "storage": "게임과 파일을 설치하고 보관하는 곳이에요.",
    "psu": "컴퓨터 부품에 전기를 공급해요.",
    "case": "컴퓨터 부품을 담는 상자예요.",
}
DISPLAY_PART = {SLOT_LABELS[k]: label for k, label in PART_NAMES.items()}
CONDITION = {
    "new": "새 제품",
    "used": "중고",
    "owned": "보유 부품",
    "unknown": "판매 상태 확인 필요",
    "reference": "제품 정보",
}
STATUS = {
    "VERIFIED": "검증 완료",
    "INFEASIBLE": "조건 충족 구성 없음",
    "NEEDS_INFO": "조건 확인 필요",
    "UNSUPPORTED": "지원 범위 밖",
    "ERROR": "상담 처리 중단",
}
CHECK_TOPICS = {
    "게임 CPU 근거": "CPU가 게임 사양을 충족하는지",
    "게임 GPU 근거": "그래픽카드가 게임 사양을 충족하는지",
    "GPU 길이": "그래픽카드가 케이스 안에 들어가는지",
    "GPU 높이": "그래픽카드가 케이스 안에 들어가는지",
    "GPU 두께": "그래픽카드가 케이스 안에 들어가는지",
    "파워 정격 출력": "전원공급장치가 부품에 필요한 전력을 충분히 공급하는지",
    "GPU 전원 커넥터": "전원공급장치를 그래픽카드에 연결할 수 있는지",
    "묶음 BIOS": "메인보드에 CPU를 지원하는 소프트웨어가 설치됐는지",
    "BIOS 지원": "메인보드에 CPU를 지원하는 BIOS가 설치됐는지",
    "쿨러 냉각 적합성": "냉각 장치가 CPU의 열을 감당할 수 있는지",
    "쿨러 소켓": "냉각 장치를 CPU 위치에 장착할 수 있는지",
    "가격 확인": "빠진 부품 가격이 얼마인지",
    "TPM 활성화": "Windows에서 게임에 필요한 보안 기능이 켜져 있는지",
    "TPM 버전": "Windows가 게임에 필요한 보안 조건을 만족하는지",
    "보안 부팅": "Windows에서 게임에 필요한 보안 기능이 켜져 있는지",
    "운영체제": "사용할 Windows가 게임 사양을 충족하는지",
    "Windows 빌드": "사용할 Windows가 게임 사양을 충족하는지",
}
PART_COLORS = {
    "base": "#777d8c", "bundle": "#777d8c", "cpu": "#789bd0", "board": "#6ca89c", "cooler": "#a2afce", "gpu": "#9097ed", "ram": "#afa0c9",
    "storage": "#95b8c2", "psu": "#bba895", "case": "#799d8e",
}
CHAT_HINTS = {
    "game": "하고 싶은 게임의 이름을 적어 주세요",
    "budget": "예산을 적어 주세요. 예) 40만 원",
    "price_kind": "가격이 궁금한 부품을 적어 주세요",
    "pair": "함께 쓰고 싶은 두 부품의 이름을 적어 주세요",
    "inventory": "아는 부품 이름만 적어도 돼요",
    "part_model": "부품이나 상자에 적힌 이름 전체를 적어 주세요",
    "remaining_inventory": "추가로 알고 있는 부품 이름을 적어 주세요",
    "search": "예) 이 조건으로 매물을 찾아줘",
    "profile": "비교할 게임 설정을 알려주세요",
    "confirm_parts": "잘못된 부품이 있다면 알려주세요",
    "constraint": "확인하거나 바꿀 조건을 알려주세요",
    "general_diagnosis": "언제 어떻게 끊기는지 알려주세요",
    "general_purchase": "예산이나 구매 조건을 알려주세요",
}


@st.cache_resource(show_spinner=False)
def _load_market(fingerprint):
    # Warm the immutable dataset snapshot while the user reads the welcome page.
    executor = ThreadPoolExecutor(max_workers=1)
    task = executor.submit(AssemblyMarket)
    executor.shutdown(wait=False)
    return task


def market_task():
    data_paths = sorted(p for p in (ROOT / "data").rglob("*") if p.suffix in (".csv", ".json"))
    rules = sorted((ROOT / "knowledge").glob("*.json"))
    return _load_market(tuple((str(p), p.stat().st_mtime_ns) for p in (*data_paths, *rules)))


def load_market():
    try:
        return market_task().result()
    except Exception:
        _load_market.clear()
        raise


def goal_games(goal):
    targets = goal.get("game_targets")
    if targets:
        library = load_market().games
        return ", ".join(library.target_label(t) if t["profile_id"] in library.profiles else t["game_id"]
                         for t in targets)
    gid = goal.get("game_id")
    if gid:
        return GAME_NAMES.get(gid, gid) + " " + LEVELS.get(goal.get("target_level"), "")
    return ""


@st.cache_data(show_spinner=False)
def hero_art():
    hero_path = ROOT / "demo/gpu-hero.webp"
    if not hero_path.exists():
        return ""
    return base64.b64encode(hero_path.read_bytes()).decode("ascii")


def setting(name, default=""):
    if name in os.environ:
        return os.environ[name]
    try:
        return st.secrets.get(name, default)
    except (FileNotFoundError, KeyError):
        return default


def settings():
    # The application never selects a different provider or paid model automatically.
    key = str(setting("GEMINI_API_KEY")).strip()
    defaults = Limits(40, 85, 12, 10)
    limits = Limits(int(setting("LLM_TIMEOUT_SECONDS", defaults.call_seconds)),
                    int(setting("AGENT_TIMEOUT_SECONDS", defaults.total_seconds)),
                    int(setting("AGENT_MAX_LLM_CALLS", defaults.calls)),
                    int(setting("AGENT_MAX_TOOL_CALLS", defaults.tools)))
    options = dict(thinking_level=str(setting("GEMINI_THINKING_LEVEL", "minimal")).lower(),
                   max_tokens=int(setting("GEMINI_MAX_TOKENS", 2048)))
    return Gemini, key, DEFAULT_MODEL, options, limits


def chart(rows, budget, key):
    fig = go.Figure()
    is_build = "case" in rows[0]["costs"]
    pcs = [f"구성 {i}" if is_build else row["pc_id"] for i, row in enumerate(rows, 1)]
    for kind, color in PART_COLORS.items():
        values = [row["base"] if kind == "base" else row["costs"].get(kind, 0) for row in rows]
        if any(values):
            fig.add_bar(
                x=values, y=pcs, orientation="h", name=PART_NAMES.get(kind, "구매 가격"),
                marker_color=color, hovertemplate="%{y} · %{x:,}원",
            )
    if budget is not None:
        fig.add_vline(x=budget, line_dash="dash", line_color="#d0d6e0", annotation_text=f"예산 {budget:,}원")
    fig.update_layout(
        barmode="stack", height=max(245, 85 + 35 * len(rows)),
        margin=dict(l=0, r=15, t=12, b=8),
        xaxis=dict(tickformat=",.0f", ticksuffix="원",
                   range=[0, 1.12 * max(1, budget or 0, *(row["total"] for row in rows))]),
        yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=-0.2),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#c7cbd7", family="Inter, system-ui, Malgun Gothic, sans-serif"),
        hoverlabel=dict(bgcolor="#20232c", font_color="#f7f8f8"),
    )
    st.plotly_chart(fig, key=f"chart_{key}", config={"displayModeBar": False})


def part_list(row, *, show_price=True):
    items = []
    for part in row["parts"]:
        raw_part = part["part"]
        label = DISPLAY_PART.get(raw_part, raw_part)
        price_text = ""
        if show_price:
            price = f"{part['cost']:,}원" if part["cost"] is not None else "가격 확인 필요"
            condition = CONDITION.get(part.get("condition"), "구입")
            if part.get("platform"):
                condition = f"{part['platform']} · {condition}"
            if part.get("origin") == "보유":
                condition = "가진 부품 쓰기"
            price_text = f'<span class="part-price">{escape(condition)} · <strong>{price}</strong></span>'
        items.append(f'<li><div class="part-top"><strong>{escape(label)}</strong>{price_text}</div>'
                     f'<div class="part-model">{escape(part["after"])}</div></li>')
    st.html('<ul class="part-list">' + "".join(items) + "</ul>")


def check_topics(reasons):
    profile_topics = {
        "CPU": "CPU 성능", "GPU": "그래픽카드 성능", "RAM": "메모리 용량", "VRAM": "그래픽카드 메모리",
        "설치 여유 공간": "설치할 수 있는 빈 공간", "저장장치 용량": "저장장치 용량",
        "운영체제": "윈도우 버전", "DirectX": "그래픽 기능",
    }
    topics = []
    for reason in reasons:
        if reason in CHECK_TOPICS:
            topics.append(CHECK_TOPICS[reason])
        elif " · " in reason:
            title, _, check = reason.rpartition(" · ")
            topics.append(f"{title}의 {profile_topics.get(check, check)}")
    return ", ".join(list(dict.fromkeys(topics))[:2])


def display_details(result, row):
    with st.expander("검사 항목과 출처 보기"):
        goal = result["goal"] or {}
        if result.get("os_scenario"):
            st.caption(result["os_scenario"])
        if row:
            labels = {"PASS": "충족", "FAIL": "미충족", "UNKNOWN": "확인 필요"}
            refs = [{"부품": DISPLAY_PART.get(p["part"], p["part"]), "장터": p.get("platform"), "매물 번호": p["option"]}
                    for p in row["parts"] if "option" in p]
            if refs:
                st.dataframe(refs, hide_index=True)
            st.dataframe([{"검사 항목": k, "판정": labels[v]} for k, v in row["checks"].items()], hide_index=True)
            link = {"URL": st.column_config.LinkColumn("원문", validate=r"^https://")}
            for heading, data in (("판정에 쓴 규칙", row["evidence"]), ("제품과 매물의 출처", row["sources"])):
                if data:
                    st.caption(heading)
                    st.dataframe([{"규칙 ID": r.get("rule_id"), "자료": r["title"],
                                   "원문 위치": r["location"], "URL": r["url"]} for r in data],
                                 hide_index=True, column_config=link)
        if "evaluated" in result:
            st.caption(f"조합 {result['count']:,}개 · 직접 검사 {result['evaluated']:,}개 · 가격이나 호환 조건으로 미리 제외한 조합 {result['pruned']:,}개")
        details = dict(result.get("failure_counts", {}))
        if details:
            st.dataframe([{"맞지 않은 조건": k, "조합 수": v} for k, v in sorted(details.items(), key=lambda kv: -kv[1])],
                         hide_index=True)
        if result.get("unknown"):
            st.dataframe([{"확인할 사항": ", ".join(r["reasons"]), "비용 하한(원)": r["total"],
                           "매물 번호": r["pc_id"]} for r in result["unknown"]], hide_index=True)
        if goal.get("locked_options"):
            st.caption("직접 고른 매물 · " + ", ".join(goal["locked_options"].values()))
        if "model_seconds" in result:
            st.caption(f"모델 {result['model_seconds']:.1f}초 · 도구 {result['tool_seconds']:.2f}초 · API {result['calls']}회")
        if result["logs"] and not result.get("activity"):
            st.markdown("**작업 순서**")
            for step, log in enumerate(result["logs"], 1):
                st.text(f"{step}. {log['reason']}")
                st.text(f"{log['tool']} · {log['validation']}\n{log['observation']}")
                if "elapsed" in log:
                    st.caption(" · ".join([f"{k} = {v}" for k,v in log["scope"].items()] + [f"{log['elapsed']:.3f}초"]))


def show_no_build(result, budget):
    floor = result.get("reference_floor") if result.get("benchmark_details") else result.get("cost_lower_bound")
    if budget is not None:
        st.caption(f"예산 {budget:,}원")
    if comparison := result.get("budget_comparison"):
        st.markdown(f"**다른 조건을 통과한 구성 중 가장 저렴한 금액 {comparison['total']:,}원**")
        st.caption(f"현재 예산보다 {comparison['gap']:,}원 초과")
        return
    if floor is not None and budget is not None and floor > budget:
        st.caption(f"부품값 하한 {floor:,}원")
    if missing := result.get("missing_slots"):
        st.caption("조건에 맞는 매물 없음 · " + ", ".join(DISPLAY_PART.get(slot, slot) for slot in missing))
    elif blockers := result.get("blockers"):
        for item in blockers:
            topics = check_topics(item["checks"]) or ", ".join(item["checks"])
            label = "조건 불일치" if item["status"] == "FAIL" else "검증 자료 부족"
            st.caption(f"{label} · {topics}")
    elif result["status"] == "NEEDS_INFO":
        reasons = (result.get("unknown") or [{}])[0].get("reasons", [])
        st.caption("확인 필요한 항목 · " + (check_topics(reasons) or "사양 또는 매물 정보"))
    else:
        failures = result.get("failure_counts", {})
        if failures:
            st.caption("조합별 제외 사유 · " + " / ".join(sorted(failures, key=failures.get, reverse=True)[:2]))
        else:
            st.caption("조건을 통과한 구성 없음")


def follow_up(text, goal_change):
    st.session_state.pending = text
    st.session_state.goal_change = goal_change


def dialogue_need(reply):
    if not reply:
        return None
    if recovery_options(reply):
        return "recover_conditions"
    if reply.get("benchmark_details") and not reply.get("rows") and reply["status"] == "INFEASIBLE":
        budget = (reply.get("goal") or {}).get("budget_krw")
        floor = reply.get("reference_floor")
        if floor is not None and budget is not None and floor > budget:
            return "benchmark_budget"
        return "profile"
    if reply["status"] != "NEEDS_INFO":
        return None
    goal = reply["goal"] or {}
    if reply.get("needs"):
        return reply["needs"]
    if goal.get("awaiting_inventory"):
        return "inventory"
    if goal.get("awaiting_part_model"):
        return "part_model"
    return None


def profile_change(goal, choice):
    mode = (goal.get("pending_profile") or {}).get("target_mode", "add")
    return {"mode": "optimize", "game_targets": [choice["target"]], "game_target_mode": mode}


def recovery_options(reply):
    if reply.get("condition_options") is not None:
        return reply["condition_options"]
    goal = reply.get("goal") or {}
    if (goal.get("mode") != "optimize" or reply.get("rows") or not reply.get("complete")
            or reply.get("price_limit_checked") or reply.get("status") not in ("NEEDS_INFO", "INFEASIBLE")):
        return []
    options = []
    if comparison := reply.get("budget_comparison"):
        total = comparison["total"]
        options.append((f"예산을 {total:,}원으로 올려 다시 찾을까요?", {"budget_krw": total}))
    for slot in goal.get("locked_options", {}):
        options.append((f"{PART_NAMES[slot]} 고정을 풀고 다시 찾을까요?", {"locked_options": {slot: None}}))
    for slot, allowed in goal.get("purchase_conditions", {}).items():
        if set(allowed) == {"new", "used"}:
            continue
        options.append((f"{PART_NAMES[slot]} 구매 조건에 새 제품과 중고를 모두 포함할까요?",
                        {"purchase_conditions": {slot: None}}))
    brands = goal.get("chip_brands", {})
    for slot, brand in brands.items():
        others = {k:v for k,v in brands.items() if k != slot}
        options.append((f"{PART_NAMES[slot]}는 {brand} 이외의 제품도 포함할까요?",
                        {"_confirmed_ui":{"chip_brands":others}}))
    excluded = goal.get("excluded_platforms", [])
    for platform in excluded:
        others = [p for p in excluded if p != platform]
        options.append((f"{platform} 매물도 포함할까요?",
                        {"_confirmed_ui":{"excluded_platforms":others}}))
    for choice in reply.get("profile_choices", []):
        options.append((f"{choice['label']} 기준으로 다시 찾을까요?", profile_change(goal, choice)))
    return [(label, patch) for label, patch in options
            if proposal_key(patch, goal) not in reply.get("declined", ())]


def render_model_ui(ui, index):
    """Render only a validated presentation proposal, never model-supplied actions."""
    kind = ui["kind"]
    if kind == "choices":
        st.caption("빠른 답변 · 선택한 문구가 채팅으로 전송됩니다.")
        for position, option in enumerate(ui["choices"]):
            st.button(option, key=f"model_choice_{index}_{position}", width="stretch",
                      on_click=follow_up, args=(option, {"ui_event": "model_choice", "turn": index, "position": position}))
    elif kind == "budget":
        st.caption("예산 입력 · 금액은 직접 정할 수 있어요.")
        for position, amount in enumerate(ui["amounts"]):
            st.button(f"{amount:,}원", key=f"model_budget_{index}_{position}", width="stretch",
                      on_click=follow_up, args=(f"예산은 {amount:,}원이에요.", {"ui_event": "model_budget", "turn": index, "amount": amount}))
        with st.form(key=f"budget_input_{index}", clear_on_submit=True):
            amount = st.number_input("직접 입력 (원)", min_value=0, max_value=1_000_000_000,
                                     value=None, step=10000, placeholder="예산을 입력하세요")
            if st.form_submit_button("이 금액 적용", type="primary") and amount is not None:
                follow_up(f"예산은 {amount:,}원이에요.", {"ui_event": "model_budget", "turn": index, "amount": amount})
                st.rerun()
        if ui["allow_unlimited"]:
            st.button("예산 상한 없이 최저가 확인", key=f"unlimited_model_{index}", on_click=follow_up,
                      args=("예산 상한 없이 최저가부터 찾아줘", {"ui_event": "model_budget", "turn": index, "unlimited": True}))
    elif kind == "game_catalog":
        library = load_market().games
        choice = st.selectbox("등록된 게임 검색", sorted(library.games, key=library.name),
                              format_func=library.name, index=None, key=f"model_game_{index}",
                              placeholder="게임 이름을 검색하세요")
        if choice:
            st.button("이 게임 선택", key=f"model_game_submit_{index}", on_click=follow_up,
                      args=(f"{library.name(choice)}를 하고 싶어요.", {"ui_event":"model_game", "turn":index, "game_id":choice}))


def model_ui_selection(event, turns, current_goal, games=None):
    """Revalidate the latest reply before converting an explicit UI selection."""
    if not turns or type(event.get("turn")) is not int or event["turn"] != len(turns) - 1:
        return None
    latest = turns[-1][1]
    if latest.get("goal") != current_goal or latest.get("status") != "NEEDS_INFO":
        return None
    need = dialogue_need(latest)
    ui = checked_ui(latest.get("ui"), need, current_goal)
    if not ui and need == "game":
        ui = checked_ui({"kind":"game_catalog", "need":"game"}, need, current_goal)
    if not ui and need == "budget":
        ui = checked_ui({"kind":"budget", "need":"budget"}, need, current_goal)
    if not ui:
        return None
    action = event.get("ui_event")
    if action == "model_choice" and ui["kind"] == "choices":
        position = event.get("position")
        if set(event) == {"ui_event", "turn", "position"} and type(position) is int and 0 <= position < len(ui["choices"]):
            return ui["choices"][position], None
    if action == "model_budget" and ui["kind"] == "budget":
        direct = bool(current_goal and current_goal.get("mode") == "optimize")
        if set(event) == {"ui_event", "turn", "unlimited"} and event["unlimited"] is True and ui["allow_unlimited"]:
            return "예산 상한 없이 최저가부터 찾아줘", ({"budget_krw": None, "unlimited_budget": True} if direct else None)
        amount = event.get("amount")
        if set(event) == {"ui_event", "turn", "amount"} and type(amount) is int and 0 <= amount <= 1_000_000_000:
            return f"예산은 {amount:,}원이에요.", ({"budget_krw": amount, "unlimited_budget": False} if direct else None)
    if action == "model_game" and ui["kind"] == "game_catalog" and games is not None:
        game = event.get("game_id")
        if set(event) == {"ui_event", "turn", "game_id"} and isinstance(game, str) and game in games.games:
            direct = current_goal and current_goal.get("mode") == "optimize" and not current_goal.get("game_targets")
            return f"{games.name(game)}를 하고 싶어요.", ({"game_id":game} if direct else None)
    return None


def render_choices(need, goal, index, reply=None):
    # Explicit consent and verified result selections remain server-owned.
    if need == "inventory" and not goal.get("owned_inventory") and not goal.get("inventory_confirmed"):
        st.button("가진 부품 없이 찾아보기", key=f"all_new_{index}", on_click=follow_up,
                  args=("가진 부품 없이 찾아보기", {"ui_event":"inventory", "turn":index}))
    if need == "price_kind":
        for kind in SLOTS:
            st.button(PART_NAMES[kind], key=f"price_{index}_{kind}", on_click=follow_up,
                      args=(PART_NAMES[kind] + " 가격 비교", {"mode":"price_compare", "price_kind":kind}))
        return
    ui = checked_ui((reply or {}).get("ui"), need, goal)
    if need == "game" and not ui:
        ui = {"kind":"game_catalog", "need":"game"}
    if ui and need != "recover_conditions":
        render_model_ui(ui, index)
        return
    # Optional model UI may be absent. Only provide a neutral input control,
    # never fixed example amounts or a new consultation sequence.
    if need == "budget" and goal.get("budget_krw") is None and not goal.get("unlimited_budget"):
        render_model_ui({"kind": "budget", "need": "budget", "amounts": [], "allow_unlimited": False}, index)
        return
    if need == "confirm_parts":
        st.caption("보유 부품 확인 · 확인된 부품만 구매비에서 제외합니다.")
        st.button("표시된 부품을 실제 보유품으로 확인", key=f"confirm_parts_{index}", on_click=follow_up,
                  args=("표시된 부품을 실제 보유품으로 확인", {"ui_event":"confirm_parts", "turn":index}))
        st.button("확인하지 않은 부품은 빼기",key=f"exclude_parts_{index}",on_click=follow_up,
                  args=("미확인 부품 제외",{"owned_inventory":{k:None for k,v in goal["owned_inventory"].items()
                        if goal.get("confirmed_parts",{}).get(k)!=v}}))
    elif need == "profile":
        if (reply or {}).get("profile_evidence"):
            st.caption("기준을 고르면 예산과 보유 부품을 유지해서 다시 확인해요.")
        for i, choice in enumerate((reply or {}).get("profile_choices", ())):
            first = i == 0 and (reply or {}).get("profile_evidence")
            st.button(f"{choice['label']}로 비교", key=f"profile_{index}_{i}", on_click=follow_up,
                      type="primary" if first else "secondary", width="stretch",
                      args=(f"{choice['label']}로 비교해줘", profile_change(goal, choice)))
    elif need == "recover_conditions":
        proposals = recovery_options(reply)
        if len(proposals) == 1 and not reply.get("condition_decisions"):
            question, _ = proposals[0]
            st.write(question)
            buttons = st.container(horizontal=True)
            buttons.button("이 조건으로 다시 계산", key=f"condition_yes_{index}_0", on_click=follow_up,
                           args=("조건 변경 적용", {"ui_event": "accept_conditions", "turn": index, "position": 0}))
            buttons.button("현재 조건 유지", key=f"condition_no_{index}_0", on_click=follow_up,
                           args=("조건 변경하지 않기", {"ui_event": "decline_conditions", "turn": index, "position": 0}))
            return
        st.caption("각 조건을 승인하거나 유지한 뒤 한 번에 확정하세요. 선택 중에는 계산하지 않습니다.")
        decisions = []
        defaults = reply.get("condition_decisions", [UNDECIDED] * len(proposals))
        for position, (question, _) in enumerate(proposals):
            decisions.append(st.radio(f"{position + 1}. {question}", (UNDECIDED, APPROVE, DECLINE),
                                      index=(UNDECIDED, APPROVE, DECLINE).index(defaults[position]),
                                      key=f"condition_decision_{index}_{position}", horizontal=True))
        error = None
        try:
            combine_proposals(goal, proposals, decisions, reply.get("declined", ()))
        except ValueError as exc:
            error = str(exc)
        decided = sum(value != UNDECIDED for value in decisions)
        st.html(f'<div class="decision-summary"><span>결정 완료</span><strong>{decided} / {len(proposals)}</strong></div>')
        if error:
            st.caption(error)
        st.button("선택 확정 및 재계산", key=f"condition_apply_{index}", type="primary",
                  disabled=error is not None, on_click=follow_up,
                  args=("조건 변경 결정 확정", {"ui_event": "apply_conditions", "turn": index, "decisions": decisions}))
    elif need == "benchmark_budget":
        st.button("같은 설정으로 필요한 예산 보기", key=f"benchmark_budget_{index}", on_click=follow_up,
                  args=("같은 설정으로 예산 상한 없이 필요한 비용을 확인해줘",
                        {"budget_krw": None, "unlimited_budget": True}))
        st.caption("예산을 유지하려면 다른 비교 기준을 고를 수 있어요.")
        render_choices("profile", goal, index, reply)
    elif need == "remaining_inventory":
        st.button("나머지 부품은 구매 견적에 넣기", key=f"buy_missing_{index}", on_click=follow_up,
                  args=("말하지 않은 부품은 구매 견적에 포함해줘", {"ui_event":"remaining_inventory", "turn":index}))
    elif need == "search":
        st.button("매물 찾아줘", key=f"search_{index}", type="primary", on_click=follow_up,
                  args=("매물 찾아줘", {"ui_event":"search", "turn":index}))


def pin_option(kind, ref, name, index):
    label = PART_NAMES[kind]
    follow_up(f"{label}는 {name}으로 써줘" if ref else f"{label}는 다시 골라줘",
              {"ui_event":"pin_option", "turn":index, "slot":kind, "ref":ref})


def edit_build(goal, best, index):
    with st.expander("부품 직접 바꾸기"):
        market = load_market()
        kind = st.selectbox("어떤 부품을 바꿀까요?", tuple(best["plan"]),
                            format_func=PART_NAMES.get, key=f"kind_{index}")
        st.caption(PART_HELP[kind])
        options = market.options({**goal, "locked_options": {}})[kind]
        if not options:
            st.caption("현재 구매 조건에 맞는 선택지가 없습니다.")
            return
        names, labels = {}, {}
        for ref, row in options.items():
            label = market.product_name(kind, row["product"])
            price = "보유 · 0원" if row["owned"] else "가격 미확인" if row["price"] is None else f"{row['price']:,}원"
            names[ref] = label
            market_label = f" · {row['platform']}" if row.get("platform") else ""
            labels[ref] = f"{label}{market_label} · {CONDITION.get(row['condition'], '')} · {price}"
        refs = list(options)
        current = best["plan"].get(kind)
        pick = st.selectbox("사용할 제품", refs, index=refs.index(current) if current in refs else 0,
                            format_func=labels.get, key=f"option_{index}_{kind}")
        left, right = st.columns(2)
        left.button("이 부품으로 다시 찾아보기", on_click=pin_option, args=(kind, pick, names[pick], index), key=f"pin_{index}")
        right.button("이 부품 선택 풀기", on_click=pin_option, args=(kind, None, "", index), key=f"unpin_{index}",
                     disabled=kind not in goal["locked_options"])


def show_benchmark_details(details):
    for item in details:
        st.write(f"**{item['label']}**")
        if item["assumed_resolution"]:
            st.caption("해상도는 우선 FHD(1920×1080)로 잡았어요. QHD나 4K 모니터라면 채팅에 알려주세요.")
        if sample := item.get("sample"):
            st.write(f"테스트에서 {sample['gpu']}는 평균 **{sample['average']:g}FPS**, "
                     f"느린 장면을 보는 1% 기준 **{sample['percentile_1']:g}FPS**였어요.")
        with st.expander("실측 조건과 출처"):
            ref = item["evidence"]
            st.write(item["environment"])
            st.write(item["limitations"])
            st.markdown(f"[{ref['title']}]({ref['url']}) · {ref['location']}")


def render_work_history(result):
    status = result["status"]
    if steps := result.get("activity"):
        completed = sum(bool(item["tool"]) and item["state"] == "done" for item in steps)
        blocked = sum(item["state"] == "blocked" and not item.get("terminal") for item in steps)
        failed = sum(item["state"] == "failed" and not item.get("terminal") for item in steps)
        label = f"하네스 실행 기록 · 도구 완료 {completed}회"
        if blocked or failed:
            label += f" · 차단 {blocked} / 실패 {failed}"
        if "model_seconds" in result:
            seconds = result["model_seconds"] + result.get("tool_seconds", 0)
            label += f" · {seconds:.1f}초"
        with st.expander(label, expanded=bool(blocked or failed or status == "ERROR")):
            st.caption("Python의 실제 실행 및 검증 기록입니다. 사용자 선택이나 AI의 비공개 추론이 아닙니다.")
            st.html(timeline(steps))
            if "model_seconds" in result:
                st.caption(f"AI 응답 {result['model_seconds']:.1f}초 · 도구 실행 {result.get('tool_seconds', 0):.2f}초")
            for step, log in enumerate(result.get("logs", []), 1):
                reason = log.get("reason")
                if reason and not private_text(reason) and log.get("validation") != "차단":
                    st.text(f"{step}. {reason}")
                if log["validation"] == "차단":
                    st.text(f"차단 기록 · {log['observation']}")


def render_reply(result, index, latest, enabled):
    status = result["status"]
    goal = result["goal"] or {}
    rows = result.get("rows", [])
    mode = goal.get("mode")
    budget = goal.get("budget_krw")
    message = result.get("message")
    best = rows[0] if rows else None

    # Generated text is presentation only; always render verified facts below.
    if result.get("needs") in GENERAL_RESPONSES:
        label = "일반 구매 상담" if result["needs"] == "general_purchase" else "일반 진단"
        st.caption(f"{label} · 이 게임의 PC 사양은 확인하지 못했어요.")
    if result.get("verified_note"):
        with st.expander("확인된 비교 자료"):
            st.text(result["verified_note"])
    if result.get("benchmark_details"):
        show_benchmark_details(result["benchmark_details"])

    if result.get("quote_saved"):
        st.success("견적서 저장 완료")
        if latest and enabled and st.button("내 PC 견적서 열기", key=f"view_quote_{index}"):
            st.session_state.show_quote = True
            st.rerun()
    elif result.get("quote_pending"):
        st.caption(result.get("notice") or "견적서 저장 확인 대기 · 아래 전용 버튼에서 저장할 수 있어요.")
    elif result.get("quote_cancelled"):
        st.caption("견적서 저장 취소")
    elif result.get("notice"):
        st.caption(result["notice"])
    elif preview := result.get("quote_preview"):
        st.caption(f"추가 구입비 {preview['total']:,}원")
        part_list(preview)
    elif status == "ERROR":
        st.error(message or STATUS[status])
    elif message:
        st.write(message)
    elif mode == "optimize" and best:
        st.markdown(f"**추가 구입비 {best['total']:,}원**")
        if status == "NEEDS_INFO":
            st.caption("호환 확인 · 전체 최저가 미확정")
        if result.get("changes"):
            names = ", ".join(DISPLAY_PART.get(k, k) for k in result["changes"]["parts"])
            st.caption(f"변경된 부품 {names} · 총액 변동 {result['changes']['delta']:+,}원")

    elif mode == "optimize" and status in ("NEEDS_INFO", "INFEASIBLE"):
        show_no_build(result, budget)
        for requirement in result.get("game_requirements", []):
            st.markdown(f"**{requirement['label']} · 매물에서 대조할 사양**")
            st.text("CPU  " + " / ".join(requirement["cpu"]))
            st.text("그래픽카드  " + " / ".join(requirement["gpu"]))
            st.text(f"메모리  {requirement['ram_gb']:g}GB")
            if requirement["os_names"]:
                st.text("운영체제  " + " / ".join(requirement["os_names"]))
        if result.get("requirement_evidence"):
            with st.expander("검사에 사용한 게임 사양"):
                for ref in result["requirement_evidence"]:
                    st.markdown(f"[{ref['title']}]({ref['url']}) · {ref['location']}")
                    st.text(ref["value"])
                    st.caption(ref["rule_id"])
    elif mode == "compatibility" and best:
        labels = {"VERIFIED": "장착 검사 통과", "INFEASIBLE": "장착 조건 불충족", "NEEDS_INFO": "장착 조건 확인 필요"}
        renderer = {"VERIFIED": st.success, "INFEASIBLE": st.error, "NEEDS_INFO": st.warning}[status]
        renderer(labels[status])
        if status != "VERIFIED":
            checks = best["checks"]
            blocked = "FAIL" if status == "INFEASIBLE" else "UNKNOWN"
            if topics := check_topics(k for k, value in checks.items() if value == blocked):
                st.caption(topics)
        if bios := best.get("bios_reference"):
            st.caption(f"이 조합에서 지원이 확인된 BIOS 버전 · {bios['version']}")
            st.markdown(f"[{bios['source']['title']}]({bios['source']['url']}) · {bios['source']['location']}")
        part_list(best, show_price=False)
        if "replacement_candidates" in best:
            st.caption("단품 장착 검사 · 표시된 부품 간 호환 범위만 확인하며 성능 향상은 미확인")
            for candidate in best["replacement_candidates"]:
                part = candidate["part"]
                st.text(f"{part['after']} · {part['cost']:,}원 · {part['platform']} · {part['seller']}")
                if bios := candidate["bios_reference"]:
                    st.caption(f"설치 버전 확인 필요 · 지원 BIOS {bios['version']}")
                    st.markdown(f"[{bios['source']['title']}]({bios['source']['url']}) · {bios['source']['location']}")
    elif mode == "price_compare":
        if rows:
            st.caption("시연 매물 가격")
            for row in rows[:len(result["chart"])]:
                platform = f" · {row['platform']}" if row.get("platform") else ""
                st.markdown(f"**{row['total']:,}원**{platform} · {CONDITION.get(row['condition'], '')}  \n{row['name']}")
            if status == "NEEDS_INFO":
                st.caption("가격이나 판매 상태를 확인할 수 없는 매물이 있어요.")
            with st.expander("가격을 그래프로 보기"):
                chart(result["chart"], budget, index)
        else:
            st.caption("가격 확인 매물 없음")
    else:
        st.caption(STATUS[status])

    if result.get("profile_evidence"):
        with st.expander("비교에 쓴 자료와 시험 조건"):
            for ref in result["profile_evidence"]:
                st.markdown(f"[{ref['title']}]({ref['url']}) · {ref['location']}")
                st.text(ref["value"])
                st.caption(ref["rule_id"])
    if result.get("diagnosis_evidence"):
        with st.expander("게임 회사가 안내한 사양 보기"):
            for ref in result["diagnosis_evidence"]:
                st.markdown(f"[{ref['title']}]({ref['url']}) · {ref['location']} · {ref['rule_id']}")
    if result.get("narration") and status != "ERROR":
        st.write(result["narration"])
    if result.get("next_question"):
        st.write(result["next_question"])
    render_work_history(result)
    if (result["logs"] and not (mode == "optimize" and best)) or status == "ERROR":
        display_details(result, best if mode in ("optimize", "compatibility") else None)


def offer_card(part):
    platform = part["platform"]
    label = DISPLAY_PART.get(part["part"], part["part"])
    name = part["after"]
    example = name.startswith("가상 ")
    shown_name = name.removeprefix("가상 ")
    condition = CONDITION.get(part.get("condition"), "상태 미확인")
    seller = part.get("seller") or "판매자 미확인"
    example_label = '<span class="offer-example">사양 예시</span>' if example else ''
    st.html(f'<article class="offer-card"><div class="offer-top"><span class="offer-label">{escape(label)}</span>'
            f'<span class="offer-condition">{escape(condition)}</span></div>'
            f'<div class="offer-model">{escape(shown_name)} {example_label}</div>'
            f'<strong class="offer-price">{part["cost"]:,}<span>원</span></strong>'
            f'<div class="offer-source"><span class="platform">{escape(platform)}</span>'
            f'<span class="offer-seller">{escape(seller)}</span></div></article>')


def can_save_quote(result, row):
    return (result["status"] in ("VERIFIED", "NEEDS_INFO")
            and row.get("status") == "PASS" and bool(row.get("build_id"))
            and type(row.get("total")) is int)


def market_panel(result, index, enabled):
    best = result["rows"][0]
    goal = result["goal"]
    st.html('<div class="section-kicker">BUILD OVERVIEW</div>')
    st.subheader("추천 매물")
    st.caption("시연용 데이터 · 실제 등록 매물과 실시간 가격이 아닙니다.")
    with st.container(key="market_total"):
        st.metric("추가로 드는 부품값", f"{best['total']:,}원")
        remaining = goal.get("budget_krw")
        if remaining is not None:
            balance = remaining - best["total"]
            balance_label = "남는 금액" if balance >= 0 else "초과 금액"
            st.html(f'<div class="budget-summary"><div><span>예산</span><strong>{remaining:,}원</strong></div>'
                    f'<div><span>{balance_label}</span><strong class="{"budget-over" if balance < 0 else "budget-left"}">'
                    f'{abs(balance):,}원</strong></div></div>')
        if "owned_inventory" in goal:
            badge = "호환 확인" if result["status"] == "VERIFIED" else "호환 확인 · 전체 최저가 미확정"
            badge_class = "verified" if result["status"] == "VERIFIED" else "pending-price"
            st.html(f'<span class="{badge_class}">{badge}</span>')
            if remaining and 0 <= best["total"] <= remaining:
                st.progress(best["total"] / remaining)
        if result.get("benchmark_details"):
            st.caption("공개 실측과 비교한 견적이에요. 실제 FPS는 플레이 환경에 따라 달라질 수 있어요.")
    if "owned_inventory" not in goal:
        part_list(best)
        chart(result["chart"], goal.get("budget_krw"), index)
        return
    purchases = [part for part in best["parts"] if part["origin"] != "보유"]
    reused = [part for part in best["parts"] if part["origin"] == "보유"]
    actions = st.container(key="market_actions", horizontal=True)
    if can_save_quote(result, best):
        actions.button("이 구성으로 견적서 만들기", key=f"choose_{index}", type="primary", on_click=follow_up,
                       args=("이 구성으로 견적서 저장 요청", {"ui_event":"choose", "turn":index}), disabled=not enabled)
    actions.button("더 싸게 찾기", key=f"cheaper_{index}", on_click=follow_up,
                   args=("같은 조건으로 더 저렴한 구성도 찾아주세요.", {"ui_event":"cheaper", "turn":index}), disabled=not enabled or not best["total"])
    with st.container(key="market_list", height=360, border=False, autoscroll=False):
        st.html(f'<div class="parts-heading"><strong>구입할 매물</strong><span>{len(purchases)}개</span></div>')
        with st.container(key=f"offer_grid_{index}"):
            for part in purchases:
                offer_card(part)
        if reused:
            with st.expander(f"그대로 쓸 부품 {len(reused)}개 · 0원"):
                for part in reused:
                    st.write(part["after"])
        if st.session_state.turns[-1][1].get("price_limit_checked") and goal["locked_options"]:
            st.button("내가 고른 부품도 바꿔서 더 싸게 찾기", on_click=follow_up,
                      args=("고정한 부품을 풀고 더 싼 구성으로 찾아줘", {"locked_options":dict.fromkeys(goal["locked_options"]),
                            "budget_krw":max(0, best["total"] - 1)}))
        alternatives = {}
        for row in result["rows"][1:]:
            for kind, ref in row["plan"].items():
                if best["plan"][kind] != ref and ref not in alternatives and not ref.startswith("OWN-"):
                    part = next(p for p in row["parts"] if p["option"] == ref)
                    alternatives[ref] = kind, part
        if alternatives:
            with st.expander("함께 쓸 수 있는 다른 매물"):
                for ref, (kind, part) in alternatives.items():
                    st.write(f"**{part['after']}** · {part['cost']:,}원")
                    st.caption(f"{part['platform']} · {CONDITION.get(part.get('condition'), '상태 미확인')} · {part['seller']}")
                    st.button("이 매물로 다시 계산", key=f"alt_{index}_{ref}", on_click=pin_option,
                              args=(kind, ref, part["after"], index))
        edit_build(goal, best, index)
        budget = goal.get("budget_krw")
        rows = result["rows"]
        if result.get("chart"):
            with st.expander("PC 구성별 비용 비교"):
                chart(result["chart"], budget, index)
                if min(len(rows), goal["top_n"]) > 1:
                    other = st.selectbox("비교할 구성", range(1, min(len(rows), goal["top_n"])),
                                         format_func=lambda i: f"구성 {i+1} · {rows[i]['total']:,}원",
                                         key=f"compare_{index}")
                    if other is not None:
                        part_list(rows[other])
        display_details(result, best)


MARKETPLACE_URLS = {
    "당근마켓": "https://www.daangn.com/fleamarket/",
    "번개장터": "https://m.bunjang.co.kr/",
    "중고나라": "https://web.joongna.com/",
}


def quote_page():
    quote = st.session_state.quote
    if st.button("상담으로 돌아가기"):
        st.session_state.show_quote = False
        st.rerun()
    st.html('<div class="section-kicker">MY BUILD</div>')
    st.title("내 PC 견적서")
    with st.container(key="quote_total"):
        st.metric("추가 구입비", f"{quote['total']:,}원")
    st.caption("시연용 견적 · 매물과 판매자, 가격은 예시입니다.")
    bought = [part for part in quote["parts"] if part["origin"] == "구매"]
    with st.container(key="quote_grid"):
        for part in bought:
            with st.container(border=True):
                offer_card(part)
                st.caption(f"시연 매물 번호 {part['option']}")
                if url := MARKETPLACE_URLS.get(part["platform"]):
                    st.link_button(f"{part['platform']}에서 직접 찾기", url)
    for part in quote["parts"]:
        if part["origin"] == "보유":
            st.write(f"그대로 사용 · {part['after']} · 0원")



def local_reply(notice=None, **fields):
    return {**dict(status="NEEDS_INFO", goal=None, logs=[], notice=notice), **fields}


def active_approval(turns, state):
    """A pending approval belongs to one current, validated quote."""
    pending = state.get("approval_index")
    index = state.get("panel_index")
    if pending is None or index is None or not 0 <= index < len(turns):
        return None
    reply = turns[index][1]
    rows = reply.get("rows") or []
    if not rows or reply.get("goal") != state.get("goal") or not can_save_quote(reply, rows[0]):
        return None
    row = rows[0]
    return pending if pending == (index, row["build_id"], row["total"]) else None


def shopping_action(event, turns, choice=1, *, source_turn=None, approval_token=None):
    """Only explicit button approval may save a quote."""
    state = st.session_state
    index = state.get("panel_index")
    pending = active_approval(turns, state)
    if event == "cancel":
        if pending is None or (approval_token is not None and approval_token != pending):
            return local_reply("현재 취소할 견적서 저장 요청이 없어요."), None
        state.pop("approval_index", None)
        return {**local_reply(None), "quote_cancelled": True}, None
    if event in ("remaining_inventory","search","inventory","confirm_parts"):
        if (not turns or not state.get("goal") or dialogue_need(turns[-1][1]) != event
                or (source_turn is not None and source_turn != len(turns) - 1)
                or turns[-1][1].get("goal") != state.goal):
            return local_reply("상담 조건 변경 · 현재 선택지 확인"), None
        flags = {"confirm_parts":dict(confirmed_parts=dict(state.goal["owned_inventory"])),
                 "remaining_inventory":dict(allow_missing_purchases=True, awaiting_inventory=False),
                 "search":dict(search_accepted=True, awaiting_search=False),
                 "inventory":dict(owned_inventory={},reported_inventory={},inventory_confirmed=True,
                                  awaiting_inventory=False,owned_bios=None,runtime_profile=None)}
        # Stage an explicit user decision; the agent validates the resulting goal.
        # Do not mutate session state before execution has returned.
        return None, {"_confirmed_ui": flags[event]}
    if index is None or not 0 <= index < len(turns):
        return local_reply("선택 가능한 견적 없음"), None
    if source_turn is not None and source_turn != index:
        return local_reply("이전 견적의 선택입니다. 현재 견적에서 다시 선택해 주세요."), None
    reply = turns[index][1]
    rows = reply.get("rows", [])
    if not 1 <= choice <= len(rows) or reply["goal"] != state.goal:
        return local_reply("상담 조건 변경 · 견적 다시 계산 필요"), None
    row = rows[choice-1]
    if not can_save_quote(reply, row):
        return local_reply("구성의 호환성 검증 필요"), None
    total = row["total"]
    token = (index, row["build_id"], total)
    if event == "cheaper" and total:
        cap = state.goal.get("budget_krw")
        return None, {"mode":"optimize", "budget_krw":min(total-1, cap) if cap is not None else total-1}
    if event == "explain":
        return local_reply(quote_preview=row), None
    if event == "choose" and choice == 1:
        state.approval_index = token
        return {**local_reply(None), "quote_pending": True}, None
    if event == "approve" and pending == token and choice == 1 and (approval_token is None or approval_token == token):
        state.pop("approval_index", None)
        state.quote = row
        return {**local_reply(None), "quote_saved": True}, None
    return local_reply("현재 견적과 승인 요청 확인 필요"), None


def resolve_short_chat(question, turns, state):
    """Resolve short replies only against the current explicit decision."""
    answer = short_polarity(question)
    if not answer or not turns:
        return None, None
    latest = turns[-1][1]
    need = dialogue_need(latest)
    index = len(turns) - 1
    pending = active_approval(turns, state)
    if pending and not need and latest.get("quote_pending"):
        if answer == "no":
            return {"ui_event": "cancel", "approval_token": pending}, None
        return None, dict(local_reply("견적서 저장은 아래의 ‘견적서 저장’ 버튼으로 확정해 주세요."), quote_pending=True)
    if need == "recover_conditions":
        if latest.get("goal") != state.get("goal"):
            return None, local_reply("이전 조건 변경 제안은 더 이상 유효하지 않아요. 현재 조건으로 다시 요청해 주세요.")
        options = recovery_options(latest)
        if answer == "no":
            return None, local_reply("제안한 조건 변경은 적용하지 않았어요.", goal=latest.get("goal"),
                                     declined=combine_proposals(latest["goal"], options, [DECLINE] * len(options),
                                                                latest.get("declined", ()))[2])
        if len(options) == 1:
            return {"ui_event": "accept_conditions",
                    "turn": index, "position": 0}, None
        return None, dict(local_reply("어떤 조건을 바꿀지 아래에서 선택해 주세요. 아직 조건은 변경하지 않았어요."),
                          goal=latest.get("goal"), condition_options=options, declined=latest.get("declined", []))
    if need == "confirm_parts" and latest.get("goal") == state.get("goal"):
        return None, dict(local_reply("실제 보유품 확인은 아래 버튼으로 진행하거나, 잘못된 부품 이름을 채팅으로 알려주세요."),
                          goal=latest.get("goal"), needs=need)
    if need in ("search", "remaining_inventory") and latest.get("goal") == state.get("goal"):
        if answer == "yes":
            return {"ui_event": need, "turn": index}, None
        message = ("지금은 매물을 찾지 않을게요. 다른 궁금한 점을 알려주세요." if need == "search"
                   else "나머지 부품을 구매에 포함하지 않을게요. 추가로 보유한 부품 이름을 알려주세요.")
        return None, dict(local_reply(message), goal=latest.get("goal"))
    return None, None


def assistant_label():
    st.html('<div class="chat-speaker"><span class="helper-icon" aria-hidden="true">'
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
            'stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="5" width="14" height="14" rx="3"/>'
            '<path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>'
            '<path d="m9 12 2 2 4-4"/></svg></span>PC 도우미</div>')


def user_message(question):
    with st.chat_message("user"):
        st.html(f'<p class="chat-utterance" dir="auto">{escape(question)}</p>')


def chat_header():
    with st.container(key="chat_header", horizontal=True, vertical_alignment="center"):
        st.html('<div class="section-heading"><span class="section-kicker">WORKSPACE</span>'
                '<h2 class="chat-title">PC 상담</h2></div>')
        if st.toggle("큰 글씨", key="large_text"):
            st.html("<style>.st-key-chat_column,.st-key-intake_guide {--chat-size:20px;--chat-small:17px}</style>")


def composer_hint():
    st.html('<div class="compose-hint"><span>이름이나 연락처는 적지 마세요.</span>'
            '<span class="keyboard-help"><kbd>Enter</kbd> 전송 <kbd>Shift + Enter</kbd> 줄바꿈</span></div>')


def render_welcome(enabled):
    intro, entry = st.columns([1.1, 1], gap="large", vertical_alignment="center")
    intro.html('<section class="rescue-hero"><div class="hero-eyebrow"><span></span> AI PC BUILD ASSISTANT</div>'
               '<h1>내 예산에 맞는 PC,<br><span>부품부터 제대로.</span></h1>'
               '<p>하고 싶은 게임과 예산을 알려주세요. 가진 부품은 살리고, 필요한 부품은 호환되는 매물로 찾아드려요.</p>'
               f'<div class="hero-image"><img src="data:image/webp;base64,{hero_art()}" alt="" width="640" height="240"></div>'
               '<div class="hero-features"><span><i>01</i> 게임 사양 비교</span>'
               '<span><i>02</i> 부품 호환성 검사</span><span><i>03</i> 구매 비용 계산</span></div></section>')
    with entry.container(key="welcome_entry"):
        assistant_label()
        st.subheader("어떤 PC를 원하세요?")
        st.write("게임 이름이나 지금 겪는 문제를 자유롭게 알려주세요.")
        prompt = st.chat_input("예시) 배그가 자꾸 끊겨요. 뭘 바꾸면 될까요?", key="chat_message",
                               max_chars=1000, disabled=not enabled)
        composer_hint()
        with st.container(key="welcome_examples"):
            st.html('<div class="example-divider">추천 시작 질문</div>')
            for label, message, target in EXAMPLES:
                st.button(label, width="stretch", disabled=not enabled, on_click=follow_up, args=(message, target))
    return prompt


def main():
    st.set_page_config(page_title="PC RESCUE · 컴퓨터 부품 도우미", page_icon="🖥️", layout="wide")
    st.html(ROOT / "app.css")
    try:
        adapter, api_key, model_name, options, limits = settings()
    except (ValueError, TypeError):
        st.error("Gemini 실행 설정과 한도를 확인해 주세요.")
        return
    if st.session_state.get("active_model", model_name) != model_name:
        st.info(f"모델이 {model_name}으로 변경됐어요. 앞서 알려주신 조건으로 계속할게요.")
    st.session_state.active_model = model_name
    enabled = bool(api_key)
    if "turns" not in st.session_state:
        st.session_state.turns = []
        st.session_state.goal = None
    turns = st.session_state.turns

    with st.container(key="shell_header", horizontal=True, vertical_alignment="center"):
        st.html('<div class="rescue-brand"><span class="brand-mark" aria-hidden="true">'
                '<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2" '
                'stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="5" width="18" height="22" rx="4"/>'
                '<path d="M11 10h10M11 14h10M11 19h4"/><circle cx="20" cy="21" r="2"/></svg></span>'
                '<span class="brand-copy"><strong>PC<span> RESCUE</span></strong><small>게임 맞춤 PC 견적 도우미</small></span></div>')
        if enabled:
            st.html('<span class="header-tag"><span></span> AI 상담</span>')
        if st.session_state.get("quote") and st.button("내 PC 견적서"):
            st.session_state.show_quote = True
            st.rerun()
        if turns and not st.session_state.get("show_quote") and st.button("새 대화"):
            for key in ("panel_index", "approval_index"):
                st.session_state.pop(key, None)
            st.session_state.turns = []
            st.session_state.goal = None
            st.rerun()
    if st.session_state.get("show_quote") and st.session_state.get("quote"):
        with st.container(key="quote_page"):
            quote_page()
        return
    if not enabled:
        st.warning("지금은 채팅에 연결할 수 없어요. 시연 담당자에게 연결 상태를 확인해 달라고 해주세요.")

    panel = st.session_state.get("panel_index")
    intake_status = None
    waiting = bool(st.session_state.get("pending"))
    if not turns and not waiting:
        if enabled:
            market_task()
        with st.container(key="welcome"):
            prompt = render_welcome(enabled)
        if prompt:
            st.session_state.pending = prompt
            st.rerun()
        conversation = st.container()
    else:
        with st.container(key="workspace"):
            chat, sidebar = st.columns([1.25, 1], gap="medium")
        if panel is not None:
            with sidebar.container(key="market_offers"):
                old = turns[panel][1]
                if old.get("goal") == st.session_state.goal:
                    market_panel(old, panel, enabled and not waiting)
                else:
                    st.subheader("이전 견적 · 참고용")
                    st.caption("현재 상담 조건과 달라 수정하거나 저장할 수 없어요.")
                    st.metric("이전 추가 구매 비용", f"{old['rows'][0]['total']:,}원")
                    part_list(old["rows"][0])
        else:
            with sidebar.container(key="intake_guide"):
                reply = turns[-1][1] if turns else {}
                goal = st.session_state.goal or {}
                st.html('<div class="section-kicker">YOUR REQUIREMENTS</div>')
                st.subheader("내 상담 조건")
                intake_status = st.empty()
                facts = []
                general = goal.get("general_diagnosis") or goal.get("general_purchase")
                if general:
                    facts.append(("게임", general["game"]))
                elif reply.get("requested_profile"):
                    facts.append(("원하는 설정", reply["requested_profile"]))
                elif game := goal_games(goal):
                    facts.append(("게임", game))
                if goal.get("budget_krw") is not None:
                    facts.append(("예산", f"{goal['budget_krw']:,}원"))
                for slot, brand in goal.get("chip_brands", {}).items():
                    facts.append((PART_NAMES[slot] + " 제조사", brand))
                if goal.get("excluded_platforms"):
                    facts.append(("제외 장터", ", ".join(goal["excluded_platforms"])))
                for slot, allowed in goal.get("purchase_conditions", {}).items():
                    facts.append((PART_NAMES[slot] + " 구매 조건", " / ".join(CONDITION[v] for v in allowed)))
                if names := goal.get("reported_inventory"):
                    for slot, name in names.items():
                        facts.append((PART_NAMES.get(slot, "가진 부품"), name))
                elif goal.get("inventory_confirmed"):
                    facts.append(("가진 부품", "재사용할 부품 없음"))
                if facts:
                    items = "".join(f'<div class="goal-fact"><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>'
                                    for label, value in facts)
                    st.html(f'<dl class="goal-list">{items}</dl>')
                elif not waiting:
                    st.html('<div class="empty-requirements"><strong>아직 확인된 조건이 없어요.</strong>'
                            '<p>상담 중 확인한 게임, 예산, 보유 부품이 여기에 정리됩니다.</p></div>')
                if waiting:
                    intake_status.caption("알려주신 내용을 확인하고 있어요.")
        with chat.container(key="chat_column"):
            chat_header()
            conversation = st.container(key="conversation", height=490, border=False, autoscroll=True)
            with conversation:
                for index, (question, reply) in enumerate(turns):
                    with st.container(key=f"chat_turn_{index}"):
                        user_message(question)
                        with st.chat_message("assistant"):
                            assistant_label()
                            latest = index == len(turns) - 1
                            render_reply(reply, index, latest and not waiting, enabled)
                            if latest and enabled and not waiting:
                                need = dialogue_need(reply)
                                if (need or reply.get("ui")) and reply.get("goal") == st.session_state.goal:
                                    with st.container(key="chat_choices"):
                                        render_choices(need, st.session_state.goal or {}, index, reply)
                                if reply.get("retry_chat"):
                                    st.button("같은 질문 다시 보내기", key=f"retry_chat_{index}",
                                              on_click=follow_up, args=(question, {} if reply.get("retain_goal") else None))
            need = dialogue_need(turns[-1][1]) if turns else None
            with st.container(key="composer"):
                if (approval := active_approval(turns, st.session_state)) is not None and not waiting and not need:
                    with st.container(key="quote_approval", border=True):
                        st.markdown("**견적서 저장 확인**")
                        st.caption(f"추가 구입비 {approval[2]:,}원 · 이 세션에 견적서만 저장하며 실제 구매는 하지 않습니다.")
                        controls = st.container(horizontal=True)
                        controls.button("예, 견적서 확정", key=f"approve_quote_{approval[0]}", type="primary", on_click=follow_up,
                                        args=("현재 견적서 저장", {"ui_event":"approve", "approval_token":approval}))
                        controls.button("아니요", key=f"cancel_quote_{approval[0]}", on_click=follow_up,
                                        args=("견적서 저장 취소", {"ui_event":"cancel", "approval_token":approval}))
                hint = "예) 더 싸게 찾아줘" if panel is not None else "PC 도우미에게 물어보세요"
                prompt = st.chat_input(CHAT_HINTS.get(need, hint), key="chat_message",
                                       max_chars=1000, disabled=not enabled)
                composer_hint()
    st.html('<p class="app-footnote">AI 답변은 틀릴 수 있어요. 매물·판매자·가격 및 일부 사양은 시연용 예시입니다. '
            '실제 사양과 장착 여부를 확인해 주세요. 배송비·조립비·Windows 비용은 별도입니다.</p>')
    message = st.session_state.pop("pending", "") or prompt
    goal_change = st.session_state.pop("goal_change", None)
    if not message or not message.strip() or not enabled:
        return

    question = safe_text(message.strip(), 1000, api_key)
    if private_text(question):
        st.warning("개인정보나 비공개 내용을 빼고 부품과 게임 조건만 입력해 주세요.")
        return
    if goal_change is None:
        goal_change, short_reply = resolve_short_chat(question, turns, st.session_state)
        if short_reply is not None:
            turns.append((question, short_reply))
            st.rerun()
    event = (goal_change or {}).get("ui_event")
    if event in ("model_choice", "model_budget", "model_game"):
        selection = model_ui_selection(goal_change, turns, st.session_state.goal,
                                       load_market().games if event == "model_game" else None)
        if selection is None:
            turns.append((question, local_reply("이전 선택지는 더 이상 유효하지 않아요. 채팅으로 알려주세요.")))
            st.rerun()
        question, goal_change = selection
        event = None
    if event == "pin_option":
        index = goal_change.get("turn")
        slot, ref = goal_change.get("slot"), goal_change.get("ref")
        goal = st.session_state.goal
        valid = (type(index) is int and index == panel and 0 <= index < len(turns)
                 and turns[index][1].get("goal") == goal and goal and goal.get("mode") == "optimize"
                 and slot in load_market().slots)
        if valid:
            valid = (ref is None and slot in goal.get("locked_options", {})) or (isinstance(ref, str) and ref in load_market().options({**goal, "locked_options": {}})[slot])
        if not valid:
            turns.append((question, local_reply("이전 견적의 부품 변경은 적용하지 않았어요.")))
            st.rerun()
        goal_change = {"locked_options": {slot: ref}}
        event = None
    declined = turns[-1][1].get("declined", []) if turns and goal_change == {} else []
    recovery_retry = None
    if event in ("accept_conditions", "decline_conditions", "apply_conditions"):
        latest = turns[-1][1] if turns else {}
        proposals = recovery_options(latest)
        if (goal_change.get("turn") != len(turns) - 1 or latest.get("goal") != st.session_state.goal
                or not proposals):
            turns.append((question, local_reply("이전 조건 변경 제안 · 적용되지 않음")))
            st.rerun()
        if event == "apply_conditions":
            decisions = goal_change.get("decisions", [])
        elif len(proposals) == 1 and goal_change.get("position") == 0:
            decisions = [APPROVE if event == "accept_conditions" else DECLINE]
        else:
            decisions = []
        try:
            goal_change, labels, declined = combine_proposals(latest["goal"], proposals, decisions,
                                                               latest.get("declined", ()))
        except ValueError as exc:
            turns.append((question, local_reply(str(exc), goal=latest["goal"],
                          condition_options=proposals, declined=latest.get("declined", []))))
            st.rerun()
        if not labels:
            turns.append(("조건 변경하지 않기", local_reply("현재 상담 조건을 유지했어요.",
                          goal=latest["goal"], declined=declined, condition_options=[])))
            st.rerun()
        recovery_retry = {"condition_options": proposals, "condition_decisions": decisions,
                          "declined": latest.get("declined", [])}
        question = "조건 변경 적용 · " + " / ".join(labels)
        event = None
    local, change = (shopping_action(event, turns, source_turn=goal_change.get("turn"),
                                     approval_token=goal_change.get("approval_token")) if event else (None, None))
    current_panel = panel if panel is not None and turns[panel][1].get("goal") == st.session_state.goal else None
    session = session_view(turns, current_panel, active_approval(turns, st.session_state)) if not event else {}
    if declined:
        session["declined"] = declined
    if local:
        turns.append((question, local))
        st.rerun()
    if change is not None:
        goal_change = change
    execution_goal = st.session_state.goal
    if goal_change is not None and "_confirmed_ui" in goal_change:
        execution_goal = {**(execution_goal or {}), **goal_change["_confirmed_ui"]}
        goal_change = {k: v for k, v in goal_change.items() if k != "_confirmed_ui"}
    history = recent_history(turns, STATUS, safe_text, api_key)
    with conversation.container(key=f"chat_turn_{len(turns)}"):
        user_message(question)
        with st.chat_message("assistant"):
            assistant_label()
            stage = st.empty()
            activity = Activity(stage.html)

            def update_activity(event, **fields):
                activity(event, **fields)
                if event == "goal" and panel is None and intake_status is not None:
                    intake_status.html(f'<div class="goal-summary">{escape(activity.steps[-1]["detail"])}</div>')
            try:
                market = load_market()
                with adapter(api_key, model_name, **options) as client:
                    if hasattr(client, "progress"):
                        client.progress = activity.transport
                    result = run_agent(
                        market, client, question, history, execution_goal, limits=limits,
                        secret=api_key, goal_change=goal_change, ask_about_inventory=True, session=session, on_activity=update_activity,
                    )
                    if result.get("event") in ("choose","explain","cancel"):
                        reply, _ = shopping_action(result["event"], turns, result.get("choice",1),
                                                   source_turn=result.get("turn"))
                        activity.finish(result["status"])
                        result["activity"] = activity.steps
                        turns.append((question, {**result, **{k:v for k,v in reply.items() if k not in ("goal", "logs")}}))
                        st.rerun()
            except ProviderError as exc:
                result = dict(status="ERROR", message=str(exc), goal=None, logs=[])
            except (ValueError, KeyError, OSError):
                result = dict(status="ERROR", message="데이터셋 또는 모델 설정을 확인해 주세요.",
                              goal=None, logs=[])

    activity.finish(result["status"])
    result["activity"] = activity.steps
    if declined:
        result["declined"] = declined
    if result.get("read_only") and turns:
        # Preserve an unanswered protected profile question only for the same goal.
        prior = turns[-1][1]
        if prior.get("goal") == st.session_state.goal and dialogue_need(prior) == "profile" and result.get("needs") == "profile":
            for key in ("profile_choices", "requested_profile"):
                if key in prior:
                    result[key] = prior[key]
    if result["status"] == "ERROR":
        if result.get("retain_goal"):
            if result["goal"] != st.session_state.goal:
                st.session_state.pop("approval_index", None)
            st.session_state.goal = result["goal"]
        if recovery_retry and not result.get("retain_goal"):
            result.update(recovery_retry, goal=st.session_state.goal)
        result["retry_chat"] = goal_change is None or bool(result.get("retain_goal"))
        turns.append((question, result))
        st.rerun()
    if result.get("read_only"):
        turns.append((question, result))
        st.rerun()
    if result["goal"]:
        if result["goal"] != st.session_state.goal:
            st.session_state.pop("approval_index", None)
        st.session_state.goal = result["goal"]
    if result.get("rows") and (result["goal"] or {}).get("mode") == "optimize":
        st.session_state.pop("approval_index", None)
        st.session_state.panel_index = len(turns)
        latest = result["rows"][0]
        previous = next(
            (reply["rows"][0] for _, reply in reversed(turns)
             if reply.get("rows") and (reply["goal"] or {}).get("mode") == "optimize"),
            None,
        )
        if previous and latest["plan"].keys() == previous["plan"].keys():
            changed = [SLOT_LABELS[k] for k in latest["plan"] if latest["plan"][k] != previous["plan"][k]]
            if changed:
                result["changes"] = dict(parts=changed, delta=latest["total"] - previous["total"])
    else:
        previous_panel = st.session_state.pop("panel_index", None)
        if (event=="cheaper" or (result.get("goal") or {}).get("price_limit_checked")) and previous_panel is not None:
            old = turns[previous_panel][1]["rows"][0]
            if result["status"] in ("INFEASIBLE", "NEEDS_INFO"):
                st.session_state.panel_index = previous_panel
                st.session_state.goal = turns[previous_panel][1]["goal"]
                result["notice"] = f"{old['total']:,}원 미만의 호환 확인 구성 없음 · 이전 견적 표시"
                result["price_limit_checked"] = True
    turns.append((question, result))
    st.rerun()


if __name__ == "__main__":
    main()
