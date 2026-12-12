"""Model decisions carry references. Only the session can authorize a write."""

import re

from rescue_dialogue import checked_message
from rescue_goal_contract import enum, STRING, INTEGER, SLOTS, slot_map
from rescue_model_families import FAMILIES, norm, says_model

ACTIONS = (
    "continue",
    "ask",
    "diagnose",
    "search",
    "cheaper",
    "choose",
    "restore",
    "explain",
    "cancel",
    "compare",
    "new_topic",
)
INTENT = {
    "type": "object",
    "additionalProperties": False,
    "required": ["action", "quote"],
    "properties": {
        "action": enum(*ACTIONS),
        "quote": STRING,
        "choice": INTEGER,
        "turn": INTEGER,
        "slot": enum(*SLOTS),
        "question": STRING,
        "need": enum("game", "budget", "inventory", "part_model", "constraint", "pair", "price_kind"),
        "inventory": enum("none", "include_missing", "unchanged"),
        "facts": slot_map(SLOTS, enum("owned", "hypothetical", "wanted", "uncertain", "withdrawn")),
        "amount_context": enum("not_budget", "ambiguous"),
        "preference": STRING,
    },
}
INTENT_PROMPT = """
goal에는 intent={action,quote} 필수. quote는 이번 발언 그대로. 게임, 예산, 부품은 최상위 필드에 넣는다.
continue=조건 갱신·새 견적, new_topic=별도 목적, diagnose=현재 PC 점검, search=진단 후 탐색 동의.
ask는 확인이 필요한 조건 need와 그 이유를 담은 짧은 질문(question)을 작성한다. 수치와 판정 없이 물음표로 끝낸다. 이미 받은 조건은 다시 묻지 않는다.
cheaper=직전보다 싸게, choose=승인 화면 열기, cancel=보류 취소, explain=설명, restore=이전 후보 재검증(부분 복원은 slot), compare=보류한 기준 선택. session의 turn,choice만 참조. 저장은 버튼 전용.
재사용 없음은 inventory=none, 빠진 부품 구매 동의는 include_missing. facts는 범주별 owned, hypothetical, wanted, uncertain, withdrawn 중 하나. 실제 보유·철회만 owned_inventory와 ownership_quotes에 같은 범주로 적는다. 제품명은 원문 그대로. 철회는 null.
preference는 선호 원문. 예산 외 금액 또는 모호한 금액이면 amount_context=not_budget 또는 ambiguous.
"""


def session_view(turns, panel=None, pending=None):
    view = {"panel": panel, "approval_pending": pending is not None, "results": []}
    if turns:
        latest = turns[-1][1]
        view.update(
            need=latest.get("needs"),
            status=latest.get("status"),
            comparisons=[c["label"] for c in latest.get("profile_choices", [])],
            targets=[c["target"] for c in latest.get("profile_choices", [])],
            observations=[x["observation"] for x in latest.get("logs", [])[-3:]],
        )
    for i, (_, reply) in enumerate(turns):
        rows = reply.get("rows", [])
        if not rows or (reply.get("goal") or {}).get("mode") != "optimize":
            continue
        view["results"].append(
            dict(
                turn=i,
                candidates=[
                    dict(choice=j, total=r["total"], plan=r["plan"])
                    for j, r in enumerate(rows[: reply["goal"]["top_n"]], 1)
                    if r.get("status") == "PASS"
                ],
            )
        )
    if len(view["results"]) > 4:
        view["results"] = view["results"][:1] + view["results"][-3:]
    return view


def checked_question(value, question, secret):
    msg = checked_message(value, secret=secret)
    if not msg or len(msg) < 2 or msg in question or not msg.endswith("?") or msg.count("?") != 1:
        return None
    if re.search(r"[.!。](?:\s|$)", msg):
        return None
    # A question can refer back to user-supplied identifiers, never invent figures.
    tokens = r"\d+(?:[.,]\d+)*(?:\s*(?:만\s*원|원|fps|gb|w|프레임|기가))?"
    if set(re.findall(tokens, msg.casefold())) - set(re.findall(tokens, question.casefold())):
        return None
    return msg


def _same_utterance(quote, question):
    if not isinstance(quote, str) or not quote.strip():
        return False
    if quote in question:
        return True
    # Permit presentation changes only in the whole utterance, never substring IDs.
    def fold(text):
        return re.sub(r"[\s‐‑–—-]+", "", text.casefold()).replace("기가", "gb")
    return fold(quote) == fold(question)


