"""Report where the official profiles overlap with the virtual assembly catalog."""
from collections import Counter
import json
from time import monotonic

from rescue_agent import parse_assembly_goal
from rescue_build import AssemblyMarket, SLOTS

FINDINGS_BY_SLOT = {
    "bundle": {"CPU", "CPU 명령어"}, "cpu": {"CPU", "CPU 명령어"}, "board": set(), "cooler": set(),
    "gpu": {"GPU", "VRAM", "DirectX"}, "ram": {"RAM"},
    "storage": {"저장장치 용량", "설치 여유 공간", "저장장치 유형"}, "case": set(), "psu": set(),
}
EXECUTION_CHECKS = (" · 운영체제", " · Windows 빌드", " · TPM 2.0")


def coverage(market):
    profiles = market.games.profiles
    # Game requirements do not affect the underlying options. Use the same market for all profiles.
    base = market.options(dict(owned_inventory={}, locked_options={}, purchase_conditions={}))
    stats = Counter()
    verified, timed_out, sources = set(), set(), set()
    anchor_rows = Counter()
    for pid, profile in profiles.items():
        if profile.get("benchmark"):
            continue
        gid = profile["game_id"]
        game = market.games.games[gid]
        stats[profile["level"]] += 1
        if any(profile.get(key) for key in ("fps", "resolution", "preset")):
            stats["settings_profiles"] += 1
        sources.add(game["source"]["url"])
        if profile.get("additional_source"):
            sources.add(profile["additional_source"])
        if not game.get("legacy"):
            for kind, rows in market.profile_checks.names.items():
                anchor_rows[kind] += sum(bool(keys & market.profile_checks.accepted[pid][kind]) for keys in rows.values())
        if gid in verified:
            continue
        goal = parse_assembly_goal(dict(type="goal", game_id=gid, target_level=pid,
                                       unlimited_budget=True, top_n=1), market)
        _, rules = market.required_rules(goal)
        options = base
        if not game.get("legacy"):
            if profile.get("remaining_checks") or any(state != "PASS"
                    for key, state in market.assembly_game_checks({}, goal, rules).items()
                    if key.endswith(EXECUTION_CHECKS)):
                continue
            options = {}
            for slot in SLOTS:
                options[slot] = {ref: row for ref, row in base[slot].items() if all(state == "PASS"
                    for key, state in market.assembly_game_checks({slot: row}, goal, rules).items()
                    if key.rpartition(" · ")[2] in FINDINGS_BY_SLOT[slot])}
            if not all(options.values()):
                continue
        try:
            # Existence check only. Unconfirmed matches can still affect the actual minimum.
            result = market.optimize_builds(options, goal, rules, monotonic() + 3)
        except TimeoutError:
            timed_out.add(gid)
            continue
        if result["rows"]:
            verified.add(gid)
    return {
        "catalog_games": len(market.games.games), "games_with_verified_sample": len(verified),
        "timeouts_without_verified_sample": len(timed_out - verified), "official_source_urls": len(sources),
        "alias_keys": len(market.games.aliases), "profiles": dict(stats),
        "additional_profile_hardware_matches": dict(anchor_rows),
        "independent_comparisons": len(market.games.comparisons),
        "games_with_verified_sample_ids": sorted(verified),
    }


if __name__ == "__main__":
    print(json.dumps(coverage(AssemblyMarket()), ensure_ascii=False, indent=2))
