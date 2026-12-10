"""Interactive Streamlit chat using the read-only PC RESCUE agent."""
import base64
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from rescue_agent import run_agent, safe_text
from rescue_gemini import DEFAULT_MODEL, Gemini
from rescue_market import LABELS, Market

ROOT = Path(__file__).resolve().parent
EXAMPLES = (
    "40만원으로 포트나이트 권장 사양을 맞춰줘",
    "PC004에 GTX 960을 장착할 수 있어?",
    "파워 교체 없이 30만원으로 발로란트 할 수 있어?",
)
STATUS = {
    "VERIFIED": "조건을 확인했습니다.",
    "INFEASIBLE": "요청 범위에서 조건을 만족하는 구성을 찾지 못했습니다.",
    "NEEDS_INFO": "판단을 마치려면 추가 정보가 필요합니다.",
    "UNSUPPORTED": "지원 범위는 VALORANT·Fortnite용 중고 본체 비교와 GPU·RAM·SSD·파워 교체입니다.",
    "ERROR": "분석을 완료하지 못했습니다.",
}
PART_COLORS = {"base": "#777d8c", "gpu": "#9097ed", "ram": "#afa0c9", "storage": "#95b8c2", "psu": "#bba895"}


@st.cache_resource
def load_market():
    return Market()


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
    pcs = [row["pc_id"] for row in rows]
    for kind, color in PART_COLORS.items():
        values = [row["base"] if kind == "base" else row["costs"].get(kind, 0) for row in rows]
        if any(values):
            fig.add_bar(x=values, y=pcs, orientation="h", name=LABELS.get(kind, "본체"),
                        marker_color=color, hovertemplate="%{y} · %{x:,}원")
    if budget is not None:
        fig.add_vline(x=budget, line_dash="dash", line_color="#ddd", annotation_text=f"예산 {budget:,}원")
    fig.update_layout(barmode="stack", height=max(245, 85 + 35 * len(rows)),
                      margin=dict(l=0, r=15, t=12, b=8), xaxis=dict(tickformat=",.0f", ticksuffix="원",
                      range=[0, 1.12 * max(1, budget or 0, *(row["total"] for row in rows))]),
                      yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=-0.2),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, key=f"chart_{key}", config={"displayModeBar": False})


def part_details(row, budget):
    left, middle, right = st.columns(3)
    left.metric("최종 비용", f"{row['total']:,}원")
    middle.metric("본체", f"{row['base']:,}원")
    right.metric("교체 비용", f"{row['total'] - row['base']:,}원")
    if budget is not None:
        remaining = budget - row["total"]
        st.caption(f"예산 잔액 {remaining:,}원" if remaining >= 0 else f"예산 {-remaining:,}원 초과")
    parts, checks, evidence = st.tabs(["부품 구성", "조건 검사", "근거 자료"])
    with parts:
        st.dataframe(pd.DataFrame(row["parts"]).rename(columns={"part": "부품", "before": "기존",
                                                               "after": "최종", "cost": "교체 비용(원)"}),
                     hide_index=True)
    with checks:
        labels = {"PASS":"충족", "FAIL":"미충족", "UNKNOWN":"확인 필요"}
        st.dataframe([{"검사 항목": k, "판정": labels[v]} for k,v in row["checks"].items()], hide_index=True)
    with evidence:
        st.dataframe([{"규칙 ID": r["rule_id"], "자료": r["title"], "원문 위치":r["location"], "URL":r["url"]}
                      for r in row["evidence"]], hide_index=True,
                     column_config={"URL": st.column_config.LinkColumn("원문", validate=r"^https://")})
        st.dataframe([{"제품·조건 출처": r["title"], "원문 위치": r["location"], "URL": r["url"]}
                      for r in row["sources"]], hide_index=True,
                     column_config={"URL": st.column_config.LinkColumn("원문", validate=r"^https://")})


def follow_up(text):
    st.session_state.pending = text


