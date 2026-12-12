"""Deterministic augmentation checks; run with unittest discover -s tests -p test_expanded_data.py."""
import csv
import itertools
import random
import sys
import unittest
from pathlib import Path
from time import monotonic
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rescue_scale import search,relation_reader
from rescue_large_context import compact_large_catalog
from rescue_model_families import generic_support, says_model


class ModelRecognitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from rescue_build import AssemblyMarket, LEGACY_SLOTS as SLOTS
        cls.market = AssemblyMarket(legacy_bundles=True)
        cls.catalog = {k: {pid: cls.market.product_name(k, pid) for pid in cls.market.products(k)}
                       for k in SLOTS}

    def test_catalog_names_round_trip(self):
        import re
        for kind in (*self.catalog, "cpu", "board", "cooler"):
            for pid in self.market.products(kind):
                name = self.market.product_name(kind, pid)
                compact = re.sub(r"[\s./()·_-]", "", name.swapcase())
                with self.subTest(kind=kind, pid=pid):
                    self.assertTrue(says_model(name, compact))
                    expected = "unknown" if pid in ("RAM01", "RAM08") else pid
                    self.assertEqual(self.market.match_product(kind, compact), expected)

    def test_chat_retrieves_models_across_categories(self):
        from rescue_context import compact_goal
        for label, slot, pid in [
            ("라이젠-5-5600X", "bundle", "BDX0142"),
            ("ASUS-PRIME-B550M-A", "bundle", "BD02"),
            ("NoctuaNHU9S", "bundle", "BD01"),
            ("GTX-1060-3GB", "gpu", "GPUX0037"),
            ("RTX3070-Ti", "gpu", "GPUX0061"),
            ("Kingston-KVR26N19S8-8-x2", "ram", "RAM02"),
            ("KingstonSNV2S500G", "storage", "SSD03"),
            ("MSI MAG-A550BN", "psu", "PSU03"),
            ("DeepCool-CH370", "case", "AC02"),
        ]:
            with self.subTest(label=label):
                data = compact_goal(dict(task="assembly", question=label + "이 있어", part_catalog=self.catalog))
                self.assertIn(pid, data["part_catalog"][slot])
                if slot == "gpu":
                    self.assertEqual(list(data["part_catalog"][slot]), [pid])

    def test_ownership_requires_unambiguous_model(self):
        from rescue_agent import ground_assembly_goal, ownership_text
        text = "I7 8700, GTX-1060 3GB, Kingston KVR26N19S8/8 x1, MSI-MAG-A550BN, DeepCoolCH370이 있어"
        raw, labels = ground_assembly_goal({}, self.market, text, {}, ownership_text(text, True))
        self.assertEqual(raw["owned_inventory"], dict(bundle="unknown", gpu="unknown", ram="unknown",
                                                      psu="PSU03", case="AC02"))
        self.assertIn("KVR26N19S8", labels["ram"])
        question = "DeepCool-CH370 살까?"
        raw, _ = ground_assembly_goal({}, self.market, question, {}, ownership_text(question, False))
        self.assertNotIn("owned_inventory", raw)

    def test_lock_respects_model_suffix_and_slot(self):
        from rescue_agent import confirmed_change
        for quote, slot, expected in (("RTX3070 고정", "gpu", True), ("RTX-3070 Ti 고정", "gpu", False),
                                      ("RTX3070 고정", "case", False)):
            self.assertEqual(confirmed_change("locked_options", {slot: "L-G03"}, quote, quote, self.market),
                             expected)

