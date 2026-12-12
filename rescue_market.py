"""Dataset-backed market, retrieval and configuration checks."""
import json
import re
from rescue_scale import legacy_optimize

import numpy as np

from rescue_games import GameLibrary, ProfileChecks, anchor_keys, threshold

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
        self.games = GameLibrary(root)
        self.profile_checks = ProfileChecks(self.games, self.catalog)
        self.chunks = self.build_index(root)
        for srcid, source, rid, rule, chunk in self.games.index(words):
            self.sources[srcid] = source
            self.rules[rid] = rule
            self.chunks.append(chunk)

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
        if request := goal.get("pending_profile"):
            # Only same-game documents. No hardware or purchase rules are
            # applicable until the user accepts a specific comparison target.
            rules = {rid: rule for rid, rule in self.rules.items()
                     if rule.get("review_status") == "source_checked"
                     and self.games.profiles.get(rule["applicability"].get("profile_id"), {}).get("game_id")
                     == request["game_id"]}
            return list(rules), rules
        targets = goal.get("game_targets")
        if not targets:
            return self.legacy_rules(goal)
        applicable = {}
        for target in targets:
            p = self.games.profiles[target["profile_id"]]
            if self.games.games[p["game_id"]].get("legacy"):
                _, scoped = self.legacy_rules(dict(game_id=p["game_id"], target_level=p["level"]))
            else:
                _, scoped = self.legacy_rules(dict(game_id=None, target_level=None))
                rid = self.games.rule_id(p["id"])
                scoped[rid] = self.rules[rid]
                if p.get("benchmark"):
                    base_rule = self.games.rule_id(p["game_id"] + ".recommended")
                    scoped[base_rule] = self.rules[base_rule]
                if rid + "_ADDITIONAL" in self.rules:
                    scoped[rid + "_ADDITIONAL"] = self.rules[rid + "_ADDITIONAL"]
            applicable.update(scoped)
        return list(applicable), applicable

    def legacy_rules(self, goal):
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
        pending = goal.get("_pending_rules")
        for title, body, ids, indexed in self.chunks:
            if pending is not None and not pending.intersection(ids):
                continue
            if (goal["game_id"] or goal.get("game_targets") or goal.get("pending_profile")) and not set(ids).issubset(applicable):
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

    def benchmark_context(self, profile_id, label):
        """Independent raster benchmarks inform diagnosis without changing a verdict."""
        goal_anchors = self.profile_checks.anchors[profile_id]["gpu"]
        for row in self.games.comparisons:
            kind = row["kind"]
            if anchor_keys(row["reference"], kind) & goal_anchors and anchor_keys(row["part"], kind) & anchor_keys(label, kind):
                yield row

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
        if goal.get("game_id") and "SRC_EXP_SIM" in source_ids:
            source_ids.add("SRC_EXP_GAME")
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
                            (psu, "pcie_6pin_count"), (psu, "pcie_8pin_count"), (psu, "pcie_6plus2pin_count"),
                            (gpu, "connector_16pin_count"), (psu, "pcie_16pin_count")]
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

        return {**checks, **self.game_checks(pc, ids, goal, rules)}

    def game_checks(self, pc, ids, goal, rules):
        targets = goal.get("game_targets")
        if not targets:
            return self.legacy_game_checks(pc, ids, goal, rules)
        checks = {}
        space = []
        for target in targets:
            p = self.games.profiles[target["profile_id"]]
            if self.games.games[p["game_id"]].get("legacy"):
                legacy = dict(game_id=p["game_id"], target_level=p["level"])
                scope = self.legacy_rules(legacy)[1]
                scoped = self.legacy_game_checks(pc, ids, legacy, {k: rules[k] for k in scope if k in rules})
            else:
                rid = self.games.rule_id(p["id"])
                if rules.get(rid) != self.rules[rid]:
                    raise ValueError("MISSING_EVIDENCE")
                scoped = self.profile_checks.check(p["id"], ids, pc, free_gb=pc.get("scenario_free_gb"), target=target)
                if p.get("storage_gb"):
                    space.append(p["storage_gb"])
            label = self.games.label(p["id"])
            checks.update({f"{label} · {key}": value for key, value in scoped.items()})
        if len(space) > 1:
            disk = self.catalog["storage"].get(ids.get("storage"), {})
            checks["게임 합계 저장장치 용량"] = threshold(disk.get("capacity_gb"), sum(space))
            checks["게임 합계 설치 여유 공간"] = threshold(pc.get("scenario_free_gb"), sum(space))
        return checks

    def legacy_game_checks(self, pc, ids, goal, rules):
        game, level = goal["game_id"], goal["target_level"]
        if not game:
            return {}
        checks = {}
        cpu, gpu, ram, ssd = (self.catalog[k].get(ids[k], {}) for k in ("cpu", "gpu", "ram", "storage"))
        interface = ssd.get("interface")
        eq = lambda a, b: a == b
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
        return legacy_optimize(self, candidates, goal, rules, deadline, REPLACE, PARTS)
