"""Read-only exact-model retrieval of open benchmark evidence."""
from rescue_open_benchmarks import gpu_values


def lookup_label(library, kind, label, keys_for, profile_id=None):
    if kind not in ("cpu", "gpu") or not isinstance(label, str) or not label.strip():
        return None
    keys = keys_for(label, kind) - {""}
    if len(keys) != 1:
        return None
    key = next(iter(keys))
    profile = library.profiles.get(profile_id)
    if kind == "cpu":
        sample = library.cpu_scores.get(key)
        if not sample:
            return None
        score = sample["score"]
        text = f"{sample['model']}의 Blender 렌더링 점수는 {score:,}점이에요."
        refs = [(name, row["score"]) for name, row in library.cpu_references(profile)] if profile else []
        source = dict(rule_id="SRC_CPU_MARK", title=library.cpu_source["title"],
                      url=sample["url"], location=library.cpu_source["location"])
    else:
        values = gpu_values(library.gpu_bands, key)
        if not values:
            return None
        score = min(values)
        upper = max(values)
        shown = f"{score:,}점" if score == upper else f"{score:,}~{upper:,}점"
        text = f"{label}의 Blender 렌더링 점수는 {shown}이에요."
        refs = [(name, ref) for name, ref, _ in library.gpu_references(profile)] if profile else []
        source = dict(rule_id="SRC_G3D", title=library.gpu_source["title"],
                      url=library.gpu_source["url"], location=library.gpu_source["location"])
    if refs:
        label_ref, ref = min(refs, key=lambda r: r[1])
        if score >= ref:
            text += f" 공식 비교 모델 {label_ref}({ref:,}점) 이상의 성능으로 판단돼요."
        else:
            text += f" 공식 비교 모델 {label_ref}({ref:,}점)보다 점수가 낮아요."
    text += " 출처: Blender Open Data (CC0, 렌더링 지표)."
    return dict(text=text, source=source)
