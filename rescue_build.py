"""Assembly market using the existing product catalog, RAG and hardware checks."""
from rescue_scale import assembly_optimize
from rescue_model_families import norm, says_model
import json
import re

import numpy as np
import pandas as pd

from rescue_market import LABELS, Market, ROOT, judge, missing, verdict, words

from rescue_goal_contract import CORE_SLOTS, LEGACY_SLOTS, SLOTS

SLOT_LABELS = {**LABELS, "cooler": "냉각 장치", "bundle": "CPU·보드·쿨러 묶음"}
CONDITIONS = ("new", "used")
PLATFORMS = ("당근마켓", "번개장터", "중고나라")
CHIP_BRANDS = {
    "AMD": ("amd", "라이젠", "ryzen", "라데온", "radeon"),
    "Intel": ("intel", "인텔", "arc"),
    "NVIDIA": ("nvidia", "엔비디아", "지포스", "geforce"),
}


def chip_brand(kind, product):
    label = product.get("gpu_chip" if kind == "gpu" else "model", "").casefold()
    return next((brand for brand, names in CHIP_BRANDS.items() if label.startswith(names)), None)


ASSEMBLY_RULES = ("RULE_ASM_BIOS", "RULE_ASM_COOLER", "RULE_ASM_OS_SCENARIO")
CASE_FIELDS = {"gpu_clearance_mm", "gpu_height_limit_mm", "gpu_thickness_limit_mm",
               "psu_depth_limit_mm", "sata_25_bays", "cooler_height_limit_mm"}
# Each partial inspection evaluates only relations represented in the requested parts.
LEGACY_RELATIONS = {
    "CPU 소켓": {"bundle"}, "묶음 BIOS": {"bundle"}, "쿨러 소켓": {"bundle"}, "쿨러 냉각 적합성": {"bundle"},
    "쿨러 높이": {"bundle", "case"}, "RAM 규격": {"bundle", "ram"}, "RAM 슬롯": {"bundle", "ram"},
    "RAM 용량 한도": {"bundle", "ram"}, "메인보드 장착": {"bundle", "case"},
    "GPU 길이": {"gpu", "case"}, "GPU 높이": {"gpu", "case"}, "GPU 두께": {"gpu", "case"},
    "파워 규격": {"psu", "case"}, "파워 깊이": {"psu", "case"}, "파워 정격 출력": {"gpu", "psu"},
    "GPU 전원 커넥터": {"gpu", "psu"}, "CPU 보조 전원": {"bundle", "psu"},
    "NVMe 장착": {"bundle", "storage"}, "SATA 포트": {"bundle", "storage"},
    "SATA 전원": {"psu", "storage"}, "SATA 베이": {"case", "storage"},
}


