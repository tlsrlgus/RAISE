"""Small, stateless model context; full verified results stay in the harness."""
import re
from rescue_large_context import compact_large_catalog

# Match only unambiguous game/budget requests. Other phrasing keeps the catalog.
_SIMPLE = re.compile(r"(?:발로란트|발로|포트나이트|포트|valorant|fortnite|가진\s*부품\s*없이|보유\s*부품\s*없(?:이|음|어|어요)|최소\s*사양|권장\s*사양|고사양|최소|권장|풀옵|에픽|PC|컴퓨터|본체|조립|견적|맞춰|맞추고|싶어|싶어요|줘|주세요|해|해주세요|해줘|으로|로|용|까지|예산|정도|에서|에|을|를|이|가|은|는|도|만|원|만원|\d+(?:[,.]\d+)*\s*(?:만\s*원|원)|\s|[.!?,~])", re.I)
_PRIVATE = re.compile(r"개인정보|비공개|기밀|인증번호|주민등록|팀원|비밀키|연락처|학교명|학생증|학과|계좌|https?://|[A-Za-z0-9_-]{32,}|[\w.+-]+@[\w.-]+\.\w+|01[016789][ -]?\d{3,4}[ -]?\d{4}", re.I)


def private_text(text):
    return isinstance(text, str) and ("[가림]" in text or bool(_PRIVATE.search(text)))


def recent_history(turns, status_text, safe_text, secret=""):
    result = []
    for user, reply in turns[-6:]:
        user = safe_text(user[:1000], 1000, secret) if user else ""
        if private_text(user):
            continue
        assistant = reply.get("message") or status_text.get(reply.get("status"), "상담 결과")
        assistant = safe_text(assistant[:850], 1000, secret) if assistant else ""
        if private_text(assistant):
            assistant = status_text.get(reply.get("status"), "상담 결과")
        row = (reply.get("rows") or [{}])[0]
        if row.get("plan") and type(row.get("total")) is int:
            assistant = (assistant + f" 최상위 확인 구성 추가 비용: {row['total']}원.")[:1000]
        result.append(dict(user=user, assistant=assistant, best_options=row.get("plan")))
    return result


def compact_goal(payload):
    data = dict(payload)
    if data.get("task") != "assembly":
        return data
    question = data.get("question", "")
    # Simple requests need no IDs. Ambiguous/explicit model requests get the full index.
    if question and not _SIMPLE.sub("", question):
        data.pop("part_catalog", None)
        data.pop("purchase_options", None)
    else:
        data["purchase_options"] = {
            slot: [{k: v for k, v in row.items() if k != "name"} for row in rows]
            for slot, rows in data.get("purchase_options", {}).items()
        }
    return data


def compact_action(payload):
    data = dict(payload)
    if "tool_schemas" not in data:
        return data  # legacy full-PC path: preserve contract
    # The latest utterance may contain nuance not captured in the normalized goal.
    compact = []
    for obs in data.get("observations", []):
        item = dict(obs)
        if not item.get("ok"):
            compact.append(item)  # preserve errors for adaptive recovery
            continue
        details = dict(item.get("data") or {})
        if item.get("tool") == "search_documents":
            # Preserve retrieved text + rule IDs and values; omit redundant source metadata.
            details["hits"] = [dict(topic=h.get("topic"), passage=h.get("passage"),
                                   evidence=[{k: r[k] for k in ("rule_id", "value", "unit", "operator", "scope") if k in r}
                                             for r in h.get("evidence", [])]) for h in details.get("hits", [])]
        elif item.get("tool") == "filter_hardware":
            # Preserve focus, candidate counts, details and unknowns; omit only repeated previews.
            if item.get("arguments", {}).get("focus") != "all":
                details.pop("preview", None)
        item["data"] = details
        compact.append(item)
    data["observations"] = compact
    return data


_compact_goal_before_expansion = compact_goal
def compact_goal(payload):
    return compact_large_catalog(_compact_goal_before_expansion(payload))
