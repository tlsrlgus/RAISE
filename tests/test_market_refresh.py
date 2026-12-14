"""Independent checks of the refreshed production market, no API required."""
import unittest
from historical_market import BundleMarket
from time import monotonic

from rescue_build import AssemblyMarket
from rescue_agent import parse_assembly_goal
from scripts.refresh_market_prices import ROOT, ADJECTIVES, NOUNS, catalog, read, refreshed


class MarketRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = read(ROOT / 'data/assembly/legacy_single_listings.csv')
        cls.current = read(ROOT / 'data/assembly/listings.csv')
        cls.market = AssemblyMarket()

    def test_identity_and_all_other_values_unchanged(self):
        self.assertEqual(len(self.current), 1000)
        ignored = {'seller', 'price_krw'}
        self.assertEqual([{k:v for k,v in r.items() if k not in ignored} for r in self.old],
                         [{k:v for k,v in r.items() if k not in ignored} for r in self.current])
        self.assertEqual(len({r['listing_id'] for r in self.current}), 1000)

    def test_nickname_and_price_format(self):
        self.assertEqual(len({r['seller'] for r in self.current}), 1000)
        for row in self.current:
            adj, noun = row['seller'].split(' ')
            self.assertIn(adj, ADJECTIVES)
            self.assertIn(noun, NOUNS)
            self.assertGreater(int(row['price_krw']), 0)
            self.assertEqual(int(row['price_krw']) % 1000, 0)

    def test_reproducible(self):
        self.assertEqual(refreshed(self.old, catalog(ROOT)), self.current)

    def test_known_gpu_price_range(self):
        for row in self.current:
            if row['kind'] != 'gpu':
                continue
            chip = self.market.catalog['gpu'][row['product_id']]['gpu_chip']
            if chip == 'GeForce RTX 3070':
                self.assertTrue(300000 <= int(row['price_krw']) <= 500000)
            elif chip == 'GeForce GTX 1660 SUPER':
                self.assertTrue(120000 <= int(row['price_krw']) <= 230000)

    def test_real_data_builds_and_independent_csv_total(self):
        prices = {r['listing_id']:int(r['price_krw']) for r in self.current}
        for game, budget in [('valorant', 300000), ('pubg', 500000), ('fortnite', 500000)]:
            with self.subTest(game=game):
                goal = parse_assembly_goal(dict(type='goal', game_id=game, budget_krw=budget), self.market)
                outcome = self.market.optimize_builds(self.market.options(goal), goal, self.market.required_rules(goal)[1], monotonic()+30)
                self.assertTrue(outcome['rows'])
                best = outcome['rows'][0]
                self.assertEqual(best['status'], 'PASS')
                self.assertEqual(sum(prices[ref] for ref in best['plan'].values()), best['total'])
                self.assertLessEqual(best['total'], budget)

    def test_legacy_mode_uses_frozen_prices(self):
        legacy = BundleMarket()
        self.assertEqual(int(legacy.offers.loc['L-G03', 'price_krw']), 220000)
        self.assertEqual(int(self.market.offers.loc['L-G03', 'price_krw']), 385000)
