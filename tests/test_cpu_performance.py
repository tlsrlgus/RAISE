"""CPU comparison regressions with a synthetic benchmark fixture and real snapshots."""
import unittest
from copy import copy
from rescue_build import AssemblyMarket
from rescue_games import ProfileChecks


class CpuPerformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def test_real_sample_both_metrics_and_retrieval(self):
        market = self.market
        pid = "league_of_legends.recommended"
        cpu = next(k for k, row in market.catalog["cpu"].items() if row["model"] == "AMD Ryzen 5 5600")
        self.assertEqual(market.profile_checks.compare_part(pid, "cpu", cpu), "PASS")
        self.assertIn("Ryzen 3 1200", market.profile_checks.cpu_comparison(pid, cpu))
        goal = dict(game_id="league_of_legends", game_targets=[dict(profile_id=pid)])
        _, rules = market.required_rules(goal)
        rule = market.games.cpu_comparison_rule(market.games.rule_id(pid))
        self.assertIn(rule, rules)
        hits = market.search("리그 오브 레전드 CPU 공식 권장", goal, 5)
        self.assertTrue(any(e["rule_id"] == rule for h in hits for e in h["evidence"]))
        without = {k: v for k, v in rules.items() if k != rule}
        with self.assertRaisesRegex(ValueError, "MISSING_EVIDENCE"):
            market.game_checks({}, {"cpu": cpu}, goal, without, hardware_only=True)

    def test_comparison_scope_and_margin(self):
        library = copy(self.market.games)
        library.games = {"fixture": {}}
        profile = dict(id="fixture.recommended", level="recommended", game_id="fixture",
                       cpu=["Reference 100"], gpu=[], ram_gb=8)
        library.profiles = {profile["id"]: profile}
        def score(model, single, multi):
            return dict(model=model, single=single, multi=multi, snapshot="2026-12-14",
                        url="https://www.cpubenchmark.net/compare/")
        library.cpu_scores = {"reference100": score("Reference 100", 100, 1000),
                              "sample100": score("Sample 100", 110, 1100),
                              "sample200": score("Sample 200", 109, 5000),
                              "sample300": score("Sample 300", 500, 1099)}
        catalog = dict(cpu={key: {"model": name} for key, name in (
            ("same", "Reference 100"), ("fast", "Sample 100"), ("single", "Sample 200"),
            ("multi", "Sample 300"), ("unknown", "Unlisted 900"), ("suffix", "Sample 100U"))},
            gpu={}, ram={}, storage={})
        checks = ProfileChecks(library, catalog)
        pid = profile["id"]
        for key in ("same", "fast"):
            self.assertEqual(checks.compare_part(pid, "cpu", key), "PASS")
        for key in ("single", "multi", "unknown", "suffix"):
            self.assertEqual(checks.compare_part(pid, "cpu", key), "UNKNOWN")
        for extra in (dict(fps=120), dict(benchmark={"test": True}), dict(level="competitive")):
            self.assertFalse(library.cpu_references(dict(profile, **extra)))

    def test_advice_not_required_for_hardware(self):
        market = self.market
        goal = dict(game_id="league_of_legends",
                    game_targets=[dict(profile_id="league_of_legends.recommended")])
        _, rules = market.required_rules(goal)
        for row in market.games.performance_advice:
            self.assertIn(row["source_id"], market.sources)
            self.assertFalse(any(r["source_id"] == row["source_id"] for r in rules.values()))


if __name__ == "__main__":
    unittest.main()
