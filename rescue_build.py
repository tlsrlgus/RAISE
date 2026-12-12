"""Assembly market using the existing product catalog, RAG and hardware checks."""
from itertools import product
from rescue_scale import assembly_optimize
from rescue_model_families import norm, says_model
from time import monotonic
import json
import re

import numpy as np
import pandas as pd

from rescue_market import LABELS, Market, ROOT, judge, missing, verdict, words

SLOTS = ("bundle", "gpu", "ram", "storage", "psu", "case")
SLOT_LABELS = {**LABELS, "bundle": "CPU·보드·쿨러 묶음"}
CONDITIONS = ("new", "used")
PLATFORMS = ("당근마켓", "번개장터", "중고나라")
ASSEMBLY_RULES = ("RULE_ASM_BIOS", "RULE_ASM_COOLER", "RULE_ASM_OS_SCENARIO")
CASE_FIELDS = {"gpu_clearance_mm", "gpu_height_limit_mm", "gpu_thickness_limit_mm",
               "psu_depth_limit_mm", "sata_25_bays", "cooler_height_limit_mm"}
# Each partial inspection evaluates only relations represented in the requested parts.
RELATIONS = {
    "CPU 소켓": {"bundle"}, "묶음 BIOS": {"bundle"}, "쿨러 소켓": {"bundle"}, "쿨러 냉각 적합성": {"bundle"},
    "쿨러 높이": {"bundle", "case"}, "RAM 규격": {"bundle", "ram"}, "RAM 슬롯": {"bundle", "ram"},
    "RAM 용량 한도": {"bundle", "ram"}, "메인보드 장착": {"bundle", "case"},
    "GPU 길이": {"gpu", "case"}, "GPU 높이": {"gpu", "case"}, "GPU 두께": {"gpu", "case"},
    "파워 규격": {"psu", "case"}, "파워 깊이": {"psu", "case"}, "파워 정격 출력": {"gpu", "psu"},
    "GPU 전원 커넥터": {"gpu", "psu"}, "CPU 보조 전원": {"bundle", "psu"},
    "NVMe 장착": {"bundle", "storage"}, "SATA 포트": {"bundle", "storage"},
    "SATA 전원": {"psu", "storage"}, "SATA 베이": {"case", "storage"},
}


def read_options(path, key, dtype=None):
    frame = pd.read_csv(path, keep_default_na=False, dtype=dtype).set_index(key)
    if not frame.index.is_unique or "" in frame.index:
        raise ValueError(f"Invalid IDs in {path.name}")
    return frame


def normalized(name):
    return re.sub(r"[\W_]+", "", name.casefold())


