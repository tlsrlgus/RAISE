"""Model decisions carry references. Only the session can authorize a write."""

import re

from rescue_dialogue import checked_commentary, checked_message
from rescue_build import CHIP_BRANDS, PLATFORMS
from rescue_goal_contract import enum, STRING, INTEGER, CONTRACT_SLOTS, slot_map
from rescue_model_families import FAMILIES, CPU_PATTERN, GPU_PATTERN, norm, says_model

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
    "required": ["action", "quote", "inventory", "objective"],
    "properties": {
        "action": {**enum(*ACTIONS), "description": "현재 PC에 무엇을 바꿔야 하는지 묻는 증상·업그레이드 상담은 diagnose."},
        "quote": STRING,
        "choice": INTEGER,
        "turn": INTEGER,
        "slot": enum(*CONTRACT_SLOTS),
        "question": STRING,
        "need": enum("game", "budget", "inventory", "part_model", "constraint", "pair", "price_kind"),
        "execution": {**enum("estimate", "delegate"),
                      "description": "사용자가 부품 선택이나 미확인 부분의 결정을 맡기면 delegate."},
        "objective": {**enum("unchanged", "cost", "performance"),
                      "description": "최저가 요청은 cost, 같은 예산 안의 최고 성능 요청은 performance. 목표 변경이 없으면 unchanged."},
        "replace_slot": {**enum(*CONTRACT_SLOTS), "description": "기존 구성에서 사용자가 교체를 요청한 범주."},
        "reuse": {**slot_map(CONTRACT_SLOTS, enum("optional", "required", "exclude")),
                  "description": "반드시 사용할 보유품은 required, 사용하지 않을 보유품은 exclude."},
        "inventory": {**enum("none", "include_missing", "unchanged"),
                      "description": "보유 여부 미언급은 unchanged. 보유품 없음 또는 전체 구매를 명시한 경우에만 none. 보유 목록이 완료되어 나머지를 구매할 경우 include_missing이며 기존 보유품은 유지."},
        "facts": slot_map(CONTRACT_SLOTS, enum("owned", "hypothetical", "wanted", "uncertain", "withdrawn")),
        "amount_context": enum("not_budget", "ambiguous"),
        "preference": {**STRING, "description": "다른 필드에 해당하지 않는 선택적 선호의 원문."},
        "chip_brands": slot_map(("cpu", "gpu"), enum(*CHIP_BRANDS, "any")),
        "platforms": {**slot_map(PLATFORMS, enum("exclude", "allow")),
                      "description": "사용자가 이번 발언에서 이름을 직접 말한 장터의 변경만 기록. 없으면 생략."},
    },
}
INTENT_PROMPT = """
goal에는 intent={action,quote,inventory} 필수. 보유품이 없거나 전부 구매하겠다고 밝힌 경우 inventory=none, 일부만 알려준 뒤 빠진 부품 구매에 동의한 경우 include_missing, 언급이 없거나 보유품을 적었다면 unchanged. quote는 이번 발언 그대로. 게임, 예산, 부품은 최상위 필드에 넣는다.
continue=현재 견적의 조건 갱신·재계산, new_topic=사용자가 별도 목적이나 독립된 새 상담을 명시한 경우만, diagnose=현재 PC 점검, search=진단 후 탐색 동의. 현재 PC에서 무엇을 바꿔야 할지 모르는 사용자는 먼저 현재 부품과 문제를 진단한다. 예산 없이도 진단을 시작할 수 있다.
ask는 확인이 필요한 조건 need와 그 이유를 담은 짧은 질문(question)을 작성한다. 수치와 판정 없이 물음표로 끝낸다. 이미 받은 조건은 다시 묻지 않는다.
cheaper=직전보다 싸게, choose=승인 화면 열기, cancel=보류 취소, explain=설명, restore=이전 후보 재검증(부분 복원은 slot), compare=보류한 기준 선택. session의 turn,choice만 참조. 저장은 버튼 전용이다. 명시적으로 견적 선택을 요청하면 choose로 승인 화면을 열고, 현재 견적서 저장 승인 대기가 있을 때만 그 저장을 거절하는 발언을 cancel로 처리한다. 짧은 예·아니요는 직전 질문의 의미로만 해석한다. 보유 여부, 구매 범위, 매물 탐색 동의, 조건 변경은 견적서 저장과 다른 행동이다. 대상이 불분명하면 확인하고 임의로 승인하거나 취소하지 않는다.
견적 실행 요청은 execution=estimate, 사용자가 선택을 맡기거나 불명확한 부품을 알아서 처리해 견적을 원하면 execution=delegate. 이전 실행 요청에 대한 짧은 답이나 기존 견적의 예산·성능 등 조건만 바꾸는 요청은 execution을 생략해 이어간다. 사용자가 직접 고르겠다고 하거나 위임을 철회하면 execution=estimate로 갱신한다. 위임 시 확인 안 된 부품은 구매로 대체 가능하며 알려진 조건은 유지한다. 예산 한도가 없거나 최저 비용 자체를 요청할 때만 unlimited_budget=true. 견적 조건이 충분하면 ask나 conversation으로 종료하지 않는다.
보유 사실과 사용 지시를 구분한다. 특정 보유품을 반드시 쓰라고 했거나 그 부품을 빼고 나머지만 구매하라고 했으면 해당 범주의 reuse=required를 반드시 기록한다. inventory=include_missing나 preference를 함께 사용해도 reuse는 필요하다. optional은 재사용 가능, exclude는 보유품을 쓰지 않고 구매한다. 보유 사실만으로 required 금지. 구매 제외 부품도 필수 구성에서 생략하지 않는다.
사용자가 보유품이나 재사용할 부품이 없다고 밝혔다면 inventory=none을 반드시 포함한다. 다시 소유 여부를 묻지 않는다. 보유 목록이 완료되어 나머지를 구매하는 경우 include_missing으로 기존 보유품을 유지한다. 보유 모델이 정확히 식별되지 않으면 사용자가 말한 명칭 그대로 기록하고 unknown으로 검증하며 임의 SKU로 바꾸지 않는다. 브랜드·장터·성향 등 선택 조건을 정하지 않았어도 추가 질문 없이 실행한다. facts는 범주별 owned, hypothetical, wanted, uncertain, withdrawn 중 하나. 실제 보유·철회만 owned_inventory와 ownership_quotes에 같은 범주로 적는다. 제품명은 원문 그대로. 철회는 null.
칩 제조사 제한은 intent.chip_brands에 cpu, gpu별로 기록한다. 제한 해제는 any. 장터 제외·복원은 intent.platforms에 정식 장터 이름별 exclude, allow로 기록한다. 이번 발언에서 명시한 변경만 담는다. 장터 조건이 없으면 platforms를 생략한다. 구매 상태는 최상위 purchase_conditions에 별도로 넣는다.
한 부품만 바꾸려면 mode=compatibility, intent.replace_slot에 교체 범주를 적는다. 새 모델을 정하지 않았다면 사용자가 밝힌 현재 부품 쌍을 최상위 compatibility_plan에 담고 그 범주에서만 교체 후보를 찾는다. owned_inventory만 채우면 장착 검사에 사용할 쌍이 전달되지 않는다. CPU와 보드의 제품군만 제시되면 compatibility_plan에 해당 원문을 그대로 쓴다. 임의로 세부 모델을 선택하지 않는다. 교체 후보는 장착 검사 범위에 한정하고 성능 향상을 추측하지 않는다.
objective는 매번 입력한다. 최저 비용은 cost, 구체적인 설정 없이 같은 예산에서 최고 성능을 요청하면 performance, 이번 발언에 새 목표가 없으면 unchanged. 성능 우선 요청을 preference에만 기록하지 않는다. 종합 성능 점수가 없으므로 더 좋은 견적을 요청하면 기존 게임의 더 높은 공식 사양을 비교 기준으로 삼아 같은 턴에 실행한다. 명시적으로 고른 사양은 그대로 적용한다. 절대 최고 성능이나 실제 FPS를 보장하지 않는다. 견적 저장 승인과 견적 재탐색은 분리한다.
preference는 선택적 선호의 짧은 원문만. 예산 외 금액 또는 모호한 금액이면 amount_context=not_budget 또는 ambiguous.
"""


