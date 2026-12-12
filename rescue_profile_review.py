"""Read-only alternatives for performance targets without a direct match."""
import re

from rescue_games import FPS_METRICS, RESOLUTION_LABELS


PRESETS = {"ultra": "울트라", "high": "높음", "low": "낮음", "lowest": "매우 낮음",
           "medium": "중간", "epic": "에픽", "overdrive": "오버드라이브"}
FEATURES = {"ray_tracing": "레이트레이싱", "path_tracing": "패스 트레이싱",
            "frame_generation": "프레임 생성", "mods": "모드·셰이더"}


def settings_label(resolution, preset, features):
    parts = []
    if resolution:
        parts.append(RESOLUTION_LABELS.get(tuple(resolution), "×".join(map(str, resolution))))
    if preset:
        parts.append(PRESETS.get(preset, preset))
    parts.extend(FEATURES[k] for k in features)
    return " ".join(parts)


def requested_label(library, request):
    settings = settings_label(request["resolution"], request["preset"], request["features"])
    parts = [library.name(request["game_id"]), settings]
    if request["fps"]:
        metric = {"average": "평균", "percentile_1": "안정적인", None: "항상 최소"}[request["fps_metric"]]
        parts.append(f"{metric} {request['fps']} FPS")
    return " ".join(filter(None, parts))


def comparison_options(library, request, retrieved):
    """Each selectable option has a complete set of retrieved source IDs.

    Measurements below a threshold can explain a gap, never satisfy it.
    An absolute minimum is never substituted with a percentile or mean.
    """
    gid = request["game_id"]
    fps, metric = request["fps"], request["fps_metric"]
    choices = []
    limit = None
    for p in library.profiles.values():
        if p["game_id"] != gid:
            continue
        rid = library.rule_id(p["id"])
        if rid not in retrieved:
            continue
        rules = [rid]
        if p.get("additional_source"):
            rules.append(rid + "_ADDITIONAL")
        if not retrieved.issuperset(rules):
            continue
        target = dict(game_id=gid, profile_id=p["id"])
        features = [k for k in FEATURES if p.get(k)]
        settings = settings_label(p.get("resolution"), p.get("preset"), features)
        if p.get("upscaling_mode"):
            settings += f" (업스케일링 {p['upscaling_mode']})"
        sample = None
        if p.get("benchmark"):
            if not fps or metric not in FPS_METRICS or request["features"]:
                continue
            samples = p["samples"].values()
            sample = min((s for s in samples if s[metric] >= fps), key=lambda s: s[metric], default=None)
            if not sample:
                if (p["resolution"] == (request["resolution"] or [1920, 1080])
                        and p["preset"] == (request["preset"] or "ultra")):
                    limit = dict(settings=settings, sample=max(samples, key=lambda s: s[metric]), rule_id=rid)
                continue
            target.update(fps=fps, fps_metric=metric)
            label = library.target_label(target)
        else:
            label = library.label(p["id"])
            if settings:
                label += " · " + settings
            if p.get("fps"):
                label += f" · {FPS_METRICS.get(p.get('fps_metric'), '목표')} {p['fps']:g} FPS"
        choices.append(dict(target=target, label=label, rule_ids=rules, sample=sample))
    # Give the agent stable, numbered comparisons. It chooses which to explain.
    def relevance(item):
        p = library.profiles[item["target"]["profile_id"]]
        return (bool(item["sample"]), all(p.get(k) for k in request["features"]),
                bool(request["resolution"] and request["resolution"] == p.get("resolution")),
                bool(request["preset"] and request["preset"] == p.get("preset")),
                not any(p.get(k) and k not in request["features"] for k in FEATURES),
                p["level"] != "minimum", -abs(fps - p["fps"]) if fps and p.get("fps") else -10000,
                p["level"] in ("high", "competitive"), (p.get("resolution") or [0])[0])
    return sorted(choices, key=relevance, reverse=True), limit


def comparison_reply(market, goal, options, limit, choice):
    """Render only retrieved facts. Model output can change the order, never values."""
    request = goal["pending_profile"]
    library = market.games
    title = requested_label(library, request)
    lines = []
    metric = request["fps_metric"]
    speed = "느린 장면의 속도(하위 1%)" if metric == "percentile_1" else "평균 속도"
    if limit:
        sample = limit["sample"]
        lines.append(f"{library.name(request['game_id'])} {limit['settings']} 실측 자료에서 {speed}는 "
                     f"{sample['gpu']}의 {sample[metric]:g} FPS가 가장 높았어요. 목표는 {request['fps']} FPS예요.")
    selected = options[choice - 1]
    p = library.profiles[selected["target"]["profile_id"]]
    if sample := selected["sample"]:
        settings = settings_label(p["resolution"], p["preset"], [])
        if not limit:
            lines.append(f"‘{title}’에 딱 맞는 실측은 없어요.")
        lines.append(f"{settings}에서 {sample['gpu']}로 측정한 {speed}는 {sample[metric]:g} FPS였어요. "
                     "실제 속도는 시험용 PC와 다를 수 있어요.")
    else:
        lines.append(f"‘{selected['label']}’ 기준으로 부품을 비교할 수 있어요.")
        if not limit:
            if metric == "percentile_1":
                lines.append(f"느린 장면에서도 {request['fps']} FPS가 나오는지는 이 자료로 확인하기 어려워요.")
            elif request["fps"] and not metric:
                lines.append(f"평균이나 하위 1%만으로는 항상 {request['fps']} FPS 이상 나오는지 알 수 없어요.")
            else:
                lines.append(f"‘{title}’ 조건을 충족하는지는 확인하기 어려워요.")
        if p.get("ram_gb"):
            ram = market.catalog["ram"].get(goal["owned_inventory"].get("ram"), {}).get("total_gb")
            report = goal.get("reported_inventory", {}).get("ram", "")
            if ram is None and (match := re.fullmatch(r"(?:램|메모리|RAM)?\s*(\d{1,4})\s*(?:GB|기가)\s*(?:램|메모리|RAM)?", report, re.I)):
                ram = int(match[1])
            if type(ram) in (int, float) and ram < p["ram_gb"]:
                lines.append(f"이 기준의 메모리는 {p['ram_gb']:g}GB라서 말씀하신 {ram:g}GB보다 "
                             f"{p['ram_gb'] - ram:g}GB 더 필요해요.")
            elif p.get("gpu"):
                lines.append(f"이 기준의 그래픽카드 예시는 {p['gpu'][0]}, 메모리는 {p['ram_gb']:g}GB예요.")
    lines.append("이 기준으로 비교해 볼까요?")
    ordered = [selected, *[item for item in options if item is not selected]]
    refs = list(dict.fromkeys(rid for item in ordered for rid in item["rule_ids"]))
    if limit:
        refs.append(limit["rule_id"])
    return dict(status="NEEDS_INFO", needs="profile", message=" ".join(lines),
                requested_profile=title, profile_choices=ordered, profile_evidence=market.evidence(refs),
                profile_limit=limit)
