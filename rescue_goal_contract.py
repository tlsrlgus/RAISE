"""Gemini assembly-goal wire contract and conservative normalization.

Only model-produced intent metadata is normalized. The harness still validates
ownership, user quotes, product IDs, budget bounds, tool inputs and final results.
"""
import math
import re

SLOTS = ("bundle", "gpu", "ram", "storage", "psu", "case")
STRING = {"type": "string"}
NULLABLE_TEXT = {"type": ["string", "null"]}
INTEGER = {"type": "integer"}
MAP_FIELDS = ("owned_inventory", "locked_options", "purchase_conditions", "compatibility_plan",
              "runtime_profile", "ownership_quotes", "change_quotes")
PROFILE_KEYS = ("os", "os_build", "os_arch", "tpm_enabled", "tpm_version", "secure_boot")
QUOTE_FIELDS = ("budget_krw", "game_id", "target_level", "game_targets", "purchase_conditions", "locked_options",
                "unlimited_budget", "mode", "top_n", "price_kind", "compatibility_plan",
                "owned_inventory", "owned_bios", "runtime_profile")


def enum(*values):
    return {"type": "string", "enum": list(values)}


def slot_map(keys, value, nullable=False):
    return {"type": ["object", "null"] if nullable else "object",
            "properties": {k: value for k in keys}, "additionalProperties": False}


# These are the only assembly goal fields accepted before server-side grounding.
# Conversation-only fields (question, followup) are deliberately separate.
ASSEMBLY_PROPERTIES = {
    "mode": enum("optimize", "price_compare", "compatibility"),
    "game_id": STRING,
    "target_level": STRING,
    "game_targets": {"type": "array", "minItems": 1, "maxItems": 12, "items": {
        "type": "object", "properties": {"game_id": STRING, "profile_id": STRING},
        "required": ["game_id"], "additionalProperties": False}},
    "game_target_mode": enum("add", "replace"),
    "budget_krw": {"type": ["integer", "null"]},
    "unlimited_budget": {"type": "boolean"},
    "top_n": INTEGER,
    "price_kind": enum(*SLOTS),
    "owned_inventory": slot_map(SLOTS, NULLABLE_TEXT),
    "locked_options": slot_map(SLOTS, NULLABLE_TEXT),
    "purchase_conditions": slot_map(SLOTS, {"type": ["array", "null"], "items": enum("new", "used")}),
    "compatibility_plan": slot_map(SLOTS, STRING),
    "runtime_profile": slot_map(PROFILE_KEYS, STRING, nullable=True),
    "owned_bios": NULLABLE_TEXT,
    "consulting": {"type": "boolean"},
    "ownership_quotes": slot_map(SLOTS, STRING),
    "change_quotes": slot_map(QUOTE_FIELDS, STRING),
}

GOAL_CONTRACT_PROMPT = """
출력은 세 가지 중 하나다. type=goal이면 이번 발언에서 확인된 목표 필드만 넣고, 아직 모르는 항목·빈 문자열·임의 기본값·빈 맵은 생략한다. 정보가 부족하더라도 이해한 게임·예산 등은 goal로 반환한다. 사용자에게 물을 문장은 goal.question에 넣지 말고 필요하면 followup={need,message}만 쓴다. type=clarify는 실제 대상이 모호해 추출할 수 없을 때만 쓰며 type, question만 반환한다. type=unsupported에는 type만 반환한다.
이전 목표의 모든 값을 복사하지 않는다. change_quotes에는 이번에 실제로 변경하는 필드와 이를 뒷받침하는 이번 발언의 정확한 인용만 넣는다. 이미 보유한 부품만 owned_inventory와 ownership_quotes에 넣는다. 맵의 null은 명시적인 해당 부품 해제·삭제에만 사용한다. 알 수 없다는 이유로 기존 예산·게임·보유품을 null로 바꾸지 않는다. 예산은 원 단위 정수이며 단위가 애매하면 추측하지 않는다. 명시적 무제한일 때만 unlimited_budget=true와 budget_krw=null을 사용한다. 카탈로그에 없는 ID는 만들지 않는다. 사용자에게 JSON이나 정해진 입력 형식을 요구하지 않는다.
""".strip()

_ALIASES = {
    "mode": {"optimize":"optimize", "조립":"optimize", "견적":"optimize", "업그레이드":"optimize",
             "price_compare":"price_compare", "가격비교":"price_compare", "가격 비교":"price_compare",
             "compatibility":"compatibility", "호환성":"compatibility", "장착검사":"compatibility"},
    "game_id": {"valorant":"valorant", "발로란트":"valorant", "발로":"valorant",
                "fortnite":"fortnite", "포트나이트":"fortnite"},
    "target_level": {"minimum":"minimum", "최소":"minimum", "최소 사양":"minimum",
                     "recommended":"recommended", "권장":"recommended", "권장 사양":"recommended",
                     "high":"high", "고사양":"high", "풀옵":"high", "에픽":"high"},
    "price_kind": {**{k:k for k in SLOTS}, "그래픽카드":"gpu", "그래픽 카드":"gpu", "램":"ram",
                   "메모리":"ram", "ssd":"storage", "저장장치":"storage", "파워":"psu", "케이스":"case"},
}


