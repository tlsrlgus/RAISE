"""Convert reviewed Steam PC requirements responses to factual, local profiles.

The input directory contains per-app JSON responses extracted from Steam's store.
Unrecognized requirements remain visible via a manual-check marker.
"""
import argparse
from html.parser import HTMLParser
from html import unescape
import json
from pathlib import Path
import re

CHECKED = "2026-12-12"
KEYS = {
    "730": ("counter_strike_2", "카운터 스트라이크 2", ["글옵", "카스", "카스2", "CS2"]),
    "578080": ("pubg", "배틀그라운드", ["배그", "PUBG"]),
    "2357570": ("overwatch_2", "오버워치 2", ["옵치", "오버워치", "옵치2"]),
    "2174030": ("dark_and_darker", "다크 앤 다커", []),
    "570": ("dota_2", "도타 2", ["도타"]),
    "1599340": ("lost_ark", "로스트아크", ["로아"]),
    "216150": ("maplestory_steam", "메이플스토리 글로벌판", ["메이플 글로벌", "GMS"]),
    "582660": ("black_desert_steam", "검은사막 Steam판", ["검은사막 스팀"]),
    "1091500": ("cyberpunk_2077", "사이버펑크 2077", ["사펑", "사이버펑크", "Cyberpunk"]),
    "1174180": ("red_dead_redemption_2", "레드 데드 리뎀션 2", ["레데리", "레데리2", "RDR2"]),
    "3240220": ("gta_v_enhanced", "GTA V Enhanced", ["그타 인핸스드", "GTA 5 Enhanced", "GTA V", "GTA", "그타"]),
    "271590": ("gta_v_legacy", "GTA V Legacy", ["그타 레거시", "GTA 5 Legacy", "GTA V", "GTA", "그타"]),
    "346110": ("ark_evolved", "ARK: Survival Evolved", ["아크 이볼브드", "ARK", "아크"]),
    "2399830": ("ark_ascended", "ARK: Survival Ascended", ["아크 어센디드", "ARK", "아크"]),
    "582010": ("monster_hunter_world", "몬스터 헌터 월드", ["몬헌 월드", "몬헌", "몬스터헌터"]),
    "1446780": ("monster_hunter_rise", "몬스터 헌터 라이즈", ["몬헌 라이즈", "몬헌", "몬스터헌터"]),
    "2246340": ("monster_hunter_wilds", "몬스터 헌터 와일즈", ["몬헌 와일즈", "몬헌", "몬스터헌터"]),
    "1623730": ("palworld", "팰월드", []),
    "1245620": ("elden_ring", "엘든 링", []),
    "236850": ("eu4", "유로파 유니버설리스 4", ["EU4"]),
    "394360": ("hoi4", "하츠 오브 아이언 4", ["HOI4", "호이4"]),
    "105600": ("terraria", "테라리아", []),
    "413150": ("stardew_valley", "스타듀 밸리", ["스타듀밸리"]),
    "1997040": ("marvel_snap", "마블 스냅", []),
    "1085660": ("destiny_2", "데스티니 2", ["데스티니 가디언즈"]),
    "1172470": ("apex_legends", "에이펙스 레전드", ["에이펙스", "Apex"]),
    "2767030": ("marvel_rivals", "마블 라이벌즈", []),
    "919640": ("steel_division_2", "스틸 디비전 2", []),
    "289070": ("civilization_6", "문명 6", ["문명6", "Civ 6"]),
    "8930": ("civilization_5", "문명 5", ["문명5", "Civ 5"]),
    "1295660": ("civilization_7", "문명 7", ["문명7", "Civ 7"]),
}