RELATIONS = {
    **{key: {"board" if part == "bundle" else part for part in parts}
       for key, parts in LEGACY_RELATIONS.items() if key not in {"묶음 BIOS", "CPU 소켓"}},
    "CPU 소켓": {"cpu", "board"},
    "BIOS 지원": {"cpu", "board"},
    "쿨러 소켓": {"cpu", "cooler"},
    "쿨러 냉각 적합성": {"cpu", "cooler"},
    "쿨러 높이": {"cooler", "case"},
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

    def __init__(self, root=ROOT, *, legacy_bundles=False):
        self.slots = LEGACY_SLOTS if legacy_bundles else SLOTS
        self.relations = LEGACY_RELATIONS if legacy_bundles else RELATIONS
        super().__init__(root)
        data = root / "data/assembly"
        for kind, filename in (("board", "boards"), ("case", "cases"), ("cooler", "coolers")):
            extra = read_options(data / (filename + ".csv"), kind + "_id").to_dict("index")
            if self.catalog.get(kind, {}).keys() & extra.keys():
                raise ValueError("Duplicate assembly product IDs")
            self.catalog.setdefault(kind, {}).update(extra)
        self.bundles = (read_options(data / "bundles.csv", "bundle_id",
                                     {"installed_bios": str, "supported_bios": str}).to_dict("index")
                        if legacy_bundles else {})
        # The legacy bundle mode exists only to reproduce historical regression cases.
        listings = data / "legacy_single_listings.csv" if legacy_bundles else data / "listings.csv"
        self.offers = read_options(listings, "listing_id",
                                   {"price_krw": str, "installed_bios": str})
        self.bios_support, self.cooling_support = {}, {}
        if legacy_bundles:
            archive = read_options(data / "legacy_bundle_listings.csv", "listing_id", {"price_krw": str})
            self.offers = pd.concat([self.offers[self.offers.kind.isin(self.slots)], archive], verify_integrity=True)
        else:
            for name, field, target in (("cpu_board_support", "board_id", self.bios_support),
                                         ("cpu_cooler_support", "cooler_id", self.cooling_support)):
                rows = pd.read_csv(data / f"{name}.csv", dtype=str, keep_default_na=False)
                indexed = rows.set_index(["cpu_id", field])
                if not indexed.index.is_unique:
                    raise ValueError(f"Duplicate component pairs in {name}.csv")
                target.update(indexed.to_dict("index"))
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
        title = "CPU 메인보드 BIOS 쿨러 냉각 케이스 운영체제 조립"
        doc = (root / "docs/hardware_compatibility.md").read_text(encoding="utf-8")
        passage = doc.split("## CPU·메인보드·쿨러 호환성\n", 1)[1].split("\n## ", 1)[0].strip()
        self.chunks.append((title, passage[:480], list(ASSEMBLY_RULES), words(title + " " + passage)))
        self._audit_assembly()
        self._model_index = {}
        self._exact_names = {}
        for kind in dict.fromkeys((*self.slots, *CORE_SLOTS)):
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
        for mapping, kind, source in ((self.bios_support, "board", "bios_source_id"),
                                      (self.cooling_support, "cooler", "cooling_source_id")):
            for (cpu, other), proof in mapping.items():
                if (cpu not in self.catalog["cpu"] or other not in self.catalog[kind]
                        or proof[source] not in self.sources
                        or self.catalog["cpu"][cpu]["socket"] != self.catalog[kind][other]["socket"]
                        or kind == "board" and (not proof["board_revision"] or not proof["supported_bios"])):
                    raise ValueError(f"Invalid component evidence for {cpu}/{other}")
        for key, row in self.offers.iterrows():
            kind = row["kind"]
            if kind not in self.slots or row["product_id"] not in self.products(kind):
                raise ValueError(f"Invalid listing reference {key}")
            if kind == "board" and not row["installed_bios"]:
                raise ValueError(f"Missing BIOS field for {key}; use unknown for missing data")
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

    def inspection_matches(self, kind, label):
        """A family can disprove fit, but never establishes a specific owned SKU."""
        if kind not in ("cpu", "board") or kind not in self.slots:
            return []
        key = norm(label)
        label_suffix = "메인보드" if kind == "board" else "cpu"
        key = key.removesuffix(label_suffix)
        if len(key) < 4 or not any(c.isdigit() for c in key):
            return []
        matches = []
        for pid in self.products(kind):
            name = self.product_name(kind, pid)
            tokens = re.findall(r"[a-z0-9]+", name.casefold())
            if kind == "board":
                if any(token == key or token == key + "m" for token in tokens):
                    matches.append(pid)
            elif tokens and (key == tokens[-1] or key in (norm(name), norm(name.removeprefix("AMD ")))
                             or any(key == prefix + tokens[-1] for prefix in tokens[:-1])):
                matches.append(pid)
        return matches

    def mentioned_products(self, text):
        """A single full name or ID must resolve uniquely to confirm ownership."""
        compact = norm(text)
        for kind in self.slots:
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
                       for pd_id in [row["product_id"]]] for kind in self.slots}

    def options(self, goal):
        options = {}
        owned = goal["owned_inventory"]
        locks = goal["locked_options"]
        conditions = goal["purchase_conditions"]
        # The join is keyed by sale unit and product identity, never by a marketing label.
        catalog_keys = pd.DataFrame([(kind, pid) for kind in self.slots for pid in self.products(kind)],
                                    columns=["kind", "product_id"])
        rows = self.offers.reset_index().merge(catalog_keys, on=["kind", "product_id"], validate="many_to_one")
        rows = rows.loc[~rows.availability.eq("sold_out") & ~rows.platform.isin(goal.get("excluded_platforms", []))]
        for kind in self.slots:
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
                if kind == "board":
                    group[row["listing_id"]]["installed_bios"] = row["installed_bios"]
            policy = goal.get("reuse", {}).get(kind, "optional")
            if policy == "required":
                group.clear()
            if kind in owned and policy != "exclude" and kind in goal.get("eligible_reuse", owned):
                ref = "OWN-" + kind.upper()
                group[ref] = dict(ref=ref, product=owned[kind], price=0, condition="owned",
                                  availability="available", source="ASM_SIM", owned=True)
            brand = goal.get("chip_brands", {}).get(kind)
            if brand:
                catalog = self.products(kind)
                group = {ref: item for ref, item in group.items()
                         if chip_brand(kind, catalog.get(item["product"], {})) == brand}
            if kind in locks:
                ref = locks[kind]
                group = {ref: group[ref]} if ref in group else {}
            options[kind] = dict(sorted(group.items()))
        return options

    def inspection_selection(self, goal):
        selection = {}
        full_options = self.options({**goal, "locked_options": {}, "purchase_conditions": {}, "reuse": {},
                                     "chip_brands": {}, "excluded_platforms": [], "eligible_reuse": goal["owned_inventory"]})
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
        ids = {kind: selection.get(kind, {}).get("product", "unknown") for kind in self.slots if kind != "bundle"}
        if self.bundles:
            ids.update({kind: bundle.get(kind + "_id", "unknown") for kind in ("cpu", "board")})
        return pc, ids

    def replacement_reports(self, selection, goal, rules):
        """Inspect only the requested slot. Never turn a partial fit into a PC quote."""
        slot = goal["replace_slot"]
        fixed = {k:v for k,v in selection.items() if k != slot}
        if not fixed or any(item["product"] == "unknown" for item in fixed.values()):
            return []
        original = selection.get(slot, {})
        excluded = {original.get("product"), *self.inspection_matches(slot, original.get("ref", ""))}
        budget = goal.get("budget_krw")
        matches = []
        for item in self.options(goal)[slot].values():
            if (item["owned"] or item["product"] in excluded or item["availability"] != "available"
                    or item["price"] is None or budget is not None and item["price"] > budget
                    or slot in goal["purchase_conditions"] and item["condition"] == "unknown"):
                continue
            report = self.build_report({**fixed, slot:item}, goal, rules, partial=True)
            related = [v for k,v in report["checks"].items() if slot in self.relations.get(k, set())]
            if not related or report["status"] == "FAIL":
                continue
            if report["status"] != "PASS" and not (report.get("bios_reference") and all(
                    state == "PASS" or name == "BIOS 지원" for name,state in report["checks"].items())):
                continue
            matches.append(dict(part=report["parts"][-1], checks=report["checks"],
                                bios_reference=report["bios_reference"], sources=report["sources"]))
        matches.sort(key=lambda r:(r["part"]["cost"],r["part"]["option"]))
        return matches[:goal["top_n"]]

    def assembly_game_checks(self, selection, goal, rules):
        pc, ids = self.build_context(selection, goal, rules)
        return self.game_checks(pc, ids, goal, rules)

    def build_checks(self, selection, goal, rules, *, partial=False):
        missing_slots = set(self.slots) - selection.keys()
        core = selection.get("bundle", {})
        bundle = self.bundles.get(core.get("product"), {})
        cooler_id = bundle.get("cooler_id") if self.bundles else selection.get("cooler", {}).get("product")
        cooler = self.catalog["cooler"].get(cooler_id, {})
        case = self.catalog["case"].get(selection.get("case", {}).get("product"), {})
        paid = [row["price"] for row in selection.values()]
        pc, ids = self.build_context(selection, goal, rules)
        cpu = self.catalog["cpu"].get(ids.get("cpu"), {})
        checks = super().checks(pc, ids, goal if not partial else {**goal, "game_id": None, "game_targets": []}, rules, assembly=True)
        checks.pop("가상 판매 상태")
        supported_field = rules["RULE_ASM_BIOS"]["value"]
        if self.bundles:
            installed = goal.get("owned_bios") if core.get("owned") else bundle.get("installed_bios")
            checks["묶음 BIOS"] = "PASS" if installed and installed == bundle.get(supported_field) else "UNKNOWN"
            cooling = bundle.get("cooling_source_id")
        else:
            board = selection.get("board", {})
            installed = goal.get("owned_bios") if board.get("owned") else board.get("installed_bios")
            proof = self.bios_support.get((ids.get("cpu"), ids.get("board")), {})
            expected = proof.get(supported_field)
            checks["BIOS 지원"] = "PASS" if expected and not missing(expected) and installed == expected else "UNKNOWN"
            cooling = self.cooling_support.get((ids.get("cpu"), cooler_id), {}).get("cooling_source_id")
        checks["쿨러 냉각 적합성"] = "PASS" if cooling else "UNKNOWN"
        checks["쿨러 소켓"] = judge(lambda a, b: a == b, cooler.get("socket"), cpu.get("socket"))
        height_fields = rules["RULE_ASM_COOLER"]["field"].split(",")
        checks["쿨러 높이"] = judge(lambda a, b: a <= b, cooler.get(height_fields[0]), case.get(height_fields[1]))
        if partial:
            return {name: state for name, state in checks.items()
                    if name in self.relations and self.relations[name] <= selection.keys()}
        key = "필수 6개 선택 단위" if self.bundles else "필수 부품"
        checks[key] = "FAIL" if missing_slots else "PASS"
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
        families = {}
        if partial:
            for kind, item in selection.items():
                if item["product"] == "unknown":
                    matches = self.inspection_matches(kind, item["ref"])
                    if matches:
                        families[kind] = matches
            if families and "CPU 소켓" in checks:
                sockets = [{self.catalog[k].get(pid, {}).get("socket")
                            for pid in families.get(k, [selection[k]["product"]])}
                           for k in ("cpu", "board")]
                if not any(missing(s) for group in sockets for s in group) and sockets[0].isdisjoint(sockets[1]):
                    checks["CPU 소켓"] = "FAIL"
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
        for kind, matches in families.items():
            parts[list(selection).index(kind)]["after"] = selection[kind]["ref"] + " (세부 모델 미확인)"
            source_ids.update(v for pid in matches for field,v in self.catalog[kind][pid].items()
                              if field.endswith("source_id"))
        pair = (refs.get("cpu"), refs.get("board"))
        cooling_pair = (refs.get("cpu"), refs.get("cooler"))
        for table, key, source in ((self.bios_support, pair, "bios_source_id"),
                                   (self.cooling_support, cooling_pair, "cooling_source_id")):
            if proof := table.get(key):
                source_ids.add(proof[source])
        source_ids.update(row["source"] for row in selection.values() if row["source"])
        bios_reference = None
        if checks.get("BIOS 지원") == "UNKNOWN" and (proof := self.bios_support.get(pair)):
            version = proof[rules["RULE_ASM_BIOS"]["value"]]
            if not missing(version) and proof["board_revision"] != "scenario":
                bios_reference = dict(version=version, revision=proof["board_revision"],
                                      source=self.sources[proof["bios_source_id"]])
        if goal.get("game_id") and "SRC_EXP_SIM" in source_ids:
            source_ids.add("SRC_EXP_GAME")
        costs = {kind: row["price"] for kind, row in selection.items()}
        total = None if partial or None in costs.values() else int(np.sum(list(costs.values()), dtype=np.int64))
        return dict(pc_id=" · ".join(plan.values()), total=total, base=0, plan=plan, costs=costs, parts=parts,
                    status=verdict(checks) if checks else "UNKNOWN", checks=checks or {"검사 대상 부품 정보":"UNKNOWN"},
                    evidence=self.evidence(rules), sources=[self.sources[src] for src in sorted(source_ids)],
                    partial=partial, bios_reference=bios_reference)

    def optimize_builds(self, options, goal, rules, deadline):
        return assembly_optimize(self, options, goal, rules, deadline, self.slots, SLOT_LABELS, self.relations)