def _optional_blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _integer(value, budget=False):
    if type(value) is float and math.isfinite(value) and value.is_integer():
        return int(value)
    if not isinstance(value, str):
        return value
    value = value.strip()
    match = re.fullmatch(r"([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\s*(만\s*원|만|원))?", value) if budget else re.fullmatch(r"([0-9]+)", value)
    if not match:
        return value  # invalid/ambiguous values must still be rejected, not guessed
    digits = match[1].replace(",", "")
    if len(digits) > 12:
        return value
    unit = (match[2] or "").replace(" ", "") if budget else ""
    return int(digits) * (10000 if unit in ("만", "만원") else 1)


def _boolean(value):
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    return value


def normalize_assembly_decision(raw, previous_goal=None):
    """Canonicalize safe representation differences; never silently discard unknown goal fields.

    Explicit unsupported/clarify variants cannot carry executable goal data. The
    goal variant may carry presentation metadata, but the validator never sees it.
    Invalid substantive fields survive so the normal recovery path can inspect them.
    """
    if not isinstance(raw, dict):
        return raw
    prior = previous_goal if isinstance(previous_goal, dict) else {}
    out = dict(raw)
    kind = out.get("type")
    if isinstance(kind, str):
        kind = kind.strip().lower()
        out["type"] = kind
    if kind == "unsupported":
        return {"type": "unsupported"}
    if kind == "clarify":
        # A clarify reply has no authority to modify goal state.
        return {k: out[k] for k in ("type", "question") if k in out}
    if kind != "goal":
        return out
    # These fields are defined presentation metadata, not executable goal data.
    out.pop("question", None)
    # followup is consumed by rescue_agent before goal validation; preserve it.
    for field, aliases in _ALIASES.items():
        if field not in out:
            continue
        value = out[field]
        if _optional_blank(value) or (isinstance(value, str) and value.strip().lower() in ("unknown", "unspecified")):
            out.pop(field)
        elif isinstance(value, str):
            out[field] = aliases.get(value.strip().lower(), value.strip())
    for field in ("unlimited_budget", "consulting"):
        if field in out:
            if _optional_blank(out[field]):
                out.pop(field)
            else:
                out[field] = _boolean(out[field])
    for field in ("budget_krw", "top_n"):
        if field not in out:
            continue
        if _optional_blank(out[field]):
            if field == "budget_krw" and out.get("unlimited_budget") is True:
                out[field] = None
            else:
                out.pop(field)
        else:
            out[field] = _integer(out[field], field == "budget_krw")
    if "owned_bios" in out and isinstance(out["owned_bios"], str):
        out["owned_bios"] = out["owned_bios"].strip()
        if not out["owned_bios"]:
            out.pop("owned_bios")
    for field in MAP_FIELDS:
        if field not in out:
            continue
        value = out[field]
        if value is None:
            if field != "runtime_profile" or not prior.get("runtime_profile"):
                out.pop(field)
            continue
        if not isinstance(value, dict):
            continue  # wrong type must be repaired, not hidden
        old = prior.get(field)
        old = old if isinstance(old, dict) else {}
        cleaned = {}
        for k, v in value.items():
            if field in ("change_quotes", "ownership_quotes"):
                if _optional_blank(v):
                    continue
                # Do not trim or rewrite literal evidence: server checks the original utterance.
                cleaned[k] = v
                continue
            if isinstance(v, str):
                v = v.strip()
                if not v:
                    continue
            if field in ("owned_inventory", "locked_options", "purchase_conditions") and k in SLOTS:
                if v is None and k not in old:
                    continue  # deleting a nonexistent value is a no-op
                if field == "purchase_conditions" and isinstance(v, str) and v.lower() in ("new", "used"):
                    v = [v.lower()]
                if field in ("locked_options", "purchase_conditions") and k in old and v == old[k]:
                    continue  # repeated unchanged condition is not a change
            elif field in ("runtime_profile", "compatibility_plan") and v is None:
                # These maps don't implement per-key deletion; null is a missing observation.
                continue
            cleaned[k] = v
        if cleaned:
            out[field] = cleaned
        else:
            out.pop(field)
    quotes = out.get("change_quotes")
    if isinstance(quotes, dict):
        # Only quotes about fields still present can be evaluated. Do not fabricate a quote.
        quotes = {k:v for k,v in quotes.items() if k in out and k in QUOTE_FIELDS}
        if quotes:
            out["change_quotes"] = quotes
        else:
            out.pop("change_quotes", None)
    return out


def schema_error_details(data, required, optional=()):
    """No user text, raw model JSON, arbitrary keys or secret values in diagnostics."""
    expected = set(required) | set(optional)
    if not isinstance(data, dict):
        return {"expected_type":"object", "actual_type":type(data).__name__}
    missing = sorted(set(required) - data.keys())
    unexpected = set(data) - expected
    known = set(ASSEMBLY_PROPERTIES) | {"type", "question", "followup", "tool", "arguments", "actions", "reason", *SLOTS, *PROFILE_KEYS}
    return {"missing_fields":missing, "unexpected_known_fields":sorted(unexpected & known),
            "unexpected_other_count":len(unexpected - known)}


def diagnostic_code(code):
    return code if isinstance(code, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{1,70}", code) else "INVALID_GOAL"
