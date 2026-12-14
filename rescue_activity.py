"""Public, session-local progress. No model text, prompts or document bodies."""
from html import escape
from time import monotonic

PARTS = {"cpu": "CPU", "board": "메인보드", "cooler": "냉각 장치", "gpu": "그래픽카드", "ram": "메모리", "storage": "저장장치", "bundle": "기본 부품 묶음",
         "case": "케이스", "psu": "전원 장치", "all": "전체 부품"}
TOOLS = {
    "search_documents": ("자료 검색", "게임 사양과 부품 조건을 확인할 근거를 찾고 있어요."),
    "filter_hardware": ("매물 확인", "가상 장터에서 구매 조건에 맞는 후보를 모으고 있어요."),
    "optimize_upgrade": ("조합별 비용 계산", "함께 쓸 수 있는 부품을 조합해 추가 구매비를 비교하고 있어요."),
    "check_compatibility": ("호환성 검사", "부품의 크기와 전력 등 적용되는 조건을 대조하고 있어요."),
    "draw_comparison": ("가격 비교표 작성", "비교할 수 있도록 확인된 금액을 정리하고 있어요."),
}
MODES = {"price_compare": "부품 가격 비교", "optimize": "PC 구성 찾기", "compatibility": "부품 호환성 확인"}
PROBLEMS = {
    "UNSUPPORTED": "등록 게임 또는 지원 작업을 확인하지 못했어요.",
    "INVALID_MODEL_QUOTE": "보유 부품의 정확한 제품명을 확인하지 못했어요.",
    "INVALID_INVENTORY": "보유 부품 또는 추가 구매 범위를 다시 확인해야 해요.",
    "INVALID_OWNERSHIP": "보유 여부와 부품 정보가 일치하지 않아요.",
    "INVALID_CONSTRAINT_QUOTE": "변경 조건이 이번 발언과 일치하지 않아요.",
    "INVALID_INTENT": "요청 유형을 확인하지 못했어요.",
    "INVALID_SCHEMA": "모델이 반환한 요청 형식을 확인하지 못했어요.",
    "INVALID_CONVERSATION": "모델의 상담 응답을 그대로 사용하기 어려워요.",
    "INVALID_DEFERRED_EXECUTION": "실행 요청을 답변만으로 종료하려 해 다시 확인해요.",
    "INVALID_REGISTERED_GAME_FALLBACK": "등록된 게임의 사양을 찾아 상담 경로를 다시 확인하고 있어요.",
    "TOOL_FAILED": "자료를 처리하지 못해 결과를 사용하지 않았어요.",
    "MISSING_EVIDENCE": "판정에 필요한 근거가 부족해요.",
    "TOOL_NOT_ALLOWED": "허용되지 않은 작업이라 실행하지 않았어요.",
    "TOOL_NOT_READY": "먼저 확인해야 할 조건이 남아 있어요.",
    "INVALID_RESULT_REFERENCE": "현재 상담에서 확인한 결과와 일치하지 않아요.",
    "DUPLICATE_ACTION": "이미 끝낸 작업의 중복 실행을 막았어요.",
    "INVALID_OBSERVATION": "도구 응답의 검증에 실패해 결과를 폐기했어요.",
    "FINAL_VALIDATION_REQUIRED": "최상위 견적의 최종 호환성 검사가 필요해요.",
    "PURPOSE_REQUIRED": "작업 목적이 확인되지 않아 실행을 보류했어요.",
}


def scope_text(scope):
    if "top_k" in scope:
        return f"최대 {scope['top_k']}건"
    if "top_n" in scope:
        return f"최대 {scope['top_n']}개"
    if "target" in scope:
        return f"{scope['target']}번 구성" if scope["target"] else "선택한 부품"
    return PARTS.get(scope.get("focus"), "")