def _device_label(kind, value, question):
    """Recover the user's own label, never an inferred product ID or extra suffix."""
    if not isinstance(value, str) or not 0 < len(value) <= 160 or value == "unknown":
        return None
    if value in question and says_model(value, question):
        return value
    if kind == "ram":
        match = re.fullmatch(r"(?:램|ram)?(\d+)gb(?:램|ram)?", norm(value))
        if match:
            # A GPU's VRAM alone is not evidence of system memory.
            size = match[1] + r"\s*(?:기가|gb)"
            found = re.search(rf"(?:램|ram|메모리)\s*{size}(?![a-z0-9])|(?<!\d){size}\s*(?:램|ram|메모리)", question, re.I)
            if found:
                return found.group()
    return value if says_model(value, question) else None


def apply_intent(intent, raw, previous, question, market, session, error, secret):
    """Validate a patch locally, without mutating any session object."""
    if (
        not isinstance(intent, dict)
        or intent.keys() - INTENT["properties"].keys()
        or intent.get("action") not in ACTIONS
        or not _same_utterance(intent.get("quote"), question)
    ):
        raise error("INVALID_INTENT")
    action = intent["action"]
    if intent.get("amount_context") not in (None, "not_budget", "ambiguous"):
        raise error("INVALID_AMOUNT_CONTEXT")
    if (
        raw.get("budget_krw") is None
        and not intent.get("amount_context")
        and re.search(r"\d\s*(?:만\s*)?원", question)
    ):
        raise error("INVALID_MISSING_AMOUNT_CONTEXT")
    if action == "new_topic":
        previous = {}
    previous = dict(previous or {}, user_device_input=True)
    patch = dict(raw)
    previous.pop("price_limit_checked", None)
    if intent.get("preference"):
        pref = intent["preference"]
        if not isinstance(pref, str) or pref not in question:
            raise error("INVALID_PREFERENCE")
        previous["preference"] = pref
    inventory = intent.get("inventory", "unchanged")
    if inventory not in ("none", "include_missing", "unchanged"):
        raise error("INVALID_INVENTORY")
    if inventory == "none":
        if previous.get("owned_inventory"):
            raise error("INVALID_WITHDRAWAL")
        previous.update(inventory_confirmed=True, awaiting_inventory=False)
    if inventory == "include_missing" and action != "diagnose":
        if not previous.get("awaiting_inventory") and session.get("need") != "remaining_inventory":
            raise error("INVALID_INVENTORY")
        previous.update(allow_missing_purchases=True, inventory_confirmed=True, awaiting_inventory=False)
    facts = intent.get("facts", {})
    owners = patch.pop("owned_inventory", {})
    quotes = patch.pop("ownership_quotes", {})
    if any(not isinstance(x, dict) or x.keys() - set(SLOTS) for x in (owners, quotes, facts)):
        raise error("INVALID_OWNERSHIP")
    reported = dict(previous.get("reported_inventory", {}))
    unresolved = []
    for kind, fact in facts.items():
        if fact not in ("owned", "withdrawn", "hypothetical", "wanted", "uncertain"):
            raise error("INVALID_OWNERSHIP")
        if fact not in ("owned", "withdrawn"):
            continue
        quote = quotes.get(kind)
        value = owners.get(kind)
        if fact == "owned" and value == previous.get("owned_inventory", {}).get(kind) and value is not None and value != "unknown":
            if kind in previous.get("confirmed_parts", {}) and not _same_utterance(quote, question):
                continue
        if kind not in owners or not _same_utterance(quote, question):
            if fact == "withdrawn":
                unresolved.append(kind)
                continue
            label = _device_label(kind, value, question) or _device_label(kind, quote, question)
            if not label or inventory == "none":
                unresolved.append(kind)
                continue
            quote = question
            if kind not in owners or not _device_label(kind, value, question):
                # A quotation by itself is not a product selection.
                if value is None and not (FAMILIES.fullmatch(label) or kind == "ram" and re.search(r"\d+\s*(?:gb|기가)",label,re.I)):
                    unresolved.append(kind)
                    continue
                reported[kind] = label
                patch.setdefault("owned_inventory", {})[kind] = "unknown"
                continue
        if fact == "owned" and value != "unknown":
            label = _device_label(kind, value, question)
            if label:
                value, quote = label, question
        if fact == "withdrawn":
            if kind not in previous.get("owned_inventory", {}) or value is not None:
                raise error("INVALID_WITHDRAWAL")
            reported.pop(kind, None)
        else:
            if inventory == "none" or not isinstance(value, str) or not 0 < len(value) <= 160:
                raise error("INVALID_OWNERSHIP")
            if (
                value != "unknown"
                and not says_model(value, quote)
                and (
                    (kind in ("gpu", "bundle") and FAMILIES.fullmatch(quote))
                    or (kind == "ram" and re.fullmatch(r"(?:램\s*)?\d+\s*(?:GB|기가)", quote, re.I))
                )
            ):
                # Never let an inferred SKU turn a family label into a confirmed part.
                reported[kind] = quote
                patch.setdefault("owned_inventory", {})[kind] = "unknown"
                continue
            pid = market.match_product(kind, value)
            if pid != "unknown" and any(
                says_model(alias, quote) for alias in (pid, market.product_name(kind, pid))
            ):
                value = pid
                reported[kind] = market.product_name(kind, pid)
            else:
                if value != "unknown" and not says_model(value, quote):
                    raise error("INVALID_MODEL_QUOTE")
                reported[kind] = value if value != "unknown" else "모델 미확인"
                value = "unknown"
        patch.setdefault("owned_inventory", {})[kind] = value
    if owners.keys() - facts.keys():
        raise error("INVALID_OWNERSHIP")
    if patch.get("owned_inventory"):
        previous["confirmed_parts"] = {
            k: v for k, v in previous.get("confirmed_parts", {}).items() if k not in patch["owned_inventory"]
        }
    previous["reported_inventory"] = reported
    if unresolved:
        names = {"gpu":"그래픽카드", "ram":"메모리", "bundle":"CPU·메인보드·쿨러",
                 "storage":"저장장치", "psu":"전원 장치", "case":"케이스"}
        missing = ", ".join(names[k] for k in unresolved)
        return patch, previous, dict(needs="constraint", unresolved=unresolved, message=(
            f"{missing}을 이번 컴퓨터에 다시 쓰실 건가요? 쓰실 거라면 제품에 적힌 이름을 알려주세요."))
    if action in ("search", "diagnose"):
        if action == "search" and not previous.get("awaiting_search"):
            raise error("INVALID_SEARCH_CONSENT")
        previous.update(
            consulting=True, search_accepted=action == "search", awaiting_search=action == "diagnose"
        )
    choice = intent.get("choice", 1)
    if type(choice) is not int or choice < 1:
        raise error("INVALID_CHOICE")
    if action in ("choose", "restore", "explain", "cheaper"):
        turn = intent.get("turn", session.get("panel"))
        if type(turn) is not int or (action != "restore" and turn != session.get("panel")):
            raise error("INVALID_RESULT_REFERENCE")
        result = next((r for r in session.get("results", []) if r["turn"] == turn), {})
        row = next((r for r in result.get("candidates", []) if r["choice"] == choice), None)
        if not row or set(row["plan"]) != set(SLOTS):
            raise error("INVALID_RESULT_REFERENCE")
        if action == "cheaper":
            if choice != 1 or not row["total"]:
                raise error("INVALID_PRICE_LIMIT")
            prior_budget = previous.get("budget_krw")
            patch["budget_krw"] = min(
                row["total"] - 1, prior_budget if prior_budget is not None else row["total"] - 1
            )
            previous["price_limit_checked"] = True
        elif action == "restore" or (action == "choose" and choice != 1):
            slot = intent.get("slot")
            if slot is not None and slot not in SLOTS:
                raise error("INVALID_SLOT")
            patch["locked_options"] = {slot: row["plan"][slot]} if slot else dict(row["plan"])
        else:
            return patch, previous, dict(event=action, choice=choice, turn=turn)
    if action == "compare":
        if choice > len(session.get("comparisons", [])):
            raise error("INVALID_CHOICE")
        return patch, previous, dict(event="compare", choice=choice)
    if action == "cancel":
        return patch, previous, dict(event="cancel")
    if action == "ask":
        wording = intent.get("question")
        if isinstance(wording, str) and wording.count("?") == 1:
            wording = re.split(r"[.!。]\s+", wording)[-1].strip()
        msg = checked_question(wording, question, secret)
        need = intent.get("need")
        if not msg or need not in INTENT["properties"]["need"]["enum"]:
            raise error("INVALID_QUESTION")
        return patch, previous, dict(message=msg, needs=need)
    return patch, previous, None
