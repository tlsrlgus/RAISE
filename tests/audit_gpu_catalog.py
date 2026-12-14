"""Independent checks of the local desktop GPU bands and profile substitutions."""
import csv
import json
from pathlib import Path

from rescue_build import AssemblyMarket

ROOT = Path(__file__).resolve().parents[1]


def audit():
    data = ROOT / "data"
    source = json.loads((data / "gpu_performance.json").read_text(encoding="utf8"))
    bands = {name: int(key) for key, names in source["bands"].items() for name in names}
    assert len(bands) == sum(map(len, source["bands"].values()))
    with (data / "gpus.csv").open(encoding="utf-8-sig", newline="") as file:
        gpus = list(csv.DictReader(file))
    with (data / "assembly/listings.csv").open(encoding="utf-8-sig", newline="") as file:
        offers = list(csv.DictReader(file))
    market = AssemblyMarket()
    checks = market.profile_checks
    substitutions, covered, eligible = 0, set(), set()
    for pid, profile in market.games.profiles.items():
        for row in gpus:
            gpu = row["gpu_id"]
            proof = checks.gpu_comparison(pid, gpu)
            if not proof:
                continue
            assert not profile.get("benchmark") and not profile.get("fps")
            assert profile["level"] in ("minimum", "recommended")
            assert market.games.comparison_rule(market.games.rule_id(pid)) in market.rules
            chip = row["gpu_chip"]
            if chip.startswith("Arc "):
                chip = "Intel " + chip
            memory = int(row["vram_gb"])
            band = bands.get(f"{chip} {memory}GB", bands.get(chip))
            assert band is not None, (pid, chip)
            assert any(memory >= minimum and band * 1000 >= (base + 1) * 1100
                       for _, base, minimum in checks.references[pid]), (pid, gpu)
            assert checks.compare_part(pid, "gpu", gpu) == "PASS"
            substitutions += 1
            covered.add(pid)
            eligible.add(gpu)
    assert substitutions and eligible
    return dict(products=len(gpus), listings=len(offers), profiles=len(market.games.profiles),
                pairs=len(gpus)*len(market.games.profiles), benchmark_labels=len(bands),
                substitutions=substitutions, profiles_with_substitutions=len(covered),
                games_with_substitutions=len({market.games.profiles[pid]["game_id"] for pid in covered}),
                products_used_as_substitutes=len(eligible))


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