class AssemblyMarket(Market):
    workflow = "assembly"

    def __init__(self, root=ROOT):
        super().__init__(root)
        data = root / "data/assembly"
        for kind, filename in (("board", "boards"), ("case", "cases"), ("cooler", "coolers")):
            extra = read_options(data / (filename + ".csv"), kind + "_id").to_dict("index")
            if self.catalog.get(kind, {}).keys() & extra.keys():
                raise ValueError("Duplicate assembly product IDs")
            self.catalog.setdefault(kind, {}).update(extra)
        self.bundles = read_options(data / "bundles.csv", "bundle_id",
                                    {"installed_bios": str, "supported_bios": str}).to_dict("index")
        self.offers = read_options(data / "listings.csv", "listing_id", {"price_krw": str})
        added_sources = read_options(data / "sources.csv", "source_id").to_dict("index")
        if self.sources.keys() & added_sources.keys():
            raise ValueError("Duplicate assembly source IDs")
        self.sources.update(added_sources)
        config = json.loads((root / "knowledge/assembly_rules.json").read_text(encoding="utf-8"))
        self.version = config["dataset_version"]
        for rule in config["rules"]:
            if rule["review_status"] == "source_checked":
                self.rules[rule["rule_id"]] = rule
        self.chunks = [(title, contents, [rid for rid in ids if rid != "RULE_HW_CPU_BOOT"], index)
                       for title, contents, ids, index in self.chunks]
        title = "묶음 CPU BIOS 쿨러 냉각 케이스 운영체제 조립"
        doc = (root / "docs/hardware_compatibility.md").read_text(encoding="utf-8")
        passage = doc.split("## 조립 묶음과 쿨러\n", 1)[1].split("\n## ", 1)[0].strip()
        self.chunks.append((title, passage[:480], list(ASSEMBLY_RULES), words(title + " " + passage)))
        self._audit_assembly()
        self._model_index = {}
        self._exact_names = {}
        for kind in (*SLOTS, "cpu", "board", "cooler"):
            index, names = {}, set()
            for pid in self.products(kind):
                for alias in self.product_aliases(kind, pid):
                    index.setdefault(norm(alias), set()).add(pid)
                for alias in (pid, self.product_name(kind, pid)):
                    names.add(norm(alias))
            self._model_index[kind] = index
            self._exact_names[kind] = names

    def _audit_assembly(self):
        for key, bundle in self.bundles.items():
            if any(bundle[kind + "_id"] not in self.catalog[kind] for kind in ("cpu", "board", "cooler")):
                raise ValueError(f"Invalid bundle reference {key}")
            if (bundle["installed_bios"] != bundle["supported_bios"] or not bundle["installed_bios"]
                    or len({self.catalog[k][bundle[k + "_id"]]["socket"] for k in ("cpu", "board", "cooler")}) != 1):
                raise ValueError(f"Unverified purchase bundle {key}")
            if any(bundle[name] not in self.sources for name in ("bios_source_id", "cooling_source_id", "scenario_source_id")):
                raise ValueError(f"Invalid bundle evidence {key}")
        for key, row in self.offers.iterrows():
            kind = row["kind"]
            if kind not in SLOTS or row["product_id"] not in self.products(kind):
                raise ValueError(f"Invalid listing reference {key}")
            price = row["price_krw"]
            if (price != "unknown" and (not price.isascii() or not price.isdecimal() or int(price) > 1_000_000_000)
                    or row["condition"] not in (*CONDITIONS, "unknown")
                    or row["availability"] not in ("available", "sold_out", "unknown")
                    or not isinstance(row["seller"], str) or not row["seller"].strip()
                    or row["platform"] not in PLATFORMS
                    or row["source_id"] not in self.sources):
                raise ValueError(f"Invalid listing data {key}")
        for kind in ("case", "cooler"):
            for item in self.products(kind).values():
                fields = CASE_FIELDS if kind == "case" else {"height_mm"}
                for key in fields:
                    value = item.get(key, "unknown")
                    if not missing(value) and (isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value <= 0):
                        raise ValueError(f"Invalid dimensional data {key}")
                if item["source_id"] not in self.sources:
                    raise ValueError("Unregistered product evidence")
        if set(ASSEMBLY_RULES) - self.rules.keys() or any(self.rules[k]["source_id"] not in self.sources for k in ASSEMBLY_RULES):
            raise ValueError("Unregistered assembly rules")

    def required_rules(self, goal):
        ids, rules = super().required_rules(goal)
        if goal.get("pending_profile"):
            return ids, rules
        ids = [key for key in ids if key != "RULE_HW_CPU_BOOT"]
        ids.extend(ASSEMBLY_RULES)
        rules.pop("RULE_HW_CPU_BOOT", None)
        rules.update({key: self.rules[key] for key in ASSEMBLY_RULES})
        return ids, rules

    def products(self, kind):
        if kind == "bundle":
            return self.bundles
        if kind == "case":
            return {key: item for key, item in self.catalog[kind].items() if "cooler_height_limit_mm" in item}
        if kind == "psu":
            return {key: item for key, item in self.catalog[kind].items() if item["spec_kind"] == "manufacturer_spec" or (item.get("source_id") == "SRC_EXP_SIM" and item.get("upgrade_available") == "yes")}
        return self.catalog[kind]

    def product_name(self, kind, pid):
        if kind == "bundle":
            bundle = self.bundles.get(pid, {})
            if bundle:
                return " · ".join(self.model(k, bundle[k + "_id"]) for k in ("cpu", "board", "cooler"))
            return "보유 묶음 모델 미확인"
        return self.model(kind, pid)

    def product_aliases(self, kind, pid):
        row = self.bundles[pid] if kind == "bundle" else self.catalog[kind][pid]
        name = self.product_name(kind, pid)
        chip = row.get("gpu_chip", "")
        aliases = {pid, name, row.get("sku", ""), chip,
                   chip.removeprefix("GeForce ").removeprefix("Radeon ")}
        if kind == "cpu":
            aliases.add(name.removeprefix("Intel Core ").removeprefix("AMD "))
        if kind == "cooler":
            aliases.add(name.split(" (")[0])
        return {alias for alias in aliases if alias and alias != "unknown"}

    def match_product(self, kind, value):
        matches = self._model_index[kind].get(norm(value), set())
        return next(iter(matches)) if len(matches) == 1 else "unknown"

    def mentioned_products(self, text):
        """A single full name or ID must resolve uniquely to confirm ownership."""
        compact = norm(text)
        for kind in SLOTS:
            hits = [key for key in self._exact_names[kind] if key in compact and says_model(key, text)]
            if not hits:
                continue
            ids = set().union(*(self._model_index[kind][key] for key in hits))
            pid = next(iter(ids)) if len(ids) == 1 else "unknown"
            label = self.product_name(kind, min(ids)) if len(hits) == 1 else ""
            yield kind, pid, label

    def offer_menu(self):
        return {kind: [dict(id=key, product=pd_id, name=self.product_name(kind, pd_id),
                            price=row["price_krw"], condition=row["condition"], platform=row["platform"])
                       for key, row in self.offers.loc[
                           self.offers.kind.eq(kind) & ~self.offers.availability.eq("sold_out")].iterrows()
                       for pd_id in [row["product_id"]]] for kind in SLOTS}

    def options(self, goal):
        options = {}
        owned = goal["owned_inventory"]
        locks = goal["locked_options"]
        conditions = goal["purchase_conditions"]
        # The join is keyed by sale unit and product identity, never by a marketing label.
        catalog_keys = pd.DataFrame([(kind, pid) for kind in SLOTS for pid in self.products(kind)],
                                    columns=["kind", "product_id"])
        rows = self.offers.reset_index().merge(catalog_keys, on=["kind", "product_id"], validate="many_to_one")
        rows = rows.loc[~rows.availability.eq("sold_out")]
        for kind in SLOTS:
            part_rows = rows.loc[rows.kind.eq(kind)]
            allowed = conditions.get(kind)
            if allowed is not None:
                part_rows = part_rows.loc[part_rows.condition.isin([*allowed, "unknown"])]
            group = {}
            for row in part_rows.to_dict("records"):
                price = None if row["price_krw"] == "unknown" else int(row["price_krw"])
                group[row["listing_id"]] = dict(ref=row["listing_id"], product=row["product_id"],
                                                price=price, condition=row["condition"], platform=row["platform"],
                                                seller=row["seller"], availability=row["availability"], source=row["source_id"], owned=False)
            if kind in owned:
                ref = "OWN-" + kind.upper()
                group[ref] = dict(ref=ref, product=owned[kind], price=0, condition="owned",
                                  availability="available", source="ASM_SIM", owned=True)
            if kind in locks:
                ref = locks[kind]
                group = {ref: group[ref]} if ref in group else {}
            options[kind] = dict(sorted(group.items()))
        return options

    def inspection_selection(self, goal):
        selection = {}
        full_options = self.options({**goal, "locked_options": {}, "purchase_conditions": {}})
        for kind, ref in goal["compatibility_plan"].items():
            if ref in full_options[kind]:
                selection[kind] = full_options[kind][ref]
            elif ref in self.products(kind):
                selection[kind] = dict(ref=ref, product=ref, price=None, condition="reference",
                                       availability="available", source=None, owned=False)
            else:
                selection[kind] = dict(ref=ref, product="unknown", price=None, condition="reference",
                                       availability="unknown", source=None, owned=False)
        return selection

    def build_context(self, selection, goal, rules):
        bundle = self.bundles.get(selection.get("bundle", {}).get("product"), {})
        runtime = goal.get("runtime_profile")
        if runtime is None:
            runtime = rules["RULE_ASM_OS_SCENARIO"]["value"]
        pc = {key: runtime.get(key, "unknown") for key in
              ("os", "os_build", "os_arch", "tpm_enabled", "tpm_version", "secure_boot")}
        pc["availability"] = "available"
        drive = selection.get("storage", {})
        capacity = self.catalog["storage"].get(drive.get("product"), {}).get("capacity_gb")
        if goal.get("game_targets") and drive and not drive["owned"] and type(capacity) is int:
            # Conservative space budget for the demo's single freshly installed system drive.
            pc["scenario_free_gb"] = max(0, capacity * 9 // 10 - 64)
        ids = {kind: selection.get(kind, {}).get("product", "unknown") for kind in SLOTS if kind != "bundle"}
        ids.update({kind: bundle.get(kind + "_id", "unknown") for kind in ("cpu", "board")})
        return pc, ids

    def assembly_game_checks(self, selection, goal, rules):
        pc, ids = self.build_context(selection, goal, rules)
        return self.game_checks(pc, ids, goal, rules)

    def build_checks(self, selection, goal, rules, *, partial=False):
        missing_slots = set(SLOTS) - selection.keys()
        core = selection.get("bundle", {})
        bundle = self.bundles.get(core.get("product"), {})
        cooler = self.catalog["cooler"].get(bundle.get("cooler_id"), {})
        case = self.catalog["case"].get(selection.get("case", {}).get("product"), {})
        cpu = self.catalog["cpu"].get(bundle.get("cpu_id"), {})
        paid = [row["price"] for row in selection.values()]
        pc, ids = self.build_context(selection, goal, rules)
        checks = super().checks(pc, ids, goal if not partial else {**goal, "game_id": None, "game_targets": []}, rules, assembly=True)
        checks.pop("가상 판매 상태")
        supported_field = rules["RULE_ASM_BIOS"]["value"]
        installed = goal.get("owned_bios") if core.get("owned") else bundle.get("installed_bios")
        # The table records one exact confirmed BIOS. Other versions require evidence.
        checks["묶음 BIOS"] = "PASS" if installed and installed == bundle.get(supported_field) else "UNKNOWN"
        checks["쿨러 냉각 적합성"] = "PASS" if bundle.get("cooling_source_id") else "UNKNOWN"
        checks["쿨러 소켓"] = judge(lambda a, b: a == b, cooler.get("socket"), cpu.get("socket"))
        height_fields = rules["RULE_ASM_COOLER"]["field"].split(",")
        checks["쿨러 높이"] = judge(lambda a, b: a <= b, cooler.get(height_fields[0]), case.get(height_fields[1]))
        if partial:
            return {name: state for name, state in checks.items()
                    if name in RELATIONS and RELATIONS[name] <= selection.keys()}
        checks["필수 6개 선택 단위"] = "FAIL" if missing_slots else "PASS"
        for kind, row in selection.items():
            if row["availability"] == "unknown":
                checks[SLOT_LABELS[kind] + " 판매 상태"] = "UNKNOWN"
            if goal["purchase_conditions"].get(kind) is not None and row["condition"] == "unknown":
                checks[SLOT_LABELS[kind] + " 구매 상태"] = "UNKNOWN"
        checks["가격 확인"] = "UNKNOWN" if None in paid else "PASS"
        lower = sum(p for p in paid if p is not None)
        budget = goal["budget_krw"]
        if budget is not None:
            checks["예산"] = "FAIL" if lower > budget else "UNKNOWN" if None in paid else "PASS"
        return checks

    def build_report(self, selection, goal, rules, *, partial=False):
        checks = self.build_checks(selection, goal, rules, partial=partial)
        plan = {kind: row["ref"] for kind, row in selection.items()}
        parts = [dict(part=SLOT_LABELS[kind], after=self.product_name(kind, row["product"]), option=row["ref"],
                      origin="보유" if row["owned"] else "조회 사양" if row["condition"] == "reference" else "구매",
                      condition=row["condition"], cost=row["price"], platform=row.get("platform"), seller=row.get("seller"))
                 for kind, row in selection.items()]
        bundle = self.bundles.get(selection.get("bundle", {}).get("product"), {})
        refs = {"cpu": bundle.get("cpu_id"), "board": bundle.get("board_id"), "cooler": bundle.get("cooler_id"),
                **{k: row["product"] for k,row in selection.items() if k != "bundle"}}
        source_ids = {v for k, pid in refs.items() for field,v in self.catalog[k].get(pid, {}).items()
                      if field.endswith("source_id")}
        source_ids.update(v for key,v in bundle.items() if key.endswith("source_id"))
        source_ids.update(row["source"] for row in selection.values() if row["source"])
        if goal.get("game_id") and "SRC_EXP_SIM" in source_ids:
            source_ids.add("SRC_EXP_GAME")
        costs = {kind: row["price"] for kind, row in selection.items()}
        total = None if partial or None in costs.values() else int(np.sum(list(costs.values()), dtype=np.int64))
        return dict(pc_id=" · ".join(plan.values()), total=total, base=0, plan=plan, costs=costs, parts=parts,
                    status=verdict(checks) if checks else "UNKNOWN", checks=checks or {"검사 대상 부품 정보":"UNKNOWN"},
                    evidence=self.evidence(rules), sources=[self.sources[src] for src in sorted(source_ids)],
                    partial=partial)

    def optimize_builds(self, options, goal, rules, deadline):
        return assembly_optimize(self, options, goal, rules, deadline, SLOTS, SLOT_LABELS, RELATIONS)
