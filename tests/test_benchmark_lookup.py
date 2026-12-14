"""Offline lookup checks; fixture values are not production benchmarks."""
import unittest
from types import SimpleNamespace
from rescue_benchmark_lookup import lookup_label

def keys(label, kind):
    return {label.lower().replace(" ", "")}

class LabelBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.library = SimpleNamespace(
            profiles={"game.recommended": {"level": "recommended"}},
            gpu_bands={"sample100": 600, "sample1004gb": 400, "sample200": 900},
            gpu_source=dict(title="GPU fixture", url="https://example.com/gpu", location="table"),
            gpu_references=lambda p: [("Reference 100", 500, 4)],
            cpu_scores={"samplecpu": dict(model="Sample CPU", score=1200, url="https://example.com/cpu")},
            cpu_source=dict(title="CPU fixture", location="table"),
            cpu_references=lambda p: [("Reference CPU", dict(score=1000))],
        )
    def test_gpu_without_catalog(self):
        row = lookup_label(self.library, "gpu", "Sample 200", keys, "game.recommended")
        self.assertIn("900점", row["text"])
        self.assertIn("이상의 성능", row["text"])
    def test_bare_variant_uses_full_range(self):
        row = lookup_label(self.library, "gpu", "Sample 100", keys)
        self.assertIn("400~600점", row["text"])
        self.assertIn("400점", lookup_label(self.library, "gpu", "Sample 100 4GB", keys)["text"])
    def test_unknown_and_mobile_not_substituted(self):
        for label in ("Sample 100 Mobile", "Sample 100 8GB", "Sample 1000", ""):
            self.assertIsNone(lookup_label(self.library, "gpu", label, keys))
    def test_cpu_without_catalog(self):
        row = lookup_label(self.library, "cpu", "Sample CPU", keys, "game.recommended")
        self.assertIn("1,200", row["text"])
        self.assertIn("이상의 성능", row["text"])
    def test_no_game_comparison_without_profile(self):
        row = lookup_label(self.library, "gpu", "Sample 200", keys)
        self.assertNotIn("Reference 100", row["text"])
