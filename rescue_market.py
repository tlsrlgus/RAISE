"""Dataset-backed market, retrieval and configuration checks."""
import json
import re
from itertools import product
from time import monotonic

import numpy as np

from scripts.validate_dataset import PARTS, ROOT, allocate_connectors, audit, load_tables

REPLACE = ("gpu", "ram", "storage", "psu")
LEVELS = ("minimum", "recommended", "high")
GAMES = ("valorant", "fortnite")
LABELS = {"cpu": "CPU", "board": "메인보드", "case": "케이스", "gpu": "GPU",
          "ram": "RAM", "storage": "SSD", "psu": "파워"}
MODEL_FIELDS = {"gpu": "exact_model", "board": "exact_model", "case": "display_name", "psu": "display_name"}
HW_TOPICS = {
    "메인보드 CPU RAM 소켓 DDR 슬롯": ("CPU_SOCKET", "CPU_BOOT", "DDR", "RAM_SLOT", "RAM_CAPACITY"),
    "SSD NVMe SATA 저장장치": ("SSD",),
    "GPU PSU 파워 그래픽카드 케이스 커넥터": ("GPU_SIZE", "PSU_WATT", "PSU_CONN", "PSU_FORM"),
}
GAME_ALIASES = {"valorant": "VALORANT 발로란트", "fortnite": "Fortnite 포트나이트"}
LEVEL_ALIASES = {"minimum": "최소 minimum", "recommended": "권장 recommended", "high": "최고 고사양 에픽 high"}


def words(text):
    return set(re.findall(r"[a-z0-9\uac00-\ud7a3_]+", text.lower()))


def missing(value):
    return value is None or value == "unknown"


def judge(compare, *values):
    if any(missing(value) for value in values):
        return "UNKNOWN"
    return "PASS" if compare(*values) else "FAIL"


def verdict(checks):
    return "FAIL" if "FAIL" in checks.values() else "UNKNOWN" if "UNKNOWN" in checks.values() else "PASS"


