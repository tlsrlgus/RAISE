"""Read-only benchmark lookup. Never establishes a purchase or physical SKU."""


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
        text = (f"{sample['model']}의 PassMark 싱글스레드 점수는 {sample['single']:,}, "
                f"CPU Mark는 {sample['multi']:,}점이에요({sample['snapshot']} 자료).")
        if profile:
            for reference, ref in library.cpu_references(profile):
                if all(sample[k] * 10 >= ref[k] * 11 for k in ("single", "multi")):
                    text += f" 두 지표가 공식 비교 모델 {reference}보다 10% 이상 높아요."
                    break
        source = dict(rule_id="SRC_CPU_MARK", title=library.cpu_source["title"],
                      url=sample["url"], location=library.cpu_source["location"])
    else:
        bands = library.gpu_bands
        # A full variant must match its own sample. A bare chip may cover several
        # capacities: report the observed range, never select a physical variant.
        sample_keys = [key] if key in bands else []
        if not key.endswith("gb"):
            sample_keys.extend(name for name in bands
                               if name.startswith(key) and name.endswith("gb")
                               and name[len(key):-2].isdigit())
        samples = [bands[name] for name in sample_keys]
        if not samples:
            return None
        low, high = min(samples), max(samples)
        text = (f"{label}의 PassMark G3D Mark는 등록된 모델 자료 기준 "
                f"{low * 1000:,}~{(high + 1) * 1000 - 1:,}점 구간이에요.")
        history = getattr(library, "gpu_history", {})
        dates = sorted({history[name]["snapshot"] for name in sample_keys if name in history})
        if dates:
            text += " 일부 또는 전체 점수는 " + ", ".join(dates) + " 보관 자료예요."
        if low != high:
            text += " 용량 등 변형별 점수가 달라 범위로 표시했어요."
        if profile:
            for reference, band, _ in library.gpu_references(profile):
                if low * 10 >= (band + 1) * 11:
                    text += f" 등록된 점수 구간은 공식 비교 모델 {reference}보다 높아요."
                    break
        source = dict(rule_id="SRC_G3D", title=library.gpu_source["title"],
                      url=library.gpu_source["url"], location=library.gpu_source["location"])
    text += " 종합 성능 참고 자료이며 실제 FPS, 메모리·장착·전원 조건이나 구매 가능 여부를 확정하지 않아요."
    return dict(text=text, source=source)