class Lines(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.fragments = []
        self.feed(content)
    def handle_starttag(self, tag, attrs):
        if tag in {"br", "li", "p", "ul"}:
            self.fragments.append("\n")
    def handle_endtag(self, tag):
        if tag in {"li", "p"}:
            self.fragments.append("\n")
    def handle_data(self, value):
        self.fragments.append(value)
    def fields(self):
        return {key.strip(" *").casefold(): value.strip() for line in "".join(self.fragments).splitlines()
                if ":" in line for key, value in [line.split(":", 1)] if value.strip()}

def quantity(value, suffix):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(GB|MB|TB)\s*" + suffix, value, re.I)
    if match:
        n, unit = match.groups()
        return float(n) * {"GB": 1, "MB": 1/1024, "TB": 1024}[unit.upper()]

def models(value):
    return [v.strip(" ;.()") for v in re.split(r"\s*(?:/|,|;|\s+or\s+|\s+또는\s+)\s*", value, flags=re.I)
            if v.strip(" ;.()") and v.casefold() not in {"equivalent", "better", "higher"}]

def parse_profile(game_id, level, body):
    fields = Lines(body).fields()
    cpu, gpu = fields.get("processor", ""), fields.get("graphics", "")
    mem, os_name = fields.get("memory", ""), fields.get("os", "")
    if not all((cpu, gpu, mem, os_name)):
        return None
    ram = quantity(mem, r"(?:RAM)?")
    if not ram:
        return None
    storage = fields.get("storage") or fields.get("hard drive") or ""
    note = fields.get("additional notes", "")
    all_text = " ".join([cpu, gpu, os_name, storage, note])
    known = {
        "ram_gb": ram,
        "storage_gb": quantity(storage, r"(?:available space|free space)?"),
        "directx": int(match[1]) if (match := re.fullmatch(r"(?:Version )?(9|10|11|12)(?:\.0c?)?", fields.get("directx", ""), re.I)) else None,
        "os_names": sorted(set(re.findall(r"Windows\s*(?:11|10|8\.1|8|7|Vista|XP)\b", os_name, re.I))),
        "arch": "x64" if re.search(r"\b(?:64[\s-]*bit|x64)\b", os_name, re.I) or "requires a 64-bit processor and operating system" in body.casefold() else None,
        "storage_type": "NVMe" if "nvme" in all_text.casefold() else "SSD" if re.search(r"\bSSD\s+(?:required|only)\b|\brequires?\s+(?:an?\s+)?SSD\b", all_text, re.I) else None,
        "fps": None,
        "resolution": None,
        "preset": None,
    }
    flags = set()
    for key, expression in {
        "그래픽 기능": r"ray\s*tracing|shader model|feature level|mesh shader|vulkan|opengl|directx\s+12\s+ultimate",
        "CPU 기능": r"\bAVX2?\b|\bSSE[\d.]*|\bthreads\b|\bcores\b",
        "실행 조건": r"secure boot|(?:\bTPM\b)|\banti.cheat\b",
        "OS 세부 버전": r"\b(?:build|version)\s*\d+|\b(?:2[012345][Hh][12]|[1-9]\d{4})\b",
        "그래픽 설정 및 시험 환경": r"\b\d{2,3}\s*fps\b|\b\d{3,4}p\b|upscal|frame generat",
    }.items():
        if re.search(expression, all_text, re.I):
            flags.add(key)
    if storage and known["storage_gb"] is None:
        flags.add("설치 여유 공간")
    if "ssd" in all_text.casefold() and known["storage_type"] is None and not re.search(r"\bSSD\s+(?:recommended|preferred)\b", all_text, re.I):
        flags.add("저장장치 유형")
    return dict(id=f"{game_id}.{level}", level=level, cpu=models(cpu), gpu=models(gpu),
                remaining_checks=sorted(flags), **known)

def collect(directory):
    games = []
    for path in sorted(directory.glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        pc = row.get("pc_requirements")
        if row.get("type") != "game" or not isinstance(pc, dict) or not row.get("platforms", {}).get("windows"):
            continue
        if row.get("release_date", {}).get("coming_soon") or re.search(r"\b(demo|playtest|beta)\b", row["name"], re.I):
            continue
        app_id = str(row["steam_appid"])
        game_id, ko, aliases = KEYS.get(app_id, ("steam_" + app_id, "", []))
        name = row["name"].replace("®", "").replace("™", "").strip()
        profiles = [p for level, body in pc.items() if level in {"minimum", "recommended"} and
                    isinstance(body, str) and (p := parse_profile(game_id, level, body))]
        if not profiles:
            continue
        games.append(dict(id=game_id, name=name, ko=ko, aliases=aliases,
                          developer=row.get("developers", []), publisher=row.get("publishers", []),
                          release=row["release_date"].get("date"), genres=[x["description"] for x in row.get("genres", [])],
                          source=dict(url="https://store.steampowered.com/app/" + app_id + "/",
                                      location="System Requirements / Windows", kind="official_store", checked=CHECKED),
                          profiles=profiles))
    return sorted(games, key=lambda g: g["id"])

def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("input", type=Path)
    args.add_argument("--output", type=Path, default=Path("data/games/steam.json"))
    config = args.parse_args()
    overlays = config.output.with_name("publishers.json")
    existing = {g["id"] for g in json.loads(overlays.read_text(encoding="utf-8"))} if overlays.exists() else set()
    games = [game for game in collect(config.input) if game["id"] not in existing]
    if not games:
        args.error("No eligible profiles")
    config.output.parent.mkdir(parents=True, exist_ok=True)
    config.output.write_text(json.dumps(games, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(len(games), "games,", sum(len(g["profiles"]) for g in games), "profiles")

if __name__ == "__main__":
    main()
