"""Compose user-approved recovery proposals without altering unapproved conditions."""
from copy import deepcopy

APPROVE = "승인"
DECLINE = "현재 조건 유지"
UNDECIDED = "미결정"


def proposal_key(patch, goal):
    if "budget_krw" in patch:
        return "budget_krw"
    confirmed = patch.get("_confirmed_ui", {})
    if "chip_brands" in confirmed:
        return {"chip_brands_removed": sorted(set(goal.get("chip_brands", {})) - set(confirmed["chip_brands"]))}
    if "excluded_platforms" in confirmed:
        return {"platforms_removed": sorted(set(goal.get("excluded_platforms", ())) - set(confirmed["excluded_platforms"]))}
    return patch


def combine_proposals(goal, proposals, decisions, declined=()):
    """Validate complete decisions; merge removals relative to the same goal snapshot."""
    if len(decisions) != len(proposals) or any(d not in (APPROVE, DECLINE) for d in decisions):
        raise ValueError("모든 조건에 대한 결정을 선택해 주세요.")
    patch, labels, rejected = {}, [], list(declined)
    brands = dict(goal.get("chip_brands", {}))
    platforms = list(goal.get("excluded_platforms", ()))
    confirmed = {}
    for (label, change), decision in zip(proposals, decisions):
        if decision == DECLINE:
            key = proposal_key(change, goal)
            if key not in rejected:
                rejected.append(key)
            continue
        labels.append(label)
        for key, value in change.items():
            if key == "_confirmed_ui":
                for field, remaining in value.items():
                    if field == "chip_brands":
                        removed = set(goal.get(field, {})) - set(remaining)
                        brands = {k: v for k, v in brands.items() if k not in removed}
                        confirmed[field] = brands
                    elif field == "excluded_platforms":
                        removed = set(goal.get(field, ())) - set(remaining)
                        platforms = [p for p in platforms if p not in removed]
                        confirmed[field] = platforms
                    else:
                        raise ValueError("지원하지 않는 조건 변경입니다.")
            elif key in ("locked_options", "purchase_conditions"):
                current = patch.setdefault(key, {})
                if any(k in current and current[k] != v for k, v in value.items()):
                    raise ValueError("서로 충돌하는 부품 조건은 하나만 선택해 주세요.")
                current.update(value)
            elif key in patch and patch[key] != value:
                raise ValueError("서로 다른 비교 기준은 하나만 승인해 주세요.")
            else:
                patch[key] = deepcopy(value)
    if confirmed:
        patch["_confirmed_ui"] = confirmed
    return patch, labels, rejected
