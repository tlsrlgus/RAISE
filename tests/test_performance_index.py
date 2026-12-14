import csv
import unittest
from collections import Counter
from pathlib import Path
from rescue_games import anchor_keys,GameLibrary

ROOT=Path(__file__).resolve().parents[1]
class PerformanceIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.lib=GameLibrary(ROOT)
    def test_coverage(self):
        self.assertGreaterEqual(len(self.lib.cpu_scores),4500)
        self.assertGreaterEqual(len(self.lib.gpu_bands),1800)
        for kind,filename,col,data in (("cpu","cpus.csv","model",self.lib.cpu_scores),("gpu","gpus.csv","gpu_chip",self.lib.gpu_bands)):
            with (ROOT/"data"/filename).open(encoding="utf-8-sig") as f:
                missing=[r[col] for r in csv.DictReader(f) if next(iter(anchor_keys(r[col],kind))) not in data]
            self.assertFalse(missing,missing)
    def test_gpu_order(self):
        for low,high in (("GTX 1050","GTX 1060"),("GTX 1060","RTX 3060"),("RTX 3060","RTX 4060"),("RTX 4060","RTX 4090"),("RX 580","RX 6600"),("RX 6600","RX 7800 XT"),("GTX 1060 3GB","GTX 1060 6GB"),("RX 9060","RX 9060 XT"),("RX 9070 GRE","RX 9070"),("RTX 5090 D","RTX 5090")):
            self.assertLess(self.lib.gpu_bands[next(iter(anchor_keys(low,"gpu")))],self.lib.gpu_bands[next(iter(anchor_keys(high,"gpu")))])
    def test_cpu_order(self):
        for low,high in (("Intel Core i5-2400","Intel Core i7-8700"),("Intel Core i7-8700","Intel Core i5-12400F"),("AMD Ryzen 3 1200","AMD Ryzen 5 5600"),("Intel Core i5-12400F","Intel Core Ultra 7 270K Plus"),("Intel Core Ultra 7 265K","Intel Core Ultra 7 270K Plus"),("Intel Core Ultra 7 270K Plus","Intel Core Ultra 9 285K")):
            a=self.lib.cpu_scores[next(iter(anchor_keys(low,"cpu")))]
            b=self.lib.cpu_scores[next(iter(anchor_keys(high,"cpu")))]
            self.assertLess(a["single"],b["single"])
            self.assertLess(a["multi"],b["multi"])
    def test_readonly_lookup(self):
        from rescue_benchmark_lookup import lookup_label
        row=lookup_label(self.lib,"gpu","GTX 1060",anchor_keys)
        self.assertIn("100점",row["text"])
        self.assertIsNone(lookup_label(self.lib,"gpu","GTX 99999",anchor_keys))
