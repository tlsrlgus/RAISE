"""Interactive Streamlit chat using the read-only PC RESCUE agent."""
import base64
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from rescue_agent import run_agent, safe_text
from rescue_build import AssemblyMarket, SLOTS, SLOT_LABELS
from rescue_gemini import DEFAULT_MODEL, Gemini

ROOT = Path(__file__).resolve().parent
EXAMPLES = (
    ("발로란트 · 30만원", "30만원으로 발로란트 PC 맞춰줘",
     {"mode":"optimize", "game_id":"valorant", "target_level":"recommended", "budget_krw":300000}),
    ("포트나이트 · 55만원", "55만원으로 포트나이트 PC 맞춰줘",
     {"mode":"optimize", "game_id":"fortnite", "target_level":"recommended", "budget_krw":550000}),
    ("그래픽카드가 들어갈까?", "MATREXX 30 케이스에 GTX 960이 들어가?",
     {"mode":"compatibility", "compatibility_plan":{"gpu":"GPU11", "case":"AC01"}}),
)
GAME_NAMES = {"valorant": "발로란트", "fortnite": "포트나이트"}
LEVELS = {"minimum": "최소", "recommended": "권장", "high": "고사양"}
PART_NAMES = {"bundle": "CPU·메인보드·쿨러", "gpu": "그래픽카드", "ram": "메모리",
              "storage": "저장장치", "psu": "전원공급장치 (파워)", "case": "케이스"}
DISPLAY_PART = {SLOT_LABELS[k]: label for k, label in PART_NAMES.items()}
CONDITION = {"new": "새 제품", "used": "중고", "owned": "보유", "unknown": "판매 상태 확인 필요",
             "reference": "제품 정보"}
STATUS = {
    "VERIFIED": "확인했어요.",
    "INFEASIBLE": "조건에 맞는 구성을 찾지 못했어요.",
    "NEEDS_INFO": "추천하려면 확인할 정보가 더 있어요.",
    "UNSUPPORTED": "발로란트와 포트나이트에 맞는 PC를 찾아드려요. 부품 가격이나 서로 맞는지도 물어볼 수 있어요.",
    "ERROR": "지금은 답을 끝내지 못했어요. 같은 질문으로 다시 시도해 주세요.",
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
    "가격 확인": "빠진 부품 가격이 얼마인지",
    "TPM 활성화": "Windows에서 게임에 필요한 보안 기능이 켜져 있는지",
    "TPM 버전": "Windows가 게임에 필요한 보안 조건을 만족하는지",
    "보안 부팅": "Windows에서 게임에 필요한 보안 기능이 켜져 있는지",
    "운영체제": "사용할 Windows가 게임 사양을 충족하는지",
    "Windows 빌드": "사용할 Windows가 게임 사양을 충족하는지",
}
PART_COLORS = {"base": "#777d8c", "bundle": "#777d8c", "gpu": "#9097ed", "ram": "#afa0c9",
               "storage": "#95b8c2", "psu": "#bba895", "case": "#799d8e"}


@st.cache_resource
def load_market():
    return AssemblyMarket()


@st.cache_data
def hero_art():
    return base64.b64encode((ROOT / "demo/gpu-hero.webp").read_bytes()).decode("ascii")


def settings():
    try:
        key = st.secrets["GEMINI_API_KEY"]
        model = st.secrets.get("GEMINI_MODEL", DEFAULT_MODEL)
    except (FileNotFoundError, KeyError):
        return "", DEFAULT_MODEL
    return key.strip() if isinstance(key, str) else "", str(model).strip() or DEFAULT_MODEL


def chart(rows, budget, key):
    fig = go.Figure()
    is_build = "bundle" in rows[0]["costs"]
    pcs = [f"구성 {i}" if is_build else row["pc_id"] for i,row in enumerate(rows, 1)]
    for kind, color in PART_COLORS.items():
        values = [row["base"] if kind == "base" else row["costs"].get(kind, 0) for row in rows]
        if any(values):
            fig.add_bar(x=values, y=pcs, orientation="h", name=SLOT_LABELS.get(kind, "구매 가격"),
                        marker_color=color, hovertemplate="%{y} · %{x:,}원")
    if budget is not None:
        fig.add_vline(x=budget, line_dash="dash", line_color="#ddd", annotation_text=f"예산 {budget:,}원")
    fig.update_layout(barmode="stack", height=max(245, 85 + 35 * len(rows)),
                      margin=dict(l=0, r=15, t=12, b=8), xaxis=dict(tickformat=",.0f", ticksuffix="원",
                      range=[0, 1.12 * max(1, budget or 0, *(row["total"] for row in rows))]),
                      yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=-0.2),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, key=f"chart_{key}", config={"displayModeBar": False})