class Market:
    def __init__(self, root=ROOT):
        report = audit(root)
        if report["errors"]:
            raise ValueError("INVALID_DATASET")
        tables = load_tables(root)
        self.listings = tables["used_pcs"].set_index("pc_id")
        self.pcs = self.listings.to_dict("index")
        self.catalog = {kind: tables[table].set_index(kind + "_id").to_dict("index")
                        for kind, table in PARTS.items()}
        self.sources = tables["sources"].set_index("source_id").to_dict("index")
        self.support = {(row.game_id, row.target_level, row.part_id): row.status
                        for row in tables["game_hardware_support"].itertuples()}
        self.rules = {r["rule_id"]: r for r in json.loads((root / "knowledge/rules.json")
                      .read_text(encoding="utf-8"))["rules"] if r["review_status"] == "source_checked"}
        self.chunks = self.build_index(root)

    def build_index(self, root):
        game_doc = (root / "docs/game_requirements.md").read_text(encoding="utf-8")
        hw_doc = (root / "docs/hardware_compatibility.md").read_text(encoding="utf-8")
        chunks = []
        hw_sections = ("메인보드·CPU·RAM", "SSD", "GPU와 PSU")
        for (title, suffixes), section in zip(HW_TOPICS.items(), hw_sections, strict=True):
            body = hw_doc.split("## " + section + "\n", 1)[1].split("\n## ", 1)[0]
            paragraphs = [p.strip() for p in body.split("\n\n") if p.strip() and not p.startswith("|")]
            ids = ["RULE_HW_" + suffix for suffix in suffixes]
            chunks.append((title, " ".join(paragraphs)[:480], ids, words(title + " " + body)))
        for game, alias in GAME_ALIASES.items():
            section = "VALORANT" if game == "valorant" else "Fortnite"
            body = game_doc.split(f"## {section}\n", 1)[1].split("\n## ", 1)[0]
            for level, level_alias in LEVEL_ALIASES.items():
                title = f"{alias} {level_alias}"
                row = next(line for line in body.splitlines() if line.startswith(f"| {level} |"))
                notes = " ".join(p.strip() for p in body.split("\n\n")
                                 if p.strip().startswith(("RAM은", "minimum 절")))
                ids = [rid for rid, rule in self.rules.items()
                       if rule["applicability"].get("game_id") == game
                       and rule["applicability"].get("target_level", level) == level]
                chunks.append((title, (row + "\n" + notes)[:480], ids, words(title + " " + row + " " + notes)))
        return chunks

    def required_rules(self, goal):
        applicable = {}
        game = goal["game_id"]
        level = goal["target_level"]
        ids = ["RULE_HW_" + suffix for keys in HW_TOPICS.values() for suffix in keys]
        if game:
            prefix = f"RULE_{game.upper()}_{level.upper()}_"
            ids.extend(prefix + suffix for suffix in ("CPU", "GPU", "RAM"))
            if game == "valorant":
                ids.extend([prefix + "VRAM", "RULE_VAL_OS", "RULE_VAL_ISA", "RULE_VAL_DX"])
            else:
                ids.append("RULE_FN_OS")
                if level != "minimum":
                    ids.extend([prefix + "VRAM", prefix + "SSD"])
                if level == "recommended":
                    ids.append("RULE_FN_DX")
        for rid in ids:
            rule = self.rules.get(rid)
            if rule:
                scope = rule["applicability"]
                if scope.get("game_id", game) == game and scope.get("target_level", level) == level:
                    applicable[rid] = rule
        return ids, applicable

    def search(self, query, goal, top_k):
        tokens = words(query)
        ranked = []
        applicable = self.required_rules(goal)[1]
        for title, body, ids, indexed in self.chunks:
            if goal["game_id"] and not set(ids).issubset(applicable):
                continue
            score = 3 * len(tokens & words(title)) + len(tokens & indexed)
            if score:
                ranked.append((score, title, body, ids))
        return [dict(topic=title, passage=body, evidence=self.evidence(ids))
                for _, title, body, ids in sorted(ranked, reverse=True)[:top_k]]

    def evidence(self, ids):
        return [dict(rule_id=rid, title=self.sources[r["source_id"]]["title"],
                     url=self.sources[r["source_id"]]["url"], location=r["location"],
                     value=r["value"], unit=r["unit"], topic=r["subject"])
                for rid in ids if (r := self.rules.get(rid))]

    def candidates(self, goal):
        rows = self.listings
        mask = rows.availability.eq("available")
        if goal["pc_ids"]:
            mask &= rows.index.isin(goal["pc_ids"])
        if goal["budget_krw"] is not None:
            mask &= rows.price_krw.le(goal["budget_krw"])
        rows = rows.loc[mask].sort_values(["price_krw", "pc_id"])
        return [dict(pc_id=pc_id, base=int(p["price_krw"]), total=int(p["price_krw"]),
                     cpu=self.model("cpu", p["cpu_id"]), gpu=self.model("gpu", p["gpu_id"]))
                for pc_id, p in rows.iterrows()]

    def replacements(self, goal):
        return {kind: {pid: dict(name=self.model(kind, pid), price=int(part["price_krw"]))
                       for pid, part in self.catalog[kind].items()
                       if part.get("upgrade_available", "yes") == "yes"}
                for kind in REPLACE if kind not in goal["excluded_parts"]}

    def model(self, kind, pid):
        return self.catalog[kind].get(pid, {}).get(MODEL_FIELDS.get(kind, "model"), "미확인")

    def cost(self, pc, kind, pid):
        return 0 if pid == pc[kind + "_id"] else int(self.catalog[kind][pid]["price_krw"])

    def report(self, pc_id, plan, goal, rules):
        pc = self.pcs[pc_id]
        ids = {kind: plan.get(kind, pc[kind + "_id"]) for kind in PARTS}
        costs = {kind: self.cost(pc, kind, ids[kind]) for kind in REPLACE}
        total = int(np.sum([pc["price_krw"], *costs.values()], dtype=np.int64))
        checks = self.checks(pc, ids, goal, rules)
        if goal["budget_krw"] is not None:
            checks["예산"] = judge(lambda a, b: a <= b, total, goal["budget_krw"])
        changes = {kind: pid for kind, pid in plan.items() if pid != pc[kind + "_id"]}
        for kind in changes:
            if kind in goal["excluded_parts"]:
                checks[LABELS[kind] + " 유지 조건"] = "FAIL"
            if self.catalog[kind][ids[kind]].get("upgrade_available") == "no":
                checks["교체용 파워 판매 가능 여부"] = "FAIL"
        source_ids = {v for kind, pid in ids.items() for k, v in self.catalog[kind].get(pid, {}).items()
                      if k.endswith("source_id")}
        source_ids.add(pc["scenario_source_id"])
        return dict(pc_id=pc_id, total=total, base=int(pc["price_krw"]), plan=changes, costs=costs,
                    checks=checks, status=verdict(checks),
                    parts=[dict(part=LABELS[k], before=self.model(k, pc[k + "_id"]),
                                after=self.model(k, ids[k]), cost=costs.get(k, 0)) for k in PARTS],
                    evidence=self.evidence(rules),
                    sources=[self.sources[src] for src in sorted(source_ids)])

    def checks(self, pc, ids, goal, rules, *, assembly=False):
        cpu, gpu, board, ram, ssd, psu, case = (self.catalog[k].get(ids[k], {}) for k in PARTS)
        eq = lambda a, b: a == b
        le = lambda a, b: a <= b
        checks = {
            "가상 판매 상태": judge(eq, pc["availability"], "available"),
            "CPU 소켓": judge(eq, cpu.get("socket"), board.get("socket")),
            "RAM 규격": judge(eq, ram.get("ddr_type"), board.get("supported_ddr")),
            "RAM 슬롯": judge(le, ram.get("module_count"), board.get("ram_slots")),
            "RAM 용량 한도": judge(le, ram.get("total_gb"), board.get("max_ram_gb")),
            "메인보드 장착": judge(lambda f, s: f in s.split(","), board.get("form_factor"), case.get("supported_board_form")),
            "GPU 길이": judge(le, gpu.get("length_mm"), case.get("gpu_clearance_mm")),
            "GPU 높이": judge(le, gpu.get("height_mm"), case.get("gpu_height_limit_mm")),
            "GPU 두께": judge(le, gpu.get("thickness_mm"), case.get("gpu_thickness_limit_mm")),
            "파워 규격": judge(eq, psu.get("form_factor"), case.get("psu_form_factor")),
            "파워 깊이": judge(le, psu.get("depth_mm"), case.get("psu_depth_limit_mm")),
            "파워 정격 출력": judge(le, gpu.get("required_system_w"), psu.get("rated_w")),
            "CPU 보조 전원": judge(le, 1, psu.get("eps_8pin_count")),
        }
        if not assembly:
            checks["기본 구성 부팅 가정"] = ("PASS" if pc["initial_boot_status"] ==
                                       rules["RULE_HW_CPU_BOOT"]["value"] else "UNKNOWN")
        connector_fields = [(gpu, "connector_6pin_count"), (gpu, "connector_8pin_count"),
                            (psu, "pcie_6pin_count"), (psu, "pcie_8pin_count"), (psu, "pcie_6plus2pin_count")]
        checks["GPU 전원 커넥터"] = ("UNKNOWN" if any(missing(p.get(k)) for p,k in connector_fields)
                                 else "PASS" if allocate_connectors(gpu, psu) else "FAIL")
        interface = ssd.get("interface")
        if interface == "NVMe":
            checks["NVMe 장착"] = judge(lambda n, i, f, forms: n >= 1 and "NVMe" in i.split(",") and f in forms.split(","),
                                        board.get("m2_slots"), board.get("m2_interfaces"), ssd.get("form_factor"), board.get("m2_form_factors"))
        elif interface == "SATA":
            checks.update({"SATA 포트": judge(le, 1, board.get("sata_ports")),
                           "SATA 전원": judge(le, 1, psu.get("sata_power_count")),
                           "SATA 베이": judge(lambda n,f: n >= 1 and f == "2.5inch", case.get("sata_25_bays"), ssd.get("form_factor"))})
        else:
            checks["SSD 인터페이스"] = "UNKNOWN"

        game, level = goal["game_id"], goal["target_level"]
        if not game:
            return checks
        prefix = f"RULE_{game.upper()}_{level.upper()}_"
        checks.update({f"게임 {kind.upper()} 근거": self.support.get((game, level, ids[kind]), "UNKNOWN")
                       for kind in ("cpu", "gpu")})
        for label, suffix, field, operator, unit, actual in (
            ("게임 RAM", "RAM", "total_gb", ">=", "GB", ram.get("total_gb")),
            ("게임 VRAM", "VRAM", "vram_gb", ">=", "GB", gpu.get("vram_gb")),
            ("게임 저장장치", "SSD", "interface", "==", "interface", interface),
        ):
            rule = rules.get(prefix + suffix)
            if rule:
                checks[label] = self.threshold(rule, field, operator, unit, actual)
        dx = rules.get("RULE_VAL_DX") or rules.get("RULE_FN_DX")
        if dx:
            checks["DirectX"] = self.threshold(dx, "directx_major", ">=", "version", gpu.get("directx_major"))
        isa = rules.get("RULE_VAL_ISA")
        if isa:
            checks["CPU 명령어"] = judge(lambda actual: bool(set(actual.split(",")) & set(isa["value"])),
                                        cpu.get("instruction_support"))
        os_rule = rules["RULE_VAL_OS" if game == "valorant" else "RULE_FN_OS"]["value"]
        os = pc["os"]
        windows10 = os in {"Windows 10", "Windows 10 Enterprise"}
        checks["운영체제"] = judge(lambda name, arch: (windows10 or name == "Windows 11") and arch == "x64",
                                os, pc["os_arch"])
        if windows10:
            threshold = (os_rule["windows10_min_build"] if game == "valorant"
                         else os_rule["enterprise_21h2_build"] if os.endswith("Enterprise")
                         else os_rule["minimum_windows10_build"])
            checks["Windows 빌드"] = judge(lambda a,b: int(a) >= b, pc["os_build"], threshold)
        if os == "Windows 11" and game == "valorant":
            checks["TPM 활성화"] = judge(eq, pc["tpm_enabled"], "yes")
            checks["TPM 버전"] = judge(eq, pc["tpm_version"], os_rule["windows11_tpm"])
            checks["보안 부팅"] = judge(eq, pc["secure_boot"], "yes" if os_rule["windows11_secure_boot"] else "no")
        return checks

    @staticmethod
    def threshold(rule, field, operator, unit, actual):
        expected_type = int if operator == ">=" else str
        if (rule["field"], rule["operator"], rule["unit"], type(rule["value"])) != (field, operator, unit, expected_type):
            raise ValueError("INVALID_RULE")
        compare = (lambda a,b: a >= b) if operator == ">=" else (lambda a,b: a == b)
        return judge(compare, actual, rule["value"])

    def optimize(self, candidates, goal, rules, deadline):
        catalog = self.replacements(goal)
        best, unknown, failures = [], [], []
        evaluated = pruned = 0
        for candidate in candidates:
            pc_id = candidate["pc_id"]
            pc = self.pcs[pc_id]
            alternatives = [sorted(set(catalog.get(k, {})) | {pc[k + "_id"]}) for k in REPLACE]
            combinations = list(product(*alternatives))
            costs = np.asarray([[self.cost(pc, k, pid) for k, pid in zip(REPLACE, combo)]
                                for combo in combinations], dtype=np.int64)
            totals = costs.sum(axis=1) + candidate["base"]
            changed = np.count_nonzero(np.asarray(combinations) != [pc[k + "_id"] for k in REPLACE], axis=1)
            priority = np.lexsort((np.arange(len(totals)), changed, totals))
            winner = unresolved = failed = None
            for offset, index in enumerate(priority):
                if monotonic() >= deadline:
                    raise TimeoutError
                total = int(totals[index])
                if (goal["budget_krw"] is not None and total > goal["budget_krw"]) or (winner and total > winner["total"]):
                    pruned += len(priority) - offset
                    break
                ids = {kind: pc[kind + "_id"] for kind in PARTS}
                ids.update(zip(REPLACE, combinations[index]))
                checks = self.checks(pc, ids, goal, rules)
                status = verdict(checks)
                evaluated += 1
                plan = {k: ids[k] for k in REPLACE if ids[k] != pc[k + "_id"]}
                if status == "PASS" and winner is None:
                    winner = self.report(pc_id, plan, goal, rules)
                elif status == "UNKNOWN" and unresolved is None:
                    unresolved = dict(pc_id=pc_id, total=total, reasons=[k for k,v in checks.items() if v=="UNKNOWN"])
                elif status == "FAIL" and failed is None:
                    failed = dict(pc_id=pc_id, reasons=[k for k,v in checks.items() if v=="FAIL"])
            if winner:
                best.append(winner)
            if unresolved:
                unknown.append(unresolved)
            if failed and not winner:
                failures.append(failed)
        best.sort(key=lambda row: (row["total"], len(row["plan"]), row["pc_id"]))
        unknown.sort(key=lambda row: (row["total"], row["pc_id"]))
        pending = bool(unknown and (not best or unknown[0]["total"] <= best[0]["total"]))
        status = "NEEDS_INFO" if pending else "VERIFIED" if best else "INFEASIBLE"
        return dict(status=status, rows=best, unknown=unknown, failures=failures,
                    evaluated=evaluated, pruned=pruned, count=len(candidates), complete=True)
