"""Verified PC requirement profiles and scoped catalog comparisons."""
from collections import defaultdict
from functools import lru_cache
import csv
import json
import math
import re
import unicodedata
from urllib.parse import urlsplit

from rescue_model_families import norm

LEVEL_LABELS = {"minimum": "공식 최소", "recommended": "공식 권장", "high": "공식 고사양",
                "competitive": "공식 경쟁 플레이 권장", "rt_low": "레이트레이싱 낮음", "rt_ultra": "레이트레이싱 울트라", "overdrive": "패스트레이싱"}
LEVEL_ALIASES = {"최소": "minimum", "최소 사양": "minimum", "권장": "recommended", "권장 사양": "recommended",
                 "고사양": "high", "풀옵": "high", "에픽": "high"}
FPS_METRICS = {"average": "평균", "percentile_1": "하위 프레임(1% 기준)"}
RESOLUTION_LABELS = {(1920, 1080): "FHD", (2560, 1440): "QHD", (3840, 2160): "4K"}
BENCHMARK_DEPS = {"실측 비교 CPU": ("cpu",), "실측 비교 GPU": ("gpu",), "실측 비교 메모리": ("ram",)}
PART_DEPS = {"CPU": ("cpu",), "GPU": ("gpu",), "RAM": ("ram",), "VRAM": ("gpu",),
             "저장장치 용량": ("storage",), "저장장치 유형": ("storage",),
             "DirectX": ("gpu",), "CPU 명령어": ("cpu",)}


# Only these documented runtime conditions are deferred. Unknown hardware
# requirements, including newly added ones, still block the hardware verdict.
RUNTIME_CHECKS = frozenset({
    "설치 여유 공간", "현재 설치 여유 공간 확인", "OS 세부 버전", "실행 조건",
    "DirectX Feature Level 11_0", "Shader Model 3.0", "Shader Model 5.0",
    "그래픽 설정 및 시험 환경", "그래픽 기능",
})


def hardware_requirements(profile):
    return set(profile.get("remaining_checks", ())) - RUNTIME_CHECKS


def display_fold(value):
    return re.sub(r"[\u00C0-\u024F]", lambda m: unicodedata.normalize("NFD", m[0])[0], value)

KOREAN_END = r"(?=$|[^0-9a-z가-힣]|(?:으로|라고|이랑|하고|에서|까지|만|이|가|도|랑|은|는|을|를|과|와|용으로|용|로|에)(?=$|[^0-9a-z가-힣]))"


def threshold(value, required):
    if type(value) not in (float, int):
        return "UNKNOWN"
    return "PASS" if value >= required else "FAIL"


def equality(value, allowed):
    return "UNKNOWN" if value in (None, "", "unknown") else "PASS" if value in allowed else "FAIL"


def anchor_keys(value, kind):
    text = re.sub(r"\([^)]*(?:가상|GHz)[^)]*\)", "", value, flags=re.I)
    text = re.sub(r"\s+(?:or\s+)?(?:better|higher|equivalent|이상)\s*$", "", text, flags=re.I)
    text = re.sub(r"\s+\d+(?:\.\d+)?\s*GHz\s*$", "", text, flags=re.I)
    if kind == "gpu":
        text = re.sub(r"(?<=GB)\s+VRAM(?=\s*\)?\s*$)", "", text, flags=re.I)
    key = norm(text)
    if kind == "cpu":
        return {re.sub(r"^(?:intel)?core|^amd|^intel", "", key)}
    key = re.sub(r"^(?:nvidia|amd|intel)", "", key)
    return {re.sub(r"^(?:geforce|radeon)(?=[a-z0-9])", "", key)}