class ScaleTests(unittest.TestCase):
    def test_intel_cpu_spelling_in_chat_and_catalog(self):
        from rescue_agent import ownership_text, says_model
        catalog = {f'BDX{i:04}': f'Intel Core i5-{10000+i}' for i in range(100)}
        catalog.update(base='Intel Core i7-8700 · H310', k='Intel Core i7-8700K · H310')
        for label in ('I7 8700', 'I7-8700', 'i78700', 'i7 - 8700', 'i7‑8700', 'i7–8700'):
            with self.subTest(label=label):
                self.assertEqual(ownership_text(label, True), label)
                self.assertTrue(says_model(label, 'Intel Core i7-8700'))
                self.assertTrue(says_model('i7-8700', label + '이 있어'))
                self.assertFalse(says_model(label, 'Intel Core i7-8700K'))
                result = compact_large_catalog(dict(task='assembly', question=label + '이 있어',
                                                     part_catalog={'bundle': catalog}))
                self.assertEqual(set(result['part_catalog']['bundle']), {'base'})
                self.assertEqual(result['question'], label + '이 있어')

    def test_exact_search_matches_brute_force(self):
        rng=random.Random(104)
        for _ in range(40):
            domains={k:list(range(5)) for k in ('a','b','c')}
            costs={(k,i):rng.randrange(0,25) for k in domains for i in domains[k]}
            table={(i,j):rng.choice(['PASS','PASS','UNKNOWN','FAIL']) for i in range(5) for j in range(5)}
            ctable={(i,j):rng.choice(['PASS','PASS','UNKNOWN','FAIL']) for i in range(5) for j in range(5)}
            def checks(sel):
                result={}
                if 'a' in sel and 'b' in sel:result['ab']=table[sel['a'],sel['b']]
                if 'b' in sel and 'c' in sel:result['bc']=ctable[sel['b'],sel['c']]
                return result
            reader=relation_reader({'ab':('a','b'),'bc':('b','c')},tuple(domains),checks,lambda k,v:v)
            res=search(domains,tuple(domains),reader,checks,lambda k,v:costs[k,v],lambda k,v:v,lambda k,v:False,50,monotonic()+10,limit=7)
            valid=[];unknown=[]
            for combo in itertools.product(*domains.values()):
                sel=dict(zip(domains,combo));price=sum(costs[k,v] for k,v in sel.items());vals=checks(sel).values()
                if price>50 or 'FAIL' in vals:continue
                (unknown if 'UNKNOWN' in vals else valid).append((price,3,combo))
            valid.sort();unknown.sort()
            self.assertEqual([r[0] for r in res['best']],valid[:7])
            self.assertEqual(res['tied_count'],sum(k[0]==valid[0][0] for k in valid) if valid else 0)
            cutoff=valid[0][0] if valid else 10**10
            self.assertEqual([r[0] for r in res['unknown'] if r[0][0]<=cutoff],[u for u in unknown if u[0]<=cutoff][:10])
            self.assertEqual(res['evaluated']+res['pruned'],125)
    def test_large_no_cartesian_materialization(self):
        domains={str(i):list(range(150)) for i in range(6)}
        reader=relation_reader({},tuple(domains),lambda _: {},lambda k,v:v)
        start=monotonic();result=search(domains,tuple(domains),reader,lambda _: {},lambda k,v:v+1,lambda k,v:v,lambda k,v:False,20,start+10)
        self.assertEqual(result['count'],150**6)
        self.assertEqual(len(result['best']),35)
        self.assertEqual(result['best'][0][0][0],6)
        self.assertEqual(result['evaluated']+result['pruned'],150**6)
        self.assertLess(monotonic()-start,10)
    def test_context_specific_models(self):
        cats={'gpu':{f'GPUX{i:04}':f'GeForce GTX {i} 6GB (가상 장착 프로필)' for i in range(1000,1150)}}
        cats['gpu']['GPUX9999']='GeForce RTX 5090 32GB (가상 장착 프로필)'
        offers={'gpu':[{'id':f'L-X{i:05}','product':p,'name':n,'price':10000} for i,(p,n) in enumerate(cats['gpu'].items())]}
        result=compact_large_catalog(dict(task='assembly',question='GTX 1060 말고 RTX5090을 고정하고 싶어',part_catalog=cats,purchase_options=offers))
        self.assertIn('GPUX1060',result['part_catalog']['gpu']);self.assertIn('GPUX9999',result['part_catalog']['gpu']);self.assertLessEqual(len(result['part_catalog']['gpu']),18)
    def test_generic_model_family(self):
        class M:pass
        m=M();m.catalog={'cpu':{'CPUX1':{'model':'Intel Core i7-8700','source_id':'SRC_EXP_SIM'}},'gpu':{'GPUX1':{'gpu_chip':'GeForce GTX 1060','source_id':'SRC_EXP_SIM'},'GPUX2':{'gpu_chip':'GeForce GTX 1060','source_id':'SRC_EXP_SIM'}}}
        m.support={('valorant','recommended',pid):'PASS' for pid in ('CPUX1','GPUX1','GPUX2')}
        self.assertEqual(generic_support(m,'cpu','i7-8700','valorant','recommended'),('PASS',True))
        self.assertEqual(generic_support(m,'gpu','GTX1060','valorant','recommended'),('PASS',True))
        self.assertEqual(generic_support(m,'gpu','RTX9999','valorant','recommended'),(None,False))

