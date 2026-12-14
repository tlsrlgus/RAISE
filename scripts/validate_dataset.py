"""Read-only data audit and fixture evaluator, not the application's validation tool.

Run: python -m scripts.validate_dataset
No LLM, network calls, writes, or executable instructions from CSV/JSON.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PARTS = {"cpu":"cpus", "gpu":"gpus", "board":"motherboards", "ram":"ram",
         "storage":"storage", "psu":"psus", "case":"cases"}


def load_tables(root=ROOT, *, components_only=False):
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    return {name:pd.read_csv(root / "data" / f"{name}.csv", keep_default_na=False)
            for name in manifest["tables"] if not components_only or name != "used_pcs"}


def allocate_connectors(gpu, psu):
    """Allocate 6+2 and virtual 16-pin connectors independently, once each."""
    missing6 = max(0, int(gpu["connector_6pin_count"]) - int(psu["pcie_6pin_count"]))
    missing8 = max(0, int(gpu["connector_8pin_count"]) - int(psu["pcie_8pin_count"]))
    return (missing6 + missing8 <= int(psu["pcie_6plus2pin_count"])
            and int(gpu.get("connector_16pin_count", 0)) <= int(psu.get("pcie_16pin_count", 0)))


def evaluate(tables, pc_id, upgrades=None, game=None, level="recommended", budget=None, excluded=(), *, indexes=None):
    """Independently evaluate audit examples with PASS/FAIL/UNKNOWN details.

    Scenario assumptions are accepted only within this explicitly synthetic market.
    Unreviewed comparisons stay UNKNOWN, including comparisons with newer parts.
    """
    if game not in {None, "valorant", "fortnite"} or level not in {"minimum", "recommended", "high"}:
        raise ValueError("Unsupported audit goal")
    upgrades = upgrades or {}
    if set(upgrades) - {"gpu", "ram", "storage", "psu"}:
        raise ValueError("Only GPU/RAM/storage/PSU replacement is supported")
    pc = (indexes["used_pcs"][pc_id] if indexes is not None
          else tables["used_pcs"].set_index("pc_id").loc[pc_id].to_dict())
    part = {}
    costs = [int(pc["price_krw"])]
    checks = {"availability":"PASS" if pc["availability"] == "available" else "FAIL"}
    for category, table in PARTS.items():
        pid = upgrades.get(category, pc[category + "_id"])
        if pid == "unknown":
            part[category] = None
            continue
        rows = indexes[table] if indexes is not None else tables[table].set_index(category + "_id")
        if pid not in (rows if indexes is not None else rows.index):
            raise ValueError(f"Unknown part ID: {category} {pid}")
        part[category] = rows[pid] if indexes is not None else rows.loc[pid].to_dict()
        if pid != pc[category + "_id"]:
            if category in excluded:
                checks["excluded_" + category] = "FAIL"
            if category == "psu" and part[category]["upgrade_available"] != "yes":
                checks["psu_candidate"] = "FAIL"
            costs.append(int(part[category]["price_krw"]))
    total = int(np.sum(np.asarray(costs, dtype=np.int64)))
    if budget is not None:
        checks["budget"] = "PASS" if total <= budget else "FAIL"
    cpu, board, gpu, ram, storage, psu, case = (part[k] for k in ("cpu", "board", "gpu", "ram", "storage", "psu", "case"))

    def check(name, condition):
        checks[name] = "PASS" if condition else "FAIL"

    check("socket", cpu["socket"] == board["socket"])
    check("ddr", ram["ddr_type"] == board["supported_ddr"])
    check("ram_slots", ram["module_count"] <= board["ram_slots"])
    check("ram_capacity", ram["total_gb"] <= board["max_ram_gb"])
    checks["initial_boot"] = "PASS" if pc["initial_boot_status"] == "scenario_assumed" else "UNKNOWN"
    check("psu_watt", psu["rated_w"] >= gpu["required_system_w"])
    check("gpu_connectors", allocate_connectors(gpu, psu))
    check("cpu_power", psu["eps_8pin_count"] >= 1)
    if case is None:
        checks["gpu_size"] = checks["psu_fit"] = checks["board_fit"] = "UNKNOWN"
    else:
        check("gpu_length", gpu["length_mm"] <= case["gpu_clearance_mm"])
        check("gpu_height", gpu["height_mm"] <= case["gpu_height_limit_mm"])
        check("gpu_thickness", gpu["thickness_mm"] <= case["gpu_thickness_limit_mm"])
        check("psu_fit", psu["form_factor"] == case["psu_form_factor"] and psu["depth_mm"] <= case["psu_depth_limit_mm"])
        check("board_fit", board["form_factor"] in case["supported_board_form"].split(","))
    if storage["interface"] == "NVMe":
        check("storage_fit", board["m2_slots"] >= 1 and "NVMe" in board["m2_interfaces"].split(",") and storage["form_factor"] in board["m2_form_factors"].split(","))
    else:
        check("storage_ports", board["sata_ports"] >= 1 and psu["sata_power_count"] >= 1)
        checks["storage_bay"] = "UNKNOWN" if case is None else ("PASS" if storage["form_factor"] == "2.5inch" and case["sata_25_bays"] >= 1 else "FAIL")
    if game:
        support = tables["game_hardware_support"]
        for category in ("cpu", "gpu"):
            pid = upgrades.get(category, pc[category + "_id"])
            row = support[(support.game_id == game) & (support.target_level == level) & (support.part_id == pid)]
            checks[category + "_game"] = "UNKNOWN" if len(row) != 1 else row.iloc[0]["status"]
        required_ram = 4 if game == "valorant" else (8 if level == "minimum" else 16)
        check("game_ram", ram["total_gb"] >= required_ram)
        if game == "valorant" or level != "minimum":
            required_vram = 1 if game == "valorant" else (8 if level == "high" else 2)
            check("game_vram", gpu["vram_gb"] >= required_vram)
        if game == "fortnite" and level != "minimum":
            check("game_storage", storage["interface"] == "NVMe")
        if game == "valorant" or (game == "fortnite" and level == "recommended"):
            check("directx", gpu["directx_major"] >= 11)
        if pc["os"] == "unknown" or pc["os_arch"] == "unknown":
            checks["os"] = "UNKNOWN"
        else:
            valid_os = pc["os"] in {"Windows 10", "Windows 11", "Windows 10 Enterprise"} and pc["os_arch"] == "x64"
            check("os", valid_os)
            if pc["os"] in {"Windows 10", "Windows 10 Enterprise"}:
                minimum_build = 19041 if game == "valorant" else (19044 if pc["os"] == "Windows 10 Enterprise" else 19045)
                checks["os_build"] = "UNKNOWN" if pc["os_build"] == "unknown" else ("PASS" if int(pc["os_build"]) >= minimum_build else "FAIL")
            if game == "valorant" and pc["os"] == "Windows 11":
                for field, required in (("tpm_enabled", "yes"), ("tpm_version", "2.0"), ("secure_boot", "yes")):
                    checks[field] = "UNKNOWN" if pc[field] == "unknown" else ("PASS" if pc[field] == required else "FAIL")
        if game == "valorant":
            isa = cpu["instruction_support"]
            checks["instruction_support"] = "UNKNOWN" if isa == "unknown" else ("PASS" if set(isa.split(",")) & {"SSE4.2", "AVX", "AVX2"} else "FAIL")
    status = "FAIL" if "FAIL" in checks.values() else ("UNKNOWN" if "UNKNOWN" in checks.values() else "PASS")
    return dict(status=status, total_krw=total, checks=checks, scope="synthetic_dataset_only")


def audit(root=ROOT, *, tables=None):
    if tables is None:
        tables = load_tables(root)
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    errors = []
    source_ids = set(tables["sources"].source_id)
    for name, frame in tables.items():
        spec = manifest["tables"][name]
        if list(frame.columns) != spec["columns"] or len(frame) != spec["rows"]:
            errors.append(f"{name}: manifest schema/count mismatch")
        if frame[spec["primary_key"]].duplicated().any() or frame.eq("").any().any():
            errors.append(f"{name}: duplicate ID or empty value")
        for col in frame:
            if col.endswith("source_id") and not frame[col].isin(source_ids).all():
                errors.append(f"{name}.{col}: broken source reference")
            if col.endswith(("_krw", "_mm", "_gb", "_w", "_count", "_slots", "_ports", "_bays", "_mts")):
                known = frame.loc[frame[col] != "unknown", col]
                numeric = pd.to_numeric(known, errors="coerce")
                if numeric.isna().any() or (numeric < 0).any() or (numeric % 1 != 0).any():
                    errors.append(f"{name}.{col}: invalid nonnegative integer")
    pcs = tables.get("used_pcs")
    if pcs is not None:
        for category, name in PARTS.items():
            col = category + "_id"
            known = pcs[col] != "unknown"
            if not pcs.loc[known, col].isin(tables[name][col]).all():
                errors.append(f"used_pcs.{col}: broken reference")
    ram = tables["ram"]
    if (ram.total_gb != ram.module_count * ram.module_gb).any():
        errors.append("ram: inconsistent kit capacity")
    for path, digest in manifest["sha256"].items():
        if pcs is None and path == "data/used_pcs.csv":
            continue
        if hashlib.sha256((root / path).read_bytes()).hexdigest() != digest:
            errors.append(f"{path}: hash mismatch")
    initial_unknown = []
    if pcs is not None:
        # One snapshot per audit. A price or inventory update always rebuilds these indexes.
        keys = {name: category + "_id" for category, name in PARTS.items()}
        keys["used_pcs"] = "pc_id"
        indexes = {name: tables[name].set_index(key).to_dict("index") for name, key in keys.items()}
        for pc_id in pcs.pc_id:
            result = evaluate(tables, pc_id, indexes=indexes)
            failures = [name for name, status in result["checks"].items() if status == "FAIL" and name != "availability"]
            if failures:
                errors.append(f"{pc_id}: initial hardware mismatch {failures}")
            if "UNKNOWN" in result["checks"].values():
                initial_unknown.append(pc_id)
    support = tables["game_hardware_support"]
    # The legacy matrix covers the game/profile pairs defined in the reviewed rules.
    pairs = {(scope["game_id"], scope["target_level"]) for rule in json.loads(
        (root / "knowledge/rules.json").read_text(encoding="utf-8"))["rules"]
             if {"game_id", "target_level"} <= (scope := rule["applicability"]).keys()}
    expected_rows = len(pairs) * (len(tables["cpus"]) + len(tables["gpus"]))
    catalog_ids = {kind: set(tables[name][kind + "_id"]) for kind, name in PARTS.items()}
    if len(support) != expected_rows or support.duplicated(["game_id", "target_level", "part_type", "part_id"]).any():
        errors.append("game_hardware_support: incomplete or duplicate matrix")
    for row in support.to_dict("records"):
        if ((row["game_id"], row["target_level"]) not in pairs
                or row["part_id"] not in catalog_ids.get(row["part_type"], ())
                or row["status"] not in {"PASS", "FAIL", "UNKNOWN"}):
            errors.append("game_hardware_support: invalid part/status")
    rules = json.loads((root / "knowledge/rules.json").read_text(encoding="utf-8"))["rules"]
    if len({r["rule_id"] for r in rules}) != len(rules):
        errors.append("rules: duplicate ID")
    for rule in rules:
        if rule["source_id"] not in source_ids or not {"rule_id", "source_id", "location", "subject", "applicability", "field", "operator", "value", "unit"}.issubset(rule):
            errors.append("rules: missing metadata or broken source")
    from rescue_games import GameLibrary
    try:
        games = GameLibrary(root)
        game_counts = {"games": len(games.games), "profiles": len(games.profiles),
                       "alias_keys": len(games.aliases)}
    except (ValueError, KeyError, TypeError) as exc:
        errors.append(f"games: {exc}")
        game_counts = {}
    return dict(game_counts=game_counts, dataset_version=manifest["dataset_version"], tables={n:len(t) for n,t in tables.items()},
                available_pcs=int(pcs.availability.eq("available").sum()) if pcs is not None else None,
                initial_hardware_unknown=initial_unknown, errors=errors)


if __name__ == "__main__":
    result = audit()
    from rescue_build import AssemblyMarket
    try:
        assembly = AssemblyMarket(ROOT)
        listing_counts = {kind: int(assembly.offers.kind.eq(kind).sum()) for kind in assembly.slots}
        assembly_counts = {"version": assembly.version, "listings": listing_counts,
                           "cpu_board_pairs": len(assembly.bios_support), "cpu_cooler_pairs": len(assembly.cooling_support)}
        empty = [kind for kind, count in listing_counts.items() if not count]
        if empty:
            result["errors"].append(f"assembly: no listings for {', '.join(empty)}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result["errors"].append(f"assembly: {exc}")
        assembly_counts = {}
    result["assembly"] = assembly_counts
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(1 if result["errors"] else 0)