def observation(tool, data):
    if tool == "search_documents":
        return (f"새로 찾은 자료 {data['hits']}건 · 추가로 확인한 기준 {data['added']}개"
                + (f" · 더 필요한 기준 {data['missing']}개" if data["missing"] else ""))
    if tool == "filter_hardware":
        counts = " · ".join(f"{label} {data['counts'][key]:,}개" for key, label in PARTS.items()
                            if key in data["counts"])
        return f"후보 {data['count']:,}개" + (f" · {counts}" if counts else "")
    if tool == "optimize_upgrade":
        status = {"INFEASIBLE":"조건에 맞는 구성이 없어요.", "VERIFIED":"후보 구성을 찾았어요.",
                  "NEEDS_INFO":"확인이 필요한 조건이 있어요."}.get(data["status"], "")
        if data.get("has_build"):
            status = "호환 검사를 통과한 후보가 있어요."
        return (f"직접 검사 {data['evaluated']:,}개 · 계산에서 미리 제외 {data['pruned']:,}개 · "
                f"확인 필요 {data['unknown_count']:,}개. {status}")
    if tool == "check_compatibility":
        values = list(data["checks"].values())
        return (f"조건 충족 {values.count('PASS')}개 · 맞지 않음 {values.count('FAIL')}개 · "
                f"확인 필요 {values.count('UNKNOWN')}개")
    return f"가격을 비교할 항목 {data['row_count']}개를 정리했어요."


class Activity:
    """Each new event replaces the same chat placeholder, without extra API calls."""

    def __init__(self, render):
        self.render = render
        self.started = monotonic()
        self.steps = []
        self.call = 0
        self.scope = ""
        self.catalog = ""
        self.task = "상담 준비"
        self.detail = "이전 대화와 부품 자료를 불러오고 있어요."
        self.paint()

    def add(self, title, detail, state="done", tool="", duration=None):
        self.steps.append(dict(title=title, detail=detail, state=state, tool=tool,
                               at=round(monotonic()-self.started, 2), duration=duration))

    def transport(self, call, phase, event):
        if isinstance(event, tuple) and event[0] == "waiting":
            seconds = event[1]
            note = "다시 보내지 않으셔도 돼요." if seconds >= 5 else ""
            self.paint(f"응답 대기 {seconds}초 · {note}".rstrip(" ·"))
        elif isinstance(event, tuple) and event[0] == "receiving":
            labels = {"game_targets":"게임 설정", "game_id":"게임 이름", "budget_krw":"예산",
                      "ownership_quotes":"부품 이름", "owned_inventory":"보유 부품", "intent":"요청 내용",
                      "question":"확인 질문", "arguments":"작업 조건", "reference":"결과 연결", "focus":"비교 기준"}
            field = labels.get(event[2] if len(event)>2 else "", "응답")
            self.paint(f"{field} 수신 중 · {event[1]}번째 조각")
        elif event == "receiving":
            self.paint("응답 수신 중")

    def __call__(self, event, **data):
        tool = data.get("tool", "")
        title, purpose = TOOLS.get(tool, ("요청 검토", ""))
        if event == "catalog":
            self.catalog = "게임 후보 · " + ", ".join(data["games"])
            self.task, self.detail = "게임 자료 확인", self.catalog
        elif event == "model":
            self.call = data["call"]
            if data["repair"]:
                self.task, self.detail = "조건 다시 읽기", "확인이 필요한 내용을 원래 질문과 대조하고 있어요."
            elif data["phase"] == "goal":
                self.task, self.detail = "요청 이해하기", "이번에 원하는 것과 이전에 알려주신 조건을 구분하고 있어요."
                if self.catalog:
                    self.detail = self.catalog + " — " + self.detail
            elif data["phase"] == "dialogue":
                self.task, self.detail = "답변 작성", "앞서 알려주신 내용과 이번에 확인한 내용을 정리하고 있어요."
            elif data["ready"]:
                self.task, self.detail = "결과 검토", "확인한 내용이 질문에 충분한지, 더 살펴볼 점이 있는지 검토하고 있어요."
            else:
                options = [TOOLS[name][0] for name in data["choices"] if name in TOOLS]
                self.task = "다음 작업 검토"
                self.detail = (" · ".join(options) + " 작업이 필요한지 확인하고 있어요." if options
                               else "질문에 답하려면 무엇이 더 필요한지 살펴보고 있어요.")
                if data["missing"]:
                    self.detail += f" 아직 확인할 자료 주제가 {data['missing']}개 남았어요."
                if self.steps and self.steps[-1]["state"] in ("issue", "blocked", "failed", "retry"):
                    self.task = "막힌 부분 다시 확인"
        elif event == "goal":
            facts = ["현재 PC 진단" if data["diagnosis"] else MODES.get(data["mode"], "상담")]
            if data["games"]:
                facts.append(", ".join(data["games"][:3]) + (" 외" if len(data["games"]) > 3 else ""))
            if data["budget"] is not None:
                facts.append(f"예산 {data['budget']:,}원")
            if data["owned"]:
                facts.append(f"말씀하신 부품 {data['owned']}종")
            self.add("요청 조건 확인", " · ".join(facts))
            self.task, self.detail = "자료 준비", "이 조건에 적용할 검사 항목을 확인하고 있어요."
        elif event == "start":
            self.scope = scope_text(data["scope"])
            self.task = title + (f" · {self.scope}" if self.scope else "")
            self.detail = "입력 검증 통과 · " + purpose
        elif event == "done":
            self.add(title + (f" · {self.scope}" if self.scope else ""), observation(tool, data["summary"]),
                     tool=tool, duration=data["elapsed"])
            self.task, self.detail = "결과 확인", "작업 결과를 상담 조건과 대조하고 있어요."
        elif event == "retry":
            self.task = "연결 재시도"
            reason = {"quota": "API 호출 한도", "overload": "모델 서버 과부하",
                      "output": "모델 출력 한도", "json": "응답 JSON 오류",
                      "service": "모델 서비스 오류"}.get(data.get("cause"), "연결 오류")
            self.detail = f"{reason} · {data['delay']:.1f}초 뒤에 다시 시도해요."
            self.add(self.task, self.detail, "retry")
        elif event == "rejected":
            code = data["code"]
            detail = PROBLEMS.get(code, "검증을 통과하지 못해 결과에 반영하지 않았어요.")
            state = "failed" if code in ("TOOL_FAILED", "INVALID_OBSERVATION") else "blocked"
            self.add(title + " 보류", detail, state)
            self.task, self.detail = "실행 결과 폐기" if state == "failed" else "하네스 검증 보류", detail
        self.paint()

    def finish(self, status):
        """Terminal state comes from the server result, not a model claim."""
        titles = {
            "VERIFIED": ("검증 완료", "검증된 결과를 상담에 표시합니다.", "done"),
            "INFEASIBLE": ("조건 충족 구성 없음", "현재 조건의 탐색 결과를 표시합니다.", "done"),
            "NEEDS_INFO": ("추가 확인 또는 상담 응답", "필요한 확인 사항과 현재 결과를 표시합니다.", "done"),
            "UNSUPPORTED": ("지원 범위 밖", "지원 가능한 범위를 안내합니다.", "blocked"),
            "ERROR": ("실행 중단", "검증을 완료하지 못했습니다.", "failed"),
        }
        title, detail, state = titles.get(status, titles["ERROR"])
        self.add(title, detail, state)
        self.steps[-1]["terminal"] = True
        self.render(timeline(self.steps))

    def paint(self, transport=""):
        meta = []
        if self.call:
            meta.append(f"AI 호출 {self.call}회")
            if not transport and self.task in ("요청 이해하기", "다음 작업 검토", "조건 다시 읽기", "결과 검토"):
                meta.append("응답 대기 중")
        if transport:
            meta.append(transport)
        self.render(timeline(self.steps, (self.task, self.detail, " · ".join(meta))))