def part_list(row, show_price=True):
    for part in row["parts"]:
        label = DISPLAY_PART.get(part["part"], part["part"])
        price = f"{part['cost']:,}원" if part["cost"] is not None else "가격 확인 필요"
        condition = CONDITION.get(part.get("condition"), "구매")
        if part.get("origin") == "보유":
            condition = "가지고 있는 부품 사용"
        suffix = f" · {condition} · {price}" if show_price else ""
        st.markdown(f"**{label}**{suffix}  \n{part['after']}")


def check_topics(reasons):
    topics = [CHECK_TOPICS[reason] for reason in reasons if reason in CHECK_TOPICS]
    return ", ".join(list(dict.fromkeys(topics))[:2])


def display_details(result, row):
    with st.expander("검사 근거와 실행 기록"):
        goal = result["goal"] or {}
        if result.get("os_scenario"):
            st.caption(result["os_scenario"])
        if row:
            labels = {"PASS": "충족", "FAIL": "미충족", "UNKNOWN": "확인 필요"}
            refs = [{"부품": DISPLAY_PART.get(p["part"], p["part"]), "매물 번호": p["option"]}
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
            st.caption(f"조합 {result['count']:,}개 · 직접 검사 {result['evaluated']:,}개 · 비용 하한 초과 {result['pruned']:,}개")
        details = dict(result.get("failure_counts", {}))
        if details:
            st.dataframe([{"맞지 않은 조건": k, "조합 수": v} for k, v in sorted(details.items(), key=lambda kv: -kv[1])],
                         hide_index=True)
        if result.get("unknown"):
            st.dataframe([{"확인할 사항": ", ".join(r["reasons"]), "비용 하한(원)": r["total"],
                           "매물 번호": r["pc_id"]} for r in result["unknown"]], hide_index=True)
        if goal.get("locked_options"):
            st.caption("직접 고른 매물 · " + ", ".join(goal["locked_options"].values()))
        if result["status"] == "ERROR" and result.get("message"):
            st.text(result["message"])
        for step, log in enumerate(result["logs"], 1):
            st.text(f"{step}. {log['tool']} · {log['validation']}\n{log['reason']}\n{log['observation']}")


def show_no_build(result, budget):
    missing = result.get("missing_slots", [])
    if missing:
        names = ", ".join(DISPLAY_PART.get(slot, slot) for slot in missing)
        st.write(f"지금 조건에 맞는 **{names}** 매물이 없어요. 꼭 써야 할 부품이나 새 제품 조건을 바꿀 수 있는지 알려주세요.")
    elif result["status"] == "NEEDS_INFO":
        reasons = (result.get("unknown") or [{}])[0].get("reasons", [])
        topics = check_topics(reasons)
        st.write(f"추천하려면 {topics} 더 확인해야 해요." if topics else STATUS["NEEDS_INFO"])
        if result["goal"].get("owned_inventory"):
            st.write("가지고 있는 부품을 계속 쓰고 싶다면 부품에 적힌 전체 모델명을 알려주세요.")
    elif budget is not None and result.get("pruned") and not result.get("evaluated"):
        st.write(f"가상 매물에서 가장 싼 부품을 하나씩 골라도 **{budget:,}원**을 넘어요.")
    else:
        amount = f"**{budget:,}원** 안에서 " if budget is not None else "지금 조건에 "
        st.write(f"{amount}서로 맞는 부품을 모두 찾지 못했어요.")
        counts = result.get("failure_counts", {})
        topics = check_topics(sorted(counts, key=counts.get, reverse=True))
        if topics:
            st.write(f"검사에서는 {topics}도 살펴봤어요. 이 조건을 충족하지 못한 조합이 있었어요.")
    if result["status"] == "INFEASIBLE" and not missing and budget is not None:
        st.write("예산을 늘릴 수 있다면 얼마까지 가능한지 알려주세요.")


def follow_up(text, goal_change):
    st.session_state.pending = text
    st.session_state.goal_change = goal_change


def pin_option(kind, ref, name):
    label = PART_NAMES[kind]
    st.session_state.pending = (f"{label}은 {name}으로 써줘" if ref else f"{label}은 다시 골라줘")
    st.session_state.goal_change = {"mode": "optimize", "locked_options": {kind: ref}}


def edit_build(goal, best, index):
    with st.expander("부품 직접 바꾸기"):
        kind = st.selectbox("어떤 부품을 바꿀까요?", SLOTS, format_func=PART_NAMES.get, key=f"kind_{index}")
        market = load_market()
        options = market.options({**goal, "locked_options": {}})[kind]
        if not options:
            st.caption("현재 구매 조건에 맞는 선택지가 없습니다.")
            return
        names, labels = {}, {}
        for ref, row in options.items():
            label = market.product_name(kind, row["product"])
            price = "보유 · 0원" if row["owned"] else "가격 미확인" if row["price"] is None else f"{row['price']:,}원"
            names[ref] = label
            labels[ref] = f"{label} · {CONDITION.get(row['condition'], '')} · {price}"
        refs = list(options)
        current = best["plan"].get(kind)
        pick = st.selectbox("사용할 제품", refs, index=refs.index(current) if current in refs else 0,
                            format_func=labels.get, key=f"option_{index}_{kind}")
        left, right = st.columns(2)
        left.button("이 부품으로 다시 찾아보기", on_click=pin_option, args=(kind, pick, names[pick]), key=f"pin_{index}")
        right.button("이 부품 선택 풀기", on_click=pin_option, args=(kind, None, ""), key=f"unpin_{index}",
                     disabled=kind not in goal["locked_options"])


def render_reply(result, index, latest, enabled):
    status = result["status"]
    goal = result["goal"] or {}
    rows = result.get("rows", [])
    mode = goal.get("mode")
    budget = goal.get("budget_krw")
    message = result.get("message")
    best = rows[0] if rows else None

    if status == "ERROR":
        st.write(STATUS[status])
    elif message:
        st.write(message)
        if goal.get("awaiting_inventory") and latest and enabled:
            st.button("전부 새로 맞추기", key=f"all_new_{index}", on_click=follow_up,
                      args=("가진 부품 없이 전부 새로 맞춰줘", {}))
        if goal.get("awaiting_part_model") and latest and enabled:
            kind = goal["awaiting_part_model"]
            st.button("이 부품 빼고 찾아보기", key=f"skip_part_{index}", on_click=follow_up,
                      args=(f"{PART_NAMES[kind]}은 빼고 찾아줘", {"owned_inventory": {kind: None}}))
        return
    elif mode == "optimize" and best:
        game = GAME_NAMES[goal["game_id"]]
        level = LEVELS[goal["target_level"]]
        st.write(f"**{game} {level} 사양**에 맞고, 서로 함께 쓸 수 있는 부품을 찾았어요.")
        with st.container(border=True):
            st.metric("부품 구입비", f"{best['total']:,}원")
            if budget is not None:
                st.caption(f"예산 {budget:,}원 중 {budget - best['total']:,}원이 남아요.")
            if not goal.get("owned_inventory"):
                st.caption("필요한 부품을 전부 구입하는 구성")
            part_list(best)
        if status == "NEEDS_INFO":
            reasons = (result.get("unknown") or [{}])[0].get("reasons", [])
            topics = check_topics(reasons)
            if topics:
                st.write(f"이보다 덜 들 수도 있는 조합은 {topics} 확인할 자료가 부족해요. "
                         "위 금액은 확인이 끝난 구성 중 가장 낮아요.")
            else:
                st.write("비용을 더 낮출 가능성이 있지만 자료가 부족해 확인할 수 없었어요. "
                         "위 금액은 확인이 끝난 구성 중 가장 낮아요.")
        else:
            st.caption("비교한 가상 매물에서 조건에 맞는 가장 저렴한 구성이에요.")
        if result.get("changes"):
            delta = result["changes"]
            names = ", ".join(DISPLAY_PART.get(k, k) for k in delta["parts"])
            amount = abs(delta["delta"])
            cost_change = f"{amount:,}원 {'늘었어요' if delta['delta'] > 0 else '줄었어요'}" if amount else "같아요"
            st.write(f"이번에 바뀐 부품은 **{names}**이에요. 구입비는 앞의 구성보다 {cost_change}.")
            if "파워 정격 출력" in result.get("change_reasons", []):
                st.caption("고른 그래픽카드에 필요한 전력을 공급할 수 있도록 전원공급장치도 바꿨어요.")
        if latest and enabled:
            st.caption("이미 가진 부품이 있거나 바꾸고 싶은 부품이 있으면 채팅에 알려주세요.")
            edit_build(goal, best, index)
        if result.get("chart"):
            with st.expander("다른 구성과 가격 비교"):
                chart(result["chart"], budget, index)
            if len(rows) > 1 and goal["top_n"] > 1:
                    other = st.selectbox("부품 목록을 볼 구성", range(1, min(len(rows), goal["top_n"])),
                                         format_func=lambda i: f"구성 {i+1} · {rows[i]['total']:,}원",
                                         key=f"pick_{index}")
                    if other is not None:
                        part_list(rows[other])
    elif mode == "optimize" and status in ("NEEDS_INFO", "INFEASIBLE"):
        show_no_build(result, budget)
    elif mode == "compatibility" and best:
        if status == "VERIFIED":
            st.write("말씀하신 부품은 확인한 범위에서 함께 쓸 수 있어요.")
        elif status == "INFEASIBLE":
            failed = [k for k, value in best["checks"].items() if value == "FAIL"]
            if "GPU 길이" in failed:
                st.write("이 그래픽카드는 말씀하신 케이스에 들어가기엔 너무 길어요.")
            else:
                topics = check_topics(failed)
                st.write(f"이 부품들을 함께 쓰기는 어려워요. {topics} 확인했는데 맞지 않았어요."
                         if topics else "말씀하신 부품은 일부 장착 조건이 맞지 않아요.")
        else:
            topics = check_topics(k for k, value in best["checks"].items() if value == "UNKNOWN")
            st.write(f"장착할 수 있는지 알려면 {topics} 더 확인해야 해요." if topics else STATUS[status])
        part_list(best, show_price=False)
    elif mode == "price_compare":
        if rows:
            st.write("가상 매물에서 확인한 가격이에요.")
            for row in rows[:len(result["chart"])]:
                st.markdown(f"**{row['total']:,}원** · {CONDITION.get(row['condition'], '')}  \n{row['name']}")
            if status == "NEEDS_INFO":
                st.caption("가격이나 판매 상태를 확인할 수 없는 매물도 있어요.")
            with st.expander("가격을 그래프로 보기"):
                chart(result["chart"], budget, index)
        else:
            st.write("가격을 확인할 수 있는 매물이 없어요. 다른 부품을 물어보세요.")
    else:
        st.write(STATUS[status])

    if result["logs"] or status == "ERROR":
        display_details(result, best if mode in ("optimize", "compatibility") else None)




def main():
    st.set_page_config(page_title="PC RESCUE · 내 예산에 맞는 PC", page_icon="▰", layout="centered")
    st.html("""
    <style>
    [data-testid="stMainBlockContainer"] {max-width:800px;padding-top:2.8rem}
    .rescue-brand {font-size:19px;font-weight:750;letter-spacing:-.4px}
    .rescue-hero {min-height:240px;display:flex;justify-content:center;flex-direction:column;
        background:linear-gradient(90deg,#08090a 0%,#08090a 36%,transparent 82%),url('ARTWORK') right center/62% auto no-repeat;
        border-bottom:1px solid #26272a;margin:0 0 .6rem}
    .rescue-hero h1 {font-size:clamp(33px,5vw,48px);line-height:1.13;letter-spacing:-.06em;margin:0}
    .rescue-hero p {color:#c2c3cb;max-width:61%;font-size:16px;margin:14px 0 0}
    [data-testid="stChatMessage"] {gap:.7rem}
    [data-testid="stChatMessageContent"] {min-width:0;overflow-wrap:anywhere}
    @media (max-width:520px) {
        [data-testid="stMainBlockContainer"] {padding-left:1rem;padding-right:1rem}
        .rescue-hero {min-height:200px;background-size:auto,75% auto}
        .rescue-hero p {max-width:80%}
        [data-testid="stChatMessage"] {gap:.45rem;padding-left:.45rem;padding-right:.45rem}
    }
    </style>
    """.replace("ARTWORK", f"data:image/webp;base64,{hero_art()}"))
    api_key, model_name = settings()
    enabled = bool(api_key)
    if "turns" not in st.session_state:
        st.session_state.turns = []
        st.session_state.goal = None
    turns = st.session_state.turns

    brand, reset = st.columns([4, 1])
    brand.html('<div class="rescue-brand">▰ &nbsp;PC RESCUE</div>')
    if turns and reset.button("새 대화", width="stretch"):
        st.session_state.turns = []
        st.session_state.goal = None
        st.rerun()
    if not turns:
        st.html('<section class="rescue-hero"><h1>어떤 게임을<br>하고 싶으세요?</h1>'
                '<p>게임과 예산을 알려주시면 함께 쓸 수 있는 부품을 찾아드려요.</p></section>')
    st.caption("시연용 가상 매물과 가격이에요. 배송비, 조립비, Windows 비용은 따로 들어요. AI 답변은 틀릴 수 있어요.")
    if not enabled:
        st.info("지금은 채팅을 시작할 수 없어요. 시연 담당자에게 연결 설정을 확인해 달라고 해주세요.")
    if not turns:
        with st.chat_message("assistant"):
            st.write("안녕하세요! 예를 들어 ‘30만원으로 발로란트 PC 맞춰줘’라고 말해보세요. "
                     "이미 가진 부품 중 이번에 쓰고 싶은 것이 있으면 같이 적어 주세요.")
            for col, (label, example, target) in zip(st.columns(3), EXAMPLES, strict=True):
                col.button(label, width="stretch", disabled=not enabled, on_click=follow_up, args=(example, target))
    for index, (question, reply) in enumerate(turns):
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            render_reply(reply, index, index == len(turns)-1, enabled)
    last_goal = (turns[-1][1]["goal"] or {}) if turns else {}
    if last_goal.get("awaiting_part_model"):
        placeholder = "부품에 적힌 모델명을 알려주세요"
    elif last_goal.get("awaiting_inventory"):
        placeholder = "그래픽카드, 메모리처럼 가진 부품을 알려주세요"
    else:
        placeholder = "30만원으로 발로란트 PC 맞춰줘"
    prompt = st.chat_input(placeholder, max_chars=1000, disabled=not enabled)
    message = st.session_state.pop("pending", "") or prompt
    goal_change = st.session_state.pop("goal_change", None)
    if not message or not message.strip() or not enabled:
        return
    question = safe_text(message.strip(), 1000, api_key)
    history = [{"user": user, "assistant": reply.get("message") or STATUS[reply["status"]],
                "best_options": reply["rows"][0]["plan"] if reply.get("rows") and "plan" in reply["rows"][0] else None}
               for user, reply in turns[-6:]]
    with st.spinner("요청을 확인하고 있어요…"):
        try:
            market = load_market()
            with Gemini(api_key, model_name) as gemini:
                result = run_agent(market, gemini, question, history, st.session_state.goal,
                                   secret=api_key, goal_change=goal_change, ask_about_inventory=True)
        except (ValueError, KeyError, OSError):
            result = dict(status="ERROR", message="데이터셋 또는 Gemini 설정을 확인해 주세요.",
                          goal=None, logs=[])
    if result["goal"] and result["status"] != "ERROR":
        st.session_state.goal = result["goal"]
    if result.get("rows") and (result["goal"] or {}).get("mode") == "optimize":
        latest = result["rows"][0]
        previous = next((reply["rows"][0] for _,reply in reversed(turns) if reply.get("rows")
                         and (reply["goal"] or {}).get("mode") == "optimize"), None)
        if previous and "bundle" in latest["plan"] and "bundle" in previous["plan"]:
            changed = [SLOT_LABELS[k] for k in SLOTS if latest["plan"][k] != previous["plan"][k]]
            if changed:
                result["changes"] = dict(parts=changed, delta=latest["total"]-previous["total"])
    turns.append((question, result))
    st.rerun()


if __name__ == "__main__":
    main()