def requirement_keys(value, kind):
    # Some publisher rows retain a pipe or a full-width slash between
    # alternative models. Split only plain lists of model identifiers.
    # Keep conditional clauses (VR, extra ISA requirements, etc.) intact.
    models = re.split(r"[|／]", value)
    if len(models) > 1 and all(
        re.fullmatch(r"[A-Za-z0-9®™ .+@()_-]+", part)
        and re.match(r"\s*(?:Intel|AMD|NVIDIA|ATI|Core|Ryzen|FX|GeForce|Radeon|GT|RTX|RX|HD|Arc|i[3579])",
                     part, re.I)
        and re.search(r"[0-9]", part)
        and not re.search(r"\b(?:VR|RT|AVX\w*|required|with|only|support)\b", part, re.I)
        for part in models
    ):
        return set().union(*(anchor_keys(part, kind) for part in models))
    return anchor_keys(value, kind)


def hardware_names(kind, row):
    if kind == "cpu":
        return anchor_keys(row.get("model", ""), kind)
    chip = row.get("gpu_chip", "")
    base = anchor_keys(chip, kind) | anchor_keys(row.get("sku", ""), kind)
    if type(row.get("vram_gb")) is int:
        base |= {key + str(row["vram_gb"]) + "gb" for key in base if key}
    return base


