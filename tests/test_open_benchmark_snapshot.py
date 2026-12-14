import unittest
from pathlib import Path
from rescue_games import anchor_keys
from rescue_open_benchmarks import load_rankings, gpu_values

class OpenSnapshot(unittest.TestCase):
    def test_source_data(self):
        root = Path(__file__).resolve().parents[1]
        _, cpus, _, gpus, _ = load_rankings(root, anchor_keys)
        self.assertGreaterEqual(len(cpus), 300)
        self.assertGreaterEqual(len(gpus), 120)
        for a,b in (("GTX 1050","GTX 1060"),("GTX 1060","RTX 3060")):
            av = gpu_values(gpus, next(iter(anchor_keys(a,"gpu"))))
            bv = gpu_values(gpus, next(iter(anchor_keys(b,"gpu"))))
            self.assertTrue(av and bv, (a,b))
            self.assertGreater(min(bv), max(av))
        for name in ("Intel Core i7-8700", "AMD Ryzen 5 5600"):
            self.assertIn(next(iter(anchor_keys(name, "cpu"))), cpus)
