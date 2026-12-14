"""Independent lookup fixture: no listings or physical catalog required."""
import unittest
from types import SimpleNamespace
from rescue_benchmark_lookup import lookup_label


def keys(label, kind):
    return {label.lower().replace(" ", "")}


class LabelBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.library = SimpleNamespace(
            profiles={"game.recommended": {"level": "recommended"}},
            gpu_bands={"sample100": 6, "sample1004gb": 4, "sample200": 9},
            gpu_source=dict(title="GPU fixture", url="https://example.com/gpu", location="table"),
            gpu_references=lambda p: [("Reference 100", 3, 4)],
            cpu_scores={"samplecpu": dict(model="Sample CPU", single=120, multi=1200,
                                          snapshot="2026-01-01", url="https://example.com/cpu")},
            cpu_source=dict(title="CPU fixture", location="table"),
            cpu_references=lambda p: [("Reference CPU", dict(single=100, multi=1000))],
        )

    def test_gpu_without_catalog(self):
        row = lookup_label(self.library, "gpu", "Sample 200", keys, "game.recommended")
        self.assertIn("9,000~9,999", row["text"])
        self.assertIn("Reference 100", row["text"])
        self.assertIn("확정하지", row["text"])
        self.assertEqual(row["source"]["rule_id"], "SRC_G3D")

    def test_bare_variant_uses_full_range(self):
        row = lookup_label(self.library, "gpu", "Sample 100", keys, "game.recommended")
        self.assertIn("4,000~6,999", row["text"])
        self.assertNotIn("Reference 100", row["text"])
        variant = lookup_label(self.library, "gpu", "Sample 100 4GB", keys)
        self.assertIn("4,000~4,999", variant["text"])

    def test_unknown_and_mobile_not_substituted(self):
        for label in ("Sample 100 Mobile", "Sample 100 8GB", "Sample 1000", ""):
            self.assertIsNone(lookup_label(self.library, "gpu", label, keys))

    def test_cpu_without_catalog(self):
        row = lookup_label(self.library, "cpu", "Sample CPU", keys, "game.recommended")
        self.assertIn("1,200", row["text"])
        self.assertIn("Reference CPU", row["text"])
        self.assertEqual(row["source"]["url"], "https://example.com/cpu")

    def test_no_game_comparison_without_profile(self):
        row = lookup_label(self.library, "gpu", "Sample 200", keys)
        self.assertNotIn("Reference 100", row["text"])
        self.assertIsNone(lookup_label(self.library, "cpu", "Other CPU", keys))


if __name__ == "__main__":
    unittest.main()