class GameLibrary:
    def __init__(self, root):
        self.games = {}
        self.profiles = {}
        self.aliases = defaultdict(set)
        performance_path = root / "data/gpu_performance.json"
        self.gpu_source = json.loads(performance_path.read_text(encoding="utf-8")) if performance_path.exists() else {}
        if self.gpu_source and (not self.gpu_source.get("checked_date") or not self.gpu_source.get("location")
                                or urlsplit(self.gpu_source.get("url", "")).hostname != "www.videocardbenchmark.net"):
            raise ValueError("Invalid GPU performance evidence")
        self.gpu_history = self.gpu_source.pop("historical_models", {})
        self.gpu_bands = {}
        for band, names in self.gpu_source.pop("bands", {}).items():
            if not band.isdecimal() or not isinstance(names, list):
                raise ValueError("Invalid GPU benchmark band")
            for name in names:
                key, = anchor_keys(name, "gpu")
                if not key or key in self.gpu_bands:
                    raise ValueError("Invalid or duplicate GPU benchmark model")
                self.gpu_bands[key] = int(band)
        cpu_path = root / "data/cpu_performance.json"
        local_cpu_path = root / "data/cpu_performance.local.json"
        self.cpu_source = json.loads(cpu_path.read_text(encoding="utf-8")) if cpu_path.exists() else {}
        if self.cpu_source and (not self.cpu_source.get("checked_date") or not self.cpu_source.get("location")
                                or urlsplit(self.cpu_source.get("url", "")).hostname != "www.cpubenchmark.net"):
            raise ValueError("Invalid CPU performance evidence")
        self.cpu_scores = {}
        for row in self.cpu_source.pop("records", []):
            key, = anchor_keys(row["model"], "cpu")
            if (not key or key in self.cpu_scores or not row.get("snapshot")
                    or urlsplit(row.get("url", "")).hostname != "www.cpubenchmark.net"
                    or any(type(row.get(k)) is not int or row[k] <= 0 for k in ("single", "multi"))):
                raise ValueError("Invalid CPU benchmark sample")
            self.cpu_scores[key] = row
        if local_cpu_path.exists():
            local = json.loads(local_cpu_path.read_text(encoding="utf-8"))
            for row in local.get("records", []):
                key, = anchor_keys(row["model"], "cpu")
                if (not key or not row.get("snapshot")
                        or urlsplit(row.get("url", "")).hostname != "www.cpubenchmark.net"
                        or any(type(row.get(k)) is not int or row[k] <= 0 for k in ("single", "multi"))):
                    raise ValueError("Invalid local CPU benchmark sample")
                if key not in self.cpu_scores or row["snapshot"] >= self.cpu_scores[key]["snapshot"]:
                    self.cpu_scores[key] = row
        # Unique aliases for old AMD naming; never replace an explicit raw name.
        raw_keys = set()
        raw_path = root / "data/passmark_cpu_snapshot.csv"
        if raw_path.exists():
            with raw_path.open(encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    raw_keys.update(anchor_keys(row["model"], "cpu"))
        aliases = defaultdict(list)
        for row in self.cpu_scores.values():
            name = row["model"]
            short = re.sub(r"^(AMD FX-\d+[A-Z]?) (?:Quad|Six|Eight)-Core$", r"\1", name, flags=re.I)
            short = re.sub(r"^(AMD A(?:6|8|10)-\d+[A-Z]?) APU$", r"\1", short, flags=re.I)
            short = re.sub(r"^AMD Phenom (\d{4}) Quad-Core$", r"AMD Phenom X4 \1", short, flags=re.I)
            short = re.sub(r"^AMD Athlon 64 X2 Dual Core (\d+\+)$", r"AMD Athlon 64 X2 \1", short, flags=re.I)
            if short != name:
                key, = anchor_keys(short, "cpu")
                aliases[key].append(row)
        for key, rows in aliases.items():
            if key and len(rows) == 1 and key not in self.cpu_scores and key not in raw_keys:
                self.cpu_scores[key] = rows[0]
        advice_path = root / "data/component_performance_context.json"
        self.performance_advice = json.loads(advice_path.read_text(encoding="utf-8")) if advice_path.exists() else []
        if any(row.get("kind") not in ("ram", "storage")
               or urlsplit(row.get("url", "")).hostname != "www.techspot.com"
               or row.get("source_kind") != "independent_benchmark"
               or not all(row.get(k) for k in ("source_id", "title", "location", "checked_date", "finding", "guidance"))
               for row in self.performance_advice):
            raise ValueError("Invalid component performance context")
        comparison_path = root / "data/hardware_comparisons.json"
        self.comparisons = json.loads(comparison_path.read_text(encoding="utf-8")) if comparison_path.exists() else []
        for path in sorted((root / "data/games").glob("*.json")):
            for game in json.loads(path.read_text(encoding="utf-8")):
                self.register(game)
        self.benchmarks = defaultdict(list)
        benchmark_path = root / "data/game_benchmarks.json"
        if benchmark_path.exists():
            for study in json.loads(benchmark_path.read_text(encoding="utf-8")):
                self.register_benchmark(study)
        self.alias_index = []
        for names, ids in self._spellings().items():
            first = r"(?<![0-9a-z가-힣])"
            last = KOREAN_END if re.search(r"[가-힣]$", names) else r"(?![0-9a-z])"
            pattern = r"(?:[^\w+]|_)*".join(map(re.escape, names))
            self.alias_index.append((re.compile(first + pattern + last, re.I), ids))

    def register(self, game):
        gid = game["id"]
        if gid in self.games or not re.fullmatch(r"[a-z0-9_]+", gid) or not game["profiles"]:
            raise ValueError("Invalid game ID or profiles")
        src = game["source"]
        url = urlsplit(src["url"])
        if url.scheme != "https" or not url.hostname or not src["location"] or src["kind"] not in ("official_store", "official_publisher"):
            raise ValueError("Invalid game source")
        for profile in game["profiles"]:
            pid = profile["id"]
            if pid in self.profiles or pid != f"{gid}.{profile['level']}" or not re.fullmatch(r"[a-z0-9_.]+", pid):
                raise ValueError("Invalid profile ID")
            for field in ("ram_gb", "storage_gb", "vram_gb", "fps", "directx", "win10_build"):
                value = profile.get(field)
                if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value <= 0):
                    raise ValueError("Invalid requirement value")
            if not game.get("legacy"):
                for key in ("cpu", "gpu", "remaining_checks", "os_names"):
                    names = profile.get(key, [])
                    if not isinstance(names, list) or any(not isinstance(item, str) or not item.strip() for item in names):
                        raise ValueError("Invalid requirement alternatives")
                if any(not profile.get(key) for key in ("cpu", "gpu", "ram_gb")):
                    raise ValueError("Incomplete base requirements")
                if profile.get("storage_type") not in (None, "SSD", "NVMe"):
                    raise ValueError("Invalid storage requirement")
                size = profile.get("resolution")
                if size is not None and (not isinstance(size, list) or len(size) != 2
                                         or any(type(n) is not int or n <= 0 for n in size)):
                    raise ValueError("Invalid profile resolution")
            self.profiles[pid] = dict(profile, game_id=gid)
        self.games[gid] = game
        for name in (gid, game["name"], game["ko"], *game["aliases"]):
            if name:
                self.aliases[norm(display_fold(name))].add(gid)

    def register_benchmark(self, study):
        gid = study["game_id"]
        base = self.select(gid, "recommended")
        source = study["source"]
        if (not base or urlsplit(source["url"]).scheme != "https" or not urlsplit(source["url"]).hostname
                or source["kind"] != "independent_benchmark" or not source["location"]
                or not re.fullmatch(r"[a-z0-9_]+", study["id"]) or not study["cpu"]):
            raise ValueError("Invalid measured benchmark")
        for field in ("ram_gb", "ram_modules", "ram_speed_mts"):
            if type(study[field]) is not int or study[field] <= 0:
                raise ValueError("Invalid benchmark memory")
        for mode in study["modes"]:
            level = study["id"] + "_" + mode["id"]
            pid = f"{gid}.{level}"
            if (pid in self.profiles or not re.fullmatch(r"[a-z0-9_.]+", pid)
                    or tuple(mode["resolution"]) not in RESOLUTION_LABELS or not mode["preset"]
                    or not mode["samples"] or self.games[gid].get("legacy")):
                raise ValueError("Invalid benchmark mode")
            samples = {}
            for item in mode["samples"]:
                key = next(iter(anchor_keys(item["gpu"], "gpu")))
                if (not key or key in samples or any(type(item[m]) not in (int, float)
                        or not math.isfinite(item[m]) or item[m] <= 0 for m in FPS_METRICS)):
                    raise ValueError("Invalid benchmark sample")
                samples[key] = item
            p = dict(base, id=pid, level=level, resolution=mode["resolution"], preset=mode["preset"],
                     cpu=[study["cpu"]], gpu=[row["gpu"] for row in samples.values()],
                     ram_gb=study["ram_gb"], os_names=sorted(set(base.get("os_names", ())) | {"Windows 11"}),
                     fps=None, samples=samples, benchmark=study)
            self.profiles[pid] = p
            self.benchmarks[gid].append(p)

    def find_benchmark(self, gid, resolution, preset, fps, metric):
        matches = [p for p in self.benchmarks.get(gid, ())
                   if tuple(p["resolution"]) == resolution and p["preset"] == preset
                   and any(row[metric] >= fps for row in p["samples"].values())]
        return max(matches, key=lambda p: p["benchmark"]["source"]["checked"], default=None)

    def target_label(self, target):
        base = self.label(target["profile_id"])
        return (f"{base} {FPS_METRICS[target['fps_metric']]} {target['fps']} FPS"
                if target.get("fps") else base)

    def _spellings(self):
        return {key: frozenset(ids) for key, ids in self.aliases.items() if len(key) >= 1}

    def mention_spans(self, text):
        found = [(m.start(), m.end(), ids) for regex, ids in self.alias_index for m in regex.finditer(display_fold(text))]
        return [(start, end, ids) for start, end, ids in sorted(found, key=lambda x: (x[0], -x[1]))
                if not any(a <= start and end <= b and (a, b) != (start, end) for a, b, _ in found)]

    def mentions(self, text):
        return [ids for _, _, ids in self.mention_spans(text)]

    def resolve(self, label):
        ids = self.aliases.get(norm(display_fold(str(label))), ())
        return next(iter(ids)) if len(ids) == 1 else None

    def name(self, gid):
        game = self.games[gid]
        return game["ko"] or game["name"]

    def hints(self, text, previous=()):
        ids = set().union(*self.mentions(text), previous)
        return [{"game_id": gid, "name": self.name(gid),
                 "profiles": [self.display_profile(self.profiles[p["id"]]) for p in self.games[gid]["profiles"]]}
                for gid in sorted(ids) if gid in self.games]

    @staticmethod
    def display_profile(p):
        keys = ("id", "level", "fps", "fps_metric", "resolution", "preset", "ray_tracing", "path_tracing", "frame_generation")
        return {key: p[key] for key in keys if p.get(key) is not None}

    def select(self, gid, level=None):
        if gid not in self.games:
            return None
        if level:
            return self.profiles.get(level) if level.startswith(gid + ".") else self.profiles.get(f"{gid}.{LEVEL_ALIASES.get(level, level)}")
        return self.profiles.get(gid + ".recommended") or self.profiles.get(gid + ".minimum")

    def label(self, pid):
        p = self.profiles[pid]
        if p.get("benchmark"):
            res = RESOLUTION_LABELS[tuple(p["resolution"])]
            preset = "울트라" if p["preset"] == "ultra" else p["preset"]
            return f"{self.name(p['game_id'])} {res} {preset} 실측 비교"
        return self.name(p["game_id"]) + " " + LEVEL_LABELS.get(p["level"], p["level"])

    @staticmethod
    def rule_id(pid):
        return "RULE_PROFILE_" + pid.upper().replace(".", "__")

    def recommended_alternatives(self, profile):
        if profile["level"] != "minimum" or profile.get("fps") or profile.get("remaining_checks"):
            return None
        upper = self.select(profile["game_id"], "recommended")
        if upper and not upper.get("remaining_checks") and not upper.get("frame_generation"):
            return upper
        return None

    @staticmethod
    def comparison_rule(rid):
        return "RULE_G3D_" + rid.removeprefix("RULE_PROFILE_")

    @staticmethod
    def cpu_comparison_rule(rid):
        return "RULE_CPU_MARK_" + rid.removeprefix("RULE_PROFILE_")

    def cpu_references(self, profile):
        if (profile["level"] not in ("minimum", "recommended") or profile.get("benchmark")
                or any(profile.get(k) for k in ("fps", "frame_generation", "upscaling_mode", "ray_tracing"))
                or self.games[profile["game_id"]].get("legacy")):
            return []
        return [(label, self.cpu_scores[key]) for label in profile.get("cpu", [])
                for key in sorted(requirement_keys(label, "cpu")) if key in self.cpu_scores]

    def gpu_references(self, profile):
        # Synthetic throughput cannot substitute for a tested FPS, preset or RT result.
        if (profile["level"] not in ("minimum", "recommended") or profile.get("benchmark")
                or any(profile.get(k) for k in ("fps", "frame_generation", "upscaling_mode", "ray_tracing"))
                or self.games[profile["game_id"]].get("legacy")):
            return []
        references = []
        for label in profile["gpu"]:
            for key in sorted(requirement_keys(label, "gpu")):
                memory = key.endswith("gb")
                # Split memory only at a real chip boundary, never truncate model digits.
                candidates = [(name, int(key[len(name):-2])) for name in self.gpu_bands
                              if memory and key.startswith(name) and key[len(name):-2].isdigit()]
                chip, gb = max(candidates, key=lambda item: len(item[0]), default=(key, 0))
                band = self.gpu_bands.get(key, self.gpu_bands.get(chip))
                if band is not None:
                    references.append((label, band, max(gb, profile.get("vram_gb") or 0)))
        return references

    def index(self, tokens):
        for pid, p in self.profiles.items():
            game = self.games[p["game_id"]]
            rid = self.rule_id(pid)
            if study := p.get("benchmark"):
                srcid = "SRC_BENCHMARK_" + study["id"].upper()
                src = study["source"]
                source = dict(title=study["label"], url=src["url"], location=src["location"],
                              source_kind=src["kind"], checked_date=src["checked"])
                title = self.label(pid) + " " + pid
                summary = study["environment"] + " · " + study["limitations"]
                rule = dict(rule_id=rid, source_id=srcid, location=src["location"] + " / " + RESOLUTION_LABELS[tuple(p["resolution"])],
                            subject=title, unit="benchmark", value=summary, field="profile_id", operator="==",
                            applicability={"profile_id": pid}, review_status="source_checked")
                yield srcid, source, rid, rule, (title, summary, [rid], tokens(title + " " + summary))
                continue
            srcid = "SRC_GAME_" + p["game_id"].upper()
            src = game["source"]
            source = dict(title=game["name"] + " · Windows PC 요구 사양", url=src["url"],
                          location=src["location"], source_kind=src["kind"], checked_date=src["checked"])
            title = self.label(pid) + " " + pid
            # Legacy hardware rules stay separate. Their publisher profiles also
            # carry FPS/preset information for read-only comparisons.
            summary = (self.label(pid) if game.get("legacy") else
                       f"CPU {' / '.join(p['cpu'])}, GPU {' / '.join(p['gpu'])}, RAM {p['ram_gb']:g}GB")
            if p.get("storage_gb"):
                summary += f", 설치 공간 {p['storage_gb']:g}GB"
            if p.get("fps"):
                metric = FPS_METRICS.get(p.get("fps_metric"), "목표")
                summary += f", 공식 자료 {metric} {p['fps']} FPS"
            if p.get("resolution"):
                width, height = p["resolution"]
                summary += f", {width}×{height}"
            if p.get("preset"):
                summary += f", 프리셋 {p['preset']}"
            if p.get("frame_generation"):
                summary += ", 프레임 생성 적용"
            if p.get("upscaling_mode"):
                summary += f", 업스케일링 {p['upscaling_mode']}"
            if p.get("remaining_checks"):
                summary += ", 추가 확인 " + ", ".join(p["remaining_checks"])
            if p.get("limitations"):
                summary += ". " + p["limitations"]
            location = src["location"] + " / " + p["level"]
            if not game.get("legacy") and (upper := self.recommended_alternatives(p)):
                summary += ". 동일 게임 권장 CPU " + " / ".join(upper["cpu"]) + ", GPU " + " / ".join(upper["gpu"])
                location += " + recommended"
            rule = dict(rule_id=rid, source_id=srcid, location=location,
                        subject=title, unit="profile", value=summary, field="profile_id", operator="==",
                        applicability={"profile_id": pid}, review_status="source_checked")
            ids = [rid]
            if refs := self.gpu_references(p):
                # Retrieve the publisher and comparison rule together, preserving separate attribution.
                ids.append(self.comparison_rule(rid))
                summary += ". GPU 성능 비교 " + ", ".join(f"{name} 구간 {band}" for name, band, _ in refs)
            if cpu_refs := self.cpu_references(p):
                ids.append(self.cpu_comparison_rule(rid))
                summary += ". CPU 성능 비교 " + ", ".join(f"{label} 싱글 {row['single']:,} / CPU Mark {row['multi']:,}" for label, row in cpu_refs)
            yield srcid, source, rid, rule, (title, summary, ids, tokens(title + " " + summary))
            if p.get("additional_source"):
                related = dict(source, url=p["additional_source"], title=game["name"] + " · 보충 공식 자료")
                secondary = dict(rule, rule_id=rid + "_ADDITIONAL", source_id=srcid + "_ADDITIONAL",
                                 location="PC 요구 사양·지원 OS 안내")
                yield (secondary["source_id"], related, secondary["rule_id"], secondary,
                       (title + " 보충 공식 자료", summary, [secondary["rule_id"]], tokens(title + " " + summary)))