def short_polarity(text):
    """Recognize standalone answers only."""
    value = re.sub(r"[\s.!?。]+", "", text.casefold())
    if value in {"예", "네", "넵", "응", "ㅇㅇ", "yes", "y"}:
        return "yes"
    if value in {"아니", "아니요", "아뇨", "ㄴㄴ", "no", "n"}:
        return "no"
    return None


def session_view(turns, panel=None, pending=None):
    view = {"panel": panel, "approval_pending": pending is not None, "results": []}
    if turns:
        latest = turns[-1][1]
        # Explanatory asides must not replace the outstanding intake question.
        if latest.get("read_only"):
            latest = next((reply for _, reply in reversed(turns)
                           if not reply.get("read_only")), latest)
        view.update(
            need=latest.get("needs"),
            pending_question=latest.get("next_question") or latest.get("message") or latest.get("notice"),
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
    # Clarification may be a polite request with no question mark. A separate
    # claim or an invented price/performance figure is not a clarification.
    if isinstance(value, str) and re.search(r"[.!。]\s+\S", value):
        return None
    return checked_commentary(value, secret=secret, context=question)


def _same_utterance(quote, question):
    if not isinstance(quote, str) or not quote.strip():
        return False
    if quote in question:
        return True
    # Permit presentation changes only in the whole utterance, never substring IDs.
    def fold(text):
        return re.sub(r"[\s‐‑–—-]+", "", text.casefold()).replace("기가", "gb")
    return fold(quote).strip(".,!?。") == fold(question).strip(".,!?。")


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


def quoted_family(kind, quote):
    """Extract only an unambiguous user-authored family, not a physical SKU."""
    pattern = {"cpu": CPU_PATTERN, "gpu": GPU_PATTERN, "bundle": CPU_PATTERN}.get(kind)
    if not pattern or not isinstance(quote, str):
        return None
    matches = {norm(hit.group()): hit.group() for hit in FAMILIES.finditer(quote)
               if re.fullmatch(pattern, hit.group(), re.I)}
    return next(iter(matches.values())) if len(matches) == 1 else None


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
    if action == "cancel" and not session.get("approval_pending"):
        return {}, dict(previous or {}), dict(read_only=True, message="취소할 견적서 저장 요청이 없어요. 어떤 조건을 바꾸고 싶은지 알려주세요.", needs=session.get("need") or "constraint")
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
    if intent.get("objective") not in (None, "unchanged", "cost", "performance"):
        raise error("INVALID_INTENT")
    # Persist the requested objective even when budget/game intake interrupts
    # this turn. A later short answer must not reset the optimization objective.
    if intent.get("objective") == "performance":
        previous["pending_performance"] = True
    elif intent.get("objective") == "cost":
        previous.pop("pending_performance", None)
        previous.pop("performance_basis", None)
    if patch.get("mode", previous.get("mode", "optimize")) != "optimize":
        previous.pop("pending_performance", None)
        previous.pop("performance_basis", None)
    if "replace_slot" in intent:
        slot = intent["replace_slot"]
        if slot not in market.slots or patch.get("mode") != "compatibility":
            raise error("INVALID_INTENT")
        previous["replace_slot"] = slot
    elif patch.get("mode",previous.get("mode")) != "compatibility" or action == "new_topic":
        previous.pop("replace_slot", None)
    brands = intent.get("chip_brands", {})
    platforms = intent.get("platforms", {})
    if not isinstance(brands, dict) or not isinstance(platforms, dict):
        raise error("INVALID_CONSTRAINT_QUOTE")
    if brands:
        prior_brands = previous.get("chip_brands", {})
        current = dict(prior_brands)
        for kind, brand in brands.items():
            if kind not in ("cpu", "gpu") or brand not in (*CHIP_BRANDS, "any"):
                raise error("INVALID_CONSTRAINT_QUOTE")
            if brand == prior_brands.get(kind, "any"):
                continue
            if brand == "any":
                if not any(label in norm(question) for label in CHIP_BRANDS[prior_brands[kind]] + (kind,)):
                    raise error("INVALID_CONSTRAINT_QUOTE")
                current.pop(kind)
            elif any(label in norm(question) for label in CHIP_BRANDS.get(brand, ())):
                current[kind] = brand
            else:
                raise error("INVALID_CONSTRAINT_QUOTE")
        if current != prior_brands:
            previous["chip_brands"] = current
    if platforms:
        prior_excluded = set(previous.get("excluded_platforms", []))
        excluded = prior_excluded.copy()
        for platform, rule in platforms.items():
            if platform not in PLATFORMS or rule not in ("exclude", "allow"):
                raise error("INVALID_CONSTRAINT_QUOTE")
            if rule == "allow" and platform not in prior_excluded:
                continue
            # The first two letters of 중고나라 also mean "used", a separate constraint.
            if not any(name in norm(question) for name in
                       (platform, platform.removesuffix("마켓").removesuffix("장터"))):
                raise error("INVALID_CONSTRAINT_QUOTE")
            if rule == "exclude":
                excluded.add(platform)
            else:
                excluded.discard(platform)
        if excluded != prior_excluded:
            previous["excluded_platforms"] = sorted(excluded)
    pref = intent.get("preference")
    if isinstance(pref, str) and pref and pref in question:
        previous["preference"] = pref
    execution = intent.get("execution")
    if execution not in (None, "estimate", "delegate"):
        raise error("INVALID_INTENT")
    if execution and action not in ("diagnose", "search"):
        previous.update(consulting=False, awaiting_search=False, search_accepted=False)
        if previous.get("execution") == "delegate" and execution == "estimate":
            # A new explicit execution request supersedes delegation. Do not
            # preserve a permission to infer missing purchases from an older turn.
            previous.pop("allow_missing_purchases", None)
            if previous.pop("delegated_inventory", False):
                previous["inventory_confirmed"] = False
        previous["execution"] = execution
    if action == "diagnose":
        previous.pop("execution", None)
    reuse = intent.get("reuse", {})
    if not isinstance(reuse, dict) or reuse.keys() - set(market.slots) or any(
            v not in ("optional", "required", "exclude") for v in reuse.values()):
        raise error("INVALID_INVENTORY")
    if reuse:
        previous["reuse"] = {**previous.get("reuse", {}), **reuse}
    inventory = intent.get("inventory", "unchanged")
    if inventory not in ("none", "include_missing", "unchanged"):
        raise error("INVALID_INVENTORY")
    if inventory == "none" and isinstance(intent.get("facts"), dict) and "owned" in intent["facts"].values():
        inventory = "include_missing"
    if inventory == "none":
        previous.pop("delegated_inventory", None)
        if previous.get("owned_inventory"):
            # Completing the inventory does not revoke an existing reuse constraint.
            previous["allow_missing_purchases"] = True
        previous.update(inventory_confirmed=True, awaiting_inventory=False)
    if inventory == "include_missing" and action != "diagnose":
        declared = patch.get("owned_inventory") or {}
        # The model determines whether intake is complete. A previously recorded
        # part is valid context even when the last screen asked a different question.
        # An unsupported completion hint is a no-op, not a fatal goal error.
        if (previous.get("awaiting_inventory") or previous.get("owned_inventory")
                or previous.get("inventory_confirmed")
                or session.get("need") in ("inventory", "remaining_inventory")
                or (isinstance(declared, dict) and any(declared.values()))
                or execution == "delegate"):
            previous.pop("delegated_inventory", None)
            previous.update(allow_missing_purchases=True, inventory_confirmed=True, awaiting_inventory=False)
    facts = intent.get("facts", {})
    owners = patch.pop("owned_inventory", {})
    quotes = patch.pop("ownership_quotes", {})
    if any(not isinstance(x, dict) or x.keys() - set(market.slots) for x in (owners, quotes, facts)):
        raise error("INVALID_OWNERSHIP")
    reported = dict(previous.get("reported_inventory", {}))
    unresolved = []
    for kind, fact in facts.items():
        if fact not in ("owned", "withdrawn", "hypothetical", "wanted", "uncertain"):
            raise error("INVALID_OWNERSHIP")
        if fact not in ("owned", "withdrawn"):
            continue
        # Normalization removes null deletions of absent slots. Their matching
        # withdrawal labels must also be idempotent, not unresolved ownership.
        if fact == "withdrawn" and kind not in previous.get("owned_inventory", {}) and owners.get(kind) is None:
            continue
        quote = quotes.get(kind)
        value = owners.get(kind)
        if (fact == "owned" and kind in previous.get("owned_inventory", {})
                and value == previous["owned_inventory"][kind] and not _same_utterance(quote, question)):
            # Repetition of an existing fact is not a new ownership claim.
            continue
        if fact == "owned" and not _device_label(kind, value, question):
            family = quoted_family(kind, question)
            # Repeated session descriptions are not updates. A missing or paraphrased
            # echo of an unresolved model must not stall a delegated purchase.
            if (not family and previous.get("owned_inventory", {}).get(kind) == "unknown"
                    and previous.get("reuse", {}).get(kind) != "required"
                    and (previous.get("allow_missing_purchases") or previous.get("execution") == "delegate")
                    and not _device_label(kind, quote, question)):
                continue
            if family:
                reported[kind] = family
                patch.setdefault("owned_inventory", {})[kind] = "unknown"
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
            previous["reuse"] = {k:v for k,v in previous.get("reuse", {}).items() if k != kind}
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
                    (kind in ("gpu", "cpu", "bundle") and FAMILIES.fullmatch(quote))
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
                    # Never accept an inferred SKU. Keep a single grounded family
                    # as an unresolved label; otherwise preserve existing facts
                    # and ask only about the ungrounded slot.
                    label = quoted_family(kind, quote)
                    if not label:
                        unresolved.append(kind)
                        continue
                    reported[kind] = label
                else:
                    reported[kind] = (value if value != "unknown" else
                                      quoted_family(kind, quote) or "모델 미확인")
                value = "unknown"
        patch.setdefault("owned_inventory", {})[kind] = value
    # Some responses fill the ownership field but omit its redundant fact tag.
    # Intake can retain a grounded label only. Never authorize a free SKU here.
    for kind in owners.keys() - facts.keys():
        if kind in previous.get("owned_inventory", {}) or owners[kind] is None:
            continue
        label = _device_label(kind, owners[kind], question) or quoted_family(kind, question)
        if (label and inventory != "none" and
                (session.get("need") in ("inventory", "remaining_inventory", "part_model")
                 or _same_utterance(quotes.get(kind), question))):
            reported[kind] = label
            patch.setdefault("owned_inventory", {})[kind] = "unknown"
        else:
            unresolved.append(kind)
    if patch.get("owned_inventory"):
        previous["confirmed_parts"] = {
            k: v for k, v in previous.get("confirmed_parts", {}).items() if k not in patch["owned_inventory"]
        }
    previous["reported_inventory"] = reported
    if unresolved:
        names = {"cpu":"CPU", "board":"메인보드", "cooler":"냉각 장치", "gpu":"그래픽카드", "ram":"메모리", "bundle":"CPU·메인보드·쿨러",
                 "storage":"저장장치", "psu":"전원 장치", "case":"케이스"}
        missing = ", ".join(names[k] for k in unresolved)
        return patch, previous, dict(needs="constraint", unresolved=unresolved, message=(
            f"이번 컴퓨터에 다시 쓸 부품이 {missing} 맞나요? 쓰실 거라면 제품에 적힌 이름을 알려주세요."))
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
        if not row or set(row["plan"]) != set(market.slots):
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
            if slot is not None and slot not in market.slots:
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
        if isinstance(wording, str):
            wording = re.split(r"[.!。]\s+", wording)[-1].strip()
        msg = checked_question(wording, question, secret)
        need = intent.get("need")
        if not msg or need not in INTENT["properties"]["need"]["enum"]:
            raise error("INVALID_QUESTION")
        return patch, previous, dict(message=msg, needs=need)
    return patch, previous, None
