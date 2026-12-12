"""Model decisions carry references. Only the session can authorize a write."""

import re

from rescue_dialogue import checked_message
from rescue_goal_contract import enum, STRING, INTEGER, SLOTS, slot_map
from rescue_model_families import FAMILIES, says_model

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
type=goal이면 반드시 intent를 작성한다. 게임, 예산, 부품은 intent 바깥 최상위 필드에 빠짐없이 쓴다.
예시 형식 {"type":"goal","mode":"optimize","game_id":"게임ID","budget_krw":420000,"intent":{"action":"continue","inventory":"none","quote":"42만원으로 전부 새로 맞춰줘"}}
원화 금액이 예산이 아니거나 불명확하면 intent.amount_context=not_budget 또는 ambiguous. 새 견적 요청은 continue, 현재 PC 점검만 diagnose.
질문은 사용자 말을 되풀이하지 말고 빠진 조건 하나를 존댓말로 물어본다. 질문은 숫자나 판정 없이 물음표로 끝낸다. intent.action은 이번 발언의 목적이다. quote는 현재 발언 그대로 인용. continue=조건 패치, new_topic=별도 목적,
ask=지금 꼭 필요한 질문(question,need), diagnose=현재 부품으로 먼저 진단, search=진단 후 매물 탐색 동의,
cheaper=직전보다 싼 조건, choose=현재 견적 승인 화면 요청, cancel=보류 취소, explain=후보 설명,
restore=이전 후보 재검증(특정 부품만이면 slot), compare=보류한 비교 기준 선택.
session의 turn과 choice 번호만 참조한다. 저장은 버튼에서만 가능하다. 모호한 참조는 질문한다.
재사용하지 않겠다고 명시한 경우 inventory=none, 빠진 부품 구매 동의는 include_missing.
보유 부품은 owned_inventory, ownership_quotes, intent.facts에 동일 범주로 모두 기록한다. 부품별 facts는 owned(확인), hypothetical(가정), wanted(구매), uncertain(불확실), withdrawn(철회).
보유와 철회만 owned_inventory 및 ownership_quotes에 넣는다. owned_inventory 값은 ID로 변환하지 말고 사용자가 적은 모델명 그대로, ownership_quotes는 해당 부분의 짧은 원문이다.
preference는 이번 원문 중 선호 표현. 예산 등 기존 조건 변경에는 change_quotes가 필요하다.
기존 목표를 그대로 복사하지 않는다. 불완전해도 진단, 검색, 질문 중 목표에 적절한 것을 결정한다.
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
    if not msg or msg in question or not msg.endswith("?") or msg.count("?") != 1:
        return None
    if re.search(r"[.!。](?:\s|$)", msg):
        return None
    # A question can refer back to user-supplied identifiers, never invent figures.
    tokens = r"\d+(?:[.,]\d+)*(?:\s*(?:만\s*원|원|fps|gb|w|프레임|기가))?"
    if set(re.findall(tokens, msg.casefold())) - set(re.findall(tokens, question.casefold())):
        return None
    return msg


def apply_intent(intent, raw, previous, question, market, session, error, secret):
    """Validate a patch locally, without mutating any session object."""
    if (
        not isinstance(intent, dict)
        or intent.keys() - INTENT["properties"].keys()
        or intent.get("action") not in ACTIONS
        or not isinstance(intent.get("quote"), str)
        or not intent["quote"].strip()
        or intent["quote"] not in question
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
    for kind, fact in facts.items():
        if fact not in ("owned", "withdrawn", "hypothetical", "wanted", "uncertain"):
            raise error("INVALID_OWNERSHIP")
        if fact not in ("owned", "withdrawn"):
            continue
        quote = quotes.get(kind)
        if not isinstance(quote, str) or not quote.strip() or quote not in question or kind not in owners:
            raise error("INVALID_OWNERSHIP_QUOTE")
        value = owners[kind]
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
        msg = checked_question(intent.get("question"), question, secret)
        need = intent.get("need")
        if not msg or need not in INTENT["properties"]["need"]["enum"]:
            raise error("INVALID_QUESTION")
        return patch, previous, dict(message=msg, needs=need)
    return patch, previous, None