class ProfileChecks:
    def __init__(self, library, catalog):
        self.library = library
        self.catalog = catalog
        self.anchors = {pid: {kind: set().union(*(requirement_keys(a, kind) for a in p.get(kind, [])))
                             for kind in ("cpu", "gpu")} for pid, p in library.profiles.items()}
        self.accepted = {pid: {kind: set(values) for kind, values in kinds.items()}
                         for pid, kinds in self.anchors.items()}
        for pid, p in library.profiles.items():
            if superior := library.recommended_alternatives(p):
                for kind in ("cpu", "gpu"):
                    self.accepted[pid][kind].update(self.anchors[superior["id"]][kind])
        self.names = {kind: {pid: hardware_names(kind, row) for pid, row in catalog[kind].items()}
                      for kind in ("cpu", "gpu")}
        self.references = {pid: library.gpu_references(p) for pid, p in library.profiles.items()}
        self.cpu_reference_rows = {pid: library.cpu_references(p) for pid, p in library.profiles.items()}
        self.cpu_comparison = lru_cache(maxsize=16384)(self._cpu_comparison)
        self.gpu_comparison = lru_cache(maxsize=16384)(self._gpu_comparison)
        self.compare_part = lru_cache(maxsize=16384)(self._compare_part)

    def _cpu_comparison(self, pid, part):
        if not self.cpu_reference_rows[pid] or self.accepted[pid]["cpu"] & self.names["cpu"].get(part, set()):
            return None
        keys = self.names["cpu"].get(part, set())
        sample = next((self.library.cpu_scores[key] for key in sorted(keys) if key in self.library.cpu_scores), None)
        if sample is None:
            return None
        for label, ref in self.cpu_reference_rows[pid]:
            if all(sample[k] * 10 >= ref[k] * 11 for k in ("single", "multi")):
                return (f"{sample['model']} 싱글 {sample['single']:,} / CPU Mark {sample['multi']:,} "
                        f"({sample['snapshot']}) vs {label} 싱글 {ref['single']:,} / CPU Mark {ref['multi']:,} "
                        f"({ref['snapshot']}). 원문: {sample['url']} ; {ref['url']}")
        return None

    def _gpu_comparison(self, pid, part):
        row = self.catalog["gpu"].get(part, {})
        gb = row.get("vram_gb")
        if (not self.references[pid] or type(gb) is not int
                or self.accepted[pid]["gpu"] & self.names["gpu"].get(part, set())):
            return None
        key, = anchor_keys(row.get("gpu_chip", ""), "gpu")
        bands = self.library.gpu_bands
        variant = f"{key}{gb}gb"
        selected_key = variant if variant in bands else key
        band = bands.get(selected_key)
        if band is None:
            return None
        for label, ref, required in self.references[pid]:
            if gb >= required and band * 10 >= (ref + 1) * 11:
                history = getattr(self.library, "gpu_history", {})
                dated = history.get(selected_key, {}).get("snapshot")
                detail = f" ({dated} 보관 자료)" if dated else ""
                return f"{row['gpu_chip']} 구간 {band}{detail} / 기준 {label} 구간 {ref}"
        return None

    def gpu_label_comparison(self, pid, label):
        keys = anchor_keys(label, "gpu") - {""}
        matches = [part for part, names in self.names["gpu"].items() if keys & names]
        # A bare chip label can cover several memory variants. Do not select one for the user.
        options = {self.gpu_comparison(pid, part) for part in matches}
        return options.pop() if len(options) == 1 else None

    def label_benchmark(self, kind, label, pid=None):
        """Read-only model lookup, independent of listings and physical catalog IDs."""
        from rescue_benchmark_lookup import lookup_label
        return lookup_label(self.library, kind, label, anchor_keys, pid)

    def _compare_part(self, pid, kind, part):
        if (self.accepted[pid][kind] & self.names[kind].get(part, set())) - {""}:
            return "PASS"
        comparison = self.cpu_comparison if kind == "cpu" else self.gpu_comparison
        return "PASS" if comparison(pid, part) else "UNKNOWN"

    def compare_label(self, pid, kind, text):
        return "PASS" if (self.anchors[pid][kind] & anchor_keys(text, kind)) - {""} else "UNKNOWN"

    def benchmark_sample(self, pid, gpu_id):
        return next((row for key, row in self.library.profiles[pid]["samples"].items()
                     if key in self.names["gpu"].get(gpu_id, ())), None)

    def check(self, pid, ids, pc, *, free_gb=None, target=None, hardware_only=False):
        p = self.library.profiles[pid]
        gpu = self.catalog["gpu"].get(ids.get("gpu"), {})
        cpu = self.catalog["cpu"].get(ids.get("cpu"), {})
        ram = self.catalog["ram"].get(ids.get("ram"), {})
        disk = self.catalog["storage"].get(ids.get("storage"), {})
        checks = {"CPU": self.compare_part(pid, "cpu", ids.get("cpu")),
                  "GPU": self.compare_part(pid, "gpu", ids.get("gpu")),
                  "RAM": threshold(ram.get("total_gb"), p["ram_gb"])}
        if study := p.get("benchmark"):
            sample = self.benchmark_sample(pid, ids.get("gpu"))
            measured = sample[target["fps_metric"]] if sample else None
            # Each check concerns matching the published test reference, never the
            # predicted FPS of an untested system or GPU.
            checks["실측 비교 CPU"] = "PASS" if checks.pop("CPU") == "PASS" else "FAIL"
            checks["실측 비교 GPU"] = "PASS" if threshold(measured, target["fps"]) == "PASS" else "FAIL"
            memory = (checks.pop("RAM"), threshold(ram.get("speed_mts"), study["ram_speed_mts"]),
                      equality(ram.get("module_count"), [study["ram_modules"]]))
            checks["실측 비교 메모리"] = "FAIL" if "FAIL" in memory else "UNKNOWN" if "UNKNOWN" in memory else "PASS"
        for label, field, value in (("VRAM", "vram_gb", gpu.get("vram_gb")),
                                    ("DirectX", "directx", gpu.get("directx_major"))):
            if p.get(field):
                checks[label] = threshold(value, p[field])
        if p.get("storage_gb"):
            checks["저장장치 용량"] = threshold(disk.get("capacity_gb"), p["storage_gb"])
            if not hardware_only and checks["저장장치 용량"] != "FAIL":
                checks["설치 여유 공간"] = threshold(free_gb, p["storage_gb"])
        if p.get("storage_type"):
            allowed = {"NVMe", "SATA"} if p["storage_type"] == "SSD" else {p["storage_type"]}
            checks["저장장치 유형"] = equality(disk.get("interface"), allowed)
        if p.get("isa_any"):
            support = cpu.get("instruction_support")
            checks["CPU 명령어"] = ("UNKNOWN" if not support or support == "unknown" else
                                  "PASS" if set(p["isa_any"]) & set(support.split(",")) else "FAIL")
        if hardware_only:
            checks.update(dict.fromkeys(hardware_requirements(p), "UNKNOWN"))
            return checks
        os_name = pc.get("os")
        if p.get("os_names"):
            checks["운영체제"] = equality(os_name, p["os_names"])
            if checks["운영체제"] == "FAIL" and isinstance(os_name, str):
                # Store listings often give a Windows floor. A later Windows release
                # needs explicit support evidence rather than a fabricated failure.
                versions = {"Windows XP": 1, "Windows Vista": 2, "Windows 7": 3, "Windows 8": 4,
                            "Windows 8.1": 5, "Windows 10": 6, "Windows 11": 7}
                if versions.get(os_name, 0) > max(versions.get(name, 0) for name in p["os_names"]):
                    checks["운영체제"] = "UNKNOWN"
        else:
            checks["운영체제"] = "UNKNOWN"
        if p.get("arch") and checks["운영체제"] != "FAIL":
            checks["운영체제"] = equality(pc.get("os_arch"), [p["arch"]]) if checks["운영체제"] == "PASS" else "UNKNOWN"
        if p.get("win10_build") and os_name == "Windows 10":
            build = str(pc.get("os_build"))
            checks["Windows 빌드"] = threshold(int(build) if build.isdecimal() else None, p["win10_build"])
        if p.get("tpm_windows11") and os_name == "Windows 11":
            checks["TPM 2.0"] = equality(pc.get("tpm_version"), ["2.0"])
            if checks["TPM 2.0"] == "PASS":
                checks["TPM 2.0"] = equality(pc.get("tpm_enabled"), ["yes"])
        checks.update({key: "UNKNOWN" for key in p.get("remaining_checks", [])})
        return checks