class DataTests(unittest.TestCase):
    def setUp(self):
        self.delta=(ROOT/'augmentation'/'data').exists();self.base=ROOT/'augmentation'/'data' if self.delta else ROOT/'data'
    def rows(self,name):
        with (self.base/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
    def test_counts_and_references(self):
        t={name:self.rows(name) for name in ('cpus','gpus','motherboards','ram','storage','psus','cases','used_pcs','game_hardware_support','assembly/bundles','assembly/coolers','assembly/cases','assembly/listings')}
        def by(name,key):
            rows=t[name];out={r[key]:r for r in rows};self.assertEqual(len(out),len(rows));return out
        cp=by('cpus','cpu_id');gpu=by('gpus','gpu_id');mb=by('motherboards','board_id');ram=by('ram','ram_id');ssd=by('storage','storage_id');psu=by('psus','psu_id');case=by('cases','case_id');cool=by('assembly/coolers','cooler_id');bundle=by('assembly/bundles','bundle_id');ac=by('assembly/cases','case_id');offer=by('assembly/listings','listing_id')
        if not self.delta:
            for r in self.rows('assembly/boards'):mb[r['board_id']]=r
        self.assertGreaterEqual(len(t['used_pcs']),350);self.assertGreaterEqual(len(offer),210);self.assertGreaterEqual(len(cp),70);self.assertGreaterEqual(len(gpu),120)
        self.assertEqual(len(t['game_hardware_support']),6*(len(cp)+len(gpu)))
        self.assertEqual(len({(r['game_id'],r['target_level'],r['part_type'],r['part_id']) for r in t['game_hardware_support']}),len(t['game_hardware_support']))
        for r in t['game_hardware_support']:self.assertIn(r['part_id'],cp if r['part_type']=='cpu' else gpu)
        for r in bundle.values():
            self.assertEqual(cp[r['cpu_id']]['socket'],mb[r['board_id']]['socket']);self.assertEqual(cool[r['cooler_id']]['socket'],cp[r['cpu_id']]['socket']);self.assertEqual(r['supported_bios'],r['installed_bios'])
        maps={'bundle':bundle,'cpu':cp,'board':mb,'cooler':cool,'gpu':gpu,'ram':ram,'storage':ssd,'psu':psu,'case':ac}
        for r in offer.values():self.assertIn(r['product_id'],maps[r['kind']]);self.assertIn(r['condition'],('new','used','unknown'))
        for r in ram.values():self.assertEqual(int(r['total_gb']),int(r['module_count'])*int(r['module_gb']))
        for pc in t['used_pcs']:
            if not pc['pc_id'].startswith('PCX'):continue
            c,g,b,r,s,p,k=cp[pc['cpu_id']],gpu[pc['gpu_id']],mb[pc['board_id']],ram[pc['ram_id']],ssd[pc['storage_id']],psu[pc['psu_id']],case[pc['case_id']]
            self.assertEqual(c['socket'],b['socket']);self.assertEqual(r['ddr_type'],b['supported_ddr']);self.assertLessEqual(int(r['total_gb']),int(b['max_ram_gb']));self.assertLessEqual(int(r['module_count']),int(b['ram_slots']));self.assertIn(b['form_factor'],k['supported_board_form'].split(','));self.assertEqual(p['form_factor'],k['psu_form_factor'])
            for f,h in [('length_mm','gpu_clearance_mm'),('height_mm','gpu_height_limit_mm'),('thickness_mm','gpu_thickness_limit_mm')]:self.assertLessEqual(int(g[f]),int(k[h]))
            self.assertLessEqual(int(g['required_system_w']),int(p['rated_w']));self.assertLessEqual(int(p['depth_mm']),int(k['psu_depth_limit_mm']));self.assertLessEqual(int(g['connector_6pin_count'])+int(g['connector_8pin_count']),int(p['pcie_6plus2pin_count']));self.assertLessEqual(int(g['connector_16pin_count']),int(p['pcie_16pin_count']))
            if s['interface']=='NVMe':self.assertGreaterEqual(int(b['m2_slots']),1);self.assertIn('NVMe',b['m2_interfaces'])
    def test_sources_marked_synthetic(self):
        for name in ('cpus','gpus','motherboards','ram','storage','psus','cases'):
            for r in self.rows(name):
                if 'X' in list(r.values())[0] and r['source_id']=='SRC_EXP_SIM':self.assertTrue(r['source_id'].startswith('SRC_EXP_'))
        for r in self.rows('game_hardware_support'):
            if 'X' in r['part_id']:self.assertEqual(r['basis'],'synthetic_game_class_scenario_not_benchmark')

if __name__=='__main__':unittest.main()