def timeline(steps, current=None):
    visible = steps[-3:] if current else steps
    rows = []
    if len(visible) < len(steps):
        rows.append(f'<div class="work-earlier">앞선 기록 {len(steps)-len(visible)}건</div>')
    for entry in visible:
        state = entry["state"]
        marker = {"blocked": "×", "failed": "!", "retry": "↻", "issue": "!"}.get(state, "✓")
        label = {"blocked": "검증 차단", "failed": "실행 실패", "retry": "재시도", "issue": "확인 필요"}.get(state, "완료")
        if entry.get("terminal"):
            label = "최종 상태"
        meta = f'시작 후 {entry["at"]:.1f}초'
        if entry["tool"] and not current:
            meta = f'{entry["tool"]} · {entry["duration"]:.3f}초'

        css_state = state if state in ("blocked", "failed", "retry", "issue") else "done"
        rows.append(f'<div class="work-step {css_state}"><i aria-hidden="true">{marker}</i>'
                    f'<div><span class="work-status">{label}</span> <strong>{escape(entry["title"])}</strong><small>{escape(meta)}</small>'
                    f'<div class="work-detail">{escape(entry["detail"])}</div></div></div>')
    if current:
        title, detail, meta = map(escape, current)
        rows.append(f'<div class="work-step active" role="status" aria-live="polite"><i aria-hidden="true"></i>'
                    f'<div><strong>{title}</strong><div class="work-detail">{detail}</div><small>{meta}</small></div></div>')
    return ('<section class="work-trace" aria-label="하네스 실행 기록">'
            '<div class="work-heading">하네스 · 실행 및 검증</div>' + "".join(rows) + "</section>")