def render_reply(result, index, latest, enabled):
    status = result["status"]
    goal = result["goal"] or {}
    rows = result.get("rows", [])
    mode = goal.get("mode")
    budget = goal.get("budget_krw")
    st.caption(status)
    if result.get("message"):
        st.text(result["message"])
    elif mode == "optimize" and rows:
        best = rows[0]
        title = "확인 완료 후보 중 최저가" if status == "NEEDS_INFO" else "이 데이터셋의 최저 비용"
        st.markdown(f"**{title}는 {best['pc_id']} · {best['total']:,}원입니다.**")
        tied = [row["pc_id"] for row in rows if row["total"] == best["total"]]
        if len(tied) > 1:
            st.caption("같은 총비용의 매물 " + ", ".join(tied))
    else:
        st.write(STATUS[status])

    levels = {"minimum": "최소", "recommended": "권장", "high": "고사양"}
    if goal.get("game_id"):
        st.caption(f"{goal['game_id'].upper()} · {levels[goal['target_level']]} 사양")
    if goal.get("excluded_parts"):
        st.caption("교체 제외 · " + ", ".join(LABELS[k] for k in goal["excluded_parts"]))
    if result.get("chart"):
        chart(result["chart"], budget, index)
    if rows and mode == "price_compare":
        n = len(result["chart"])
        st.dataframe([{"매물": r["pc_id"], "CPU": r["cpu"], "GPU": r["gpu"], "본체(원)": r["base"]}
                      for r in rows[:n]], hide_index=True)
    elif rows:
        selected = rows[0]["pc_id"]
        if len(rows) > 1:
            selected = st.selectbox("구성 자세히 보기", [row["pc_id"] for row in rows], key=f"pick_{index}")
        part_details(next(row for row in rows if row["pc_id"] == selected), budget)
    if result.get("unknown") or result.get("failures"):
        with st.expander("판단 보류·탈락 사유"):
            for row in result["unknown"]:
                st.text(f"{row['pc_id']} · {row['total']:,}원 · 확인 필요 · {', '.join(row['reasons'])}")
            for row in result["failures"]:
                st.text(f"{row['pc_id']} · 가장 저렴한 탈락 구성 · {', '.join(row['reasons'])}")
    if "evaluated" in result:
        st.caption(f"대상 매물 {result['count']}개 · 직접 검사 {result['evaluated']:,}개 · "
                   f"예산 또는 비용 하한으로 제외 {result['pruned']:,}개 조합")
    if result["logs"]:
        with st.expander(f"에이전트 실행 기록 · {len(result['logs'])}단계"):
            for step, log in enumerate(result["logs"], 1):
                st.text(f"{step}. {log['tool']} · {log['validation']}\n"
                        f"{log['reason']}\n{log['observation']}")
            st.caption(f"모델 요청 {result['calls']}회")
    if latest and enabled and mode == "optimize" and rows:
        st.button("그럼 파워는 그대로 써", key=f"follow_{index}", on_click=follow_up,
                  args=("그럼 파워는 그대로 써",), disabled="psu" in goal["excluded_parts"])


def main():
    st.set_page_config(page_title="PC RESCUE · 업그레이드 채팅", page_icon="▰", layout="centered")
    st.html("""
    <style>
    [data-testid="stMainBlockContainer"] {max-width:940px;padding-top:2.3rem}
    .rescue-brand {font-size:19px;font-weight:750;letter-spacing:-.4px}
    .rescue-hero {min-height:235px;display:flex;justify-content:center;flex-direction:column;
        background:linear-gradient(90deg,#08090a 0%,#08090a 26%,transparent 70%),url('ARTWORK') right center/62% auto no-repeat;
        border-bottom:1px solid #26272a;margin:0 0 1rem}
    .rescue-hero h1 {font-size:clamp(33px,5vw,48px);line-height:1.13;letter-spacing:-.06em;margin:0}
    .rescue-hero p {color:#a3a5ad;max-width:55%;font-size:15px;margin-top:14px}
    @media (max-width:520px) {.rescue-hero {min-height:190px;background-size:auto,80% auto}
        .rescue-hero p {max-width:68%}}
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
        st.html('<section class="rescue-hero"><h1>중고 PC, 어디부터<br>바꿔볼까요?</h1>'
                '<p>게임과 예산을 알려주세요. 매물과 교체 비용을 함께 비교해요.</p></section>')
    st.caption("가상 매물·가격을 사용합니다. 배송비·공임·OS 비용은 제외합니다. AI 답변에는 오류가 있을 수 있습니다.")
    if not enabled:
        st.info("Gemini 키를 .streamlit/secrets.toml의 GEMINI_API_KEY에 저장하면 채팅이 시작됩니다.")
        st.code('GEMINI_API_KEY = "발급받은 키"', language="toml")
    if not turns:
        for col, example in zip(st.columns(3), EXAMPLES):
            col.button(example, width="stretch", disabled=not enabled, on_click=follow_up, args=(example,))
    for index, (question, reply) in enumerate(turns):
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            render_reply(reply, index, index == len(turns)-1, enabled)
    prompt = st.chat_input("게임, 예산, 궁금한 부품을 입력하세요.", max_chars=1000, disabled=not enabled)
    message = st.session_state.pop("pending", "") or prompt
    if not message or not message.strip() or not enabled:
        return
    question = safe_text(message.strip(), 1000, api_key)
    history = [{"user": user, "assistant": reply.get("message") or STATUS[reply["status"]],
                "best_pc": reply["rows"][0]["pc_id"] if reply.get("rows") else None}
               for user, reply in turns[-6:]]
    with st.spinner("데이터와 기술 근거를 확인하는 중…"):
        try:
            market = load_market()
            with Gemini(api_key, model_name) as gemini:
                result = run_agent(market, gemini, question, history, st.session_state.goal, secret=api_key)
        except (ValueError, KeyError, OSError):
            result = dict(status="ERROR", message="데이터셋 또는 Gemini 설정을 확인해 주세요.",
                          goal=None, logs=[])
    if result["goal"] and result["status"] != "ERROR":
        st.session_state.goal = result["goal"]
    turns.append((question, result))
    st.rerun()


if __name__ == "__main__":
    main()
