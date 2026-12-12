"""Offline, deterministic PC RESCUE dataset builder. Importing never writes files."""
from __future__ import annotations

import argparse
import shutil
import csv
import hashlib
import json
from pathlib import Path
import random

VERSION, DATE, SEED = "2.0.0", "2026-12-11", 20261211
ROOT = Path(__file__).resolve().parent


def records(columns, rows):
    keys = columns.split()
    result = []
    for row in rows:
        if len(row) != len(keys):
            raise ValueError(f"Column count mismatch: {row}")
        result.append(dict(zip(keys, row)))
    return result


def make_dataset():
    sources = []

    def source(sid, title, url, location, kind="manufacturer"):
        sources.append(dict(source_id=sid, title=title, url=url, location=location,
                            checked_date=DATE, source_kind=kind,
                            usage_status="independent_factual_summary_no_original_files",
                            note="독립 작성 사실 요약 및 링크만 수록. 원문·표·PDF·이미지 재배포 없음. 이용 허가를 받았다는 의미가 아님."))

    source("SRC_SCENARIO", "PC RESCUE 가상 시장 조건", "data/README.md", "가상 조건과 식별자", "synthetic")
    source("SRC_POLICY", "PC RESCUE 판정 정책", "data/README.md", "성능 비교 및 판정 정책", "project_policy")
    source("SRC_VAL", "Riot VALORANT PC specs", "https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs", "Specs table; Windows Requirements", "game_publisher")
    source("SRC_FN", "Epic Fortnite PC requirements", "https://www.epicgames.com/help/c-34254770/c-5719357839387/a16548002", "Minimum; Recommended; Epic Quality Presets", "game_publisher")
    board_rows = [
        ("MB01", "MSI B450M PRO-VDH MAX", "AM4", 4, 128, 1, "SRC_MB_MSI", "https://www.msi.com/Motherboard/B450M-PRO-VDH-MAX/Specification", "unknown"),
        ("MB02", "ASUS PRIME B550M-A", "AM4", 4, 128, 2, "SRC_MB_ASUS", "https://www.asus.com/motherboards-components/motherboards/prime/prime-b550m-a/techspec/", "unknown"),
        ("MB03", "GIGABYTE H610M H DDR4", "LGA1700", 2, 64, 1, "SRC_MB_GB", "https://www.gigabyte.com/Motherboard/H610M-H-DDR4-rev-10/sp", "1.0"),
        ("MB04", "ASRock B660M Pro RS", "LGA1700", 4, 128, 2, "SRC_MB_ASR", "https://www.asrock.com/mb/Intel/B660M%20Pro%20RS/index.asp#Specification", "unknown"),
    ]
    boards = []
    for bid, name, socket, slots, maximum, m2, sid, url, rev in board_rows:
        source(sid, name, url, "CPU; Memory; Storage; Expansion Slots")
        boards.append(dict(board_id=bid, exact_model=name, socket=socket, supported_ddr="DDR4",
                           ram_slots=slots, max_ram_gb=maximum, m2_slots=m2,
                           m2_interfaces="NVMe" if bid == "MB03" else "NVMe,SATA", m2_form_factors="M.2_2280", sata_ports=4,
                           form_factor="Micro-ATX", revision=rev, source_id=sid))
    source("SRC_CPU_AMD", "AMD Ryzen 3000 and 5000 series", "https://www.amd.com/content/dam/amd/en/documents/products/processors/ryzen/5000/amd-ryzen-5000-datasheet.pdf", "p.2 model table (3600; 5600; 3700X)")
    source("SRC_CPU_2600X", "Ryzen 5 2600X specifications", "https://www.notebookcheck.net/AMD-Ryzen-5-2600X-SoC-Benchmarks-and-Specs.301000.0.html", "Socket; Features; 64 Bit (not benchmark scores)", "technical_reference")
    cpus = records("cpu_id model socket instruction_support source_id socket_source_id", [
        ("CPU03", "AMD Ryzen 5 3600", "AM4", "unknown", "SRC_CPU_AMD", "SRC_MB_MSI"),
        ("CPU04", "AMD Ryzen 5 5600", "AM4", "unknown", "SRC_CPU_AMD", "SRC_MB_ASUS"),
        ("CPU09", "AMD Ryzen 5 2600X", "AM4", "SSE4.2,AVX2", "SRC_CPU_2600X", "SRC_CPU_2600X"),
        ("CPU10", "AMD Ryzen 7 3700X", "AM4", "unknown", "SRC_CPU_AMD", "SRC_MB_ASUS"),
    ])
    for cid, model, sku, slug in [
        ("CPU06", "Intel Core i5-12400F", "134587", "intel-core-i512400f-processor-18m-cache-up-to-4-40-ghz"),
        ("CPU07", "Intel Core i3-12100F", "132223", "intel-core-i312100f-processor-12m-cache-up-to-4-30-ghz"),
        ("CPU08", "Intel Core i7-12700F", "134592", "intel-core-i712700f-processor-25m-cache-up-to-4-90-ghz"),
    ]:
        sid = "SRC_" + cid
        source(sid, model, f"https://www.intel.com/content/www/us/en/products/sku/{sku}/{slug}/specifications.html", "Package Specifications; Instruction Set Extensions")
        cpus.append(dict(cpu_id=cid, model=model, socket="LGA1700", instruction_support="SSE4.2,AVX2", source_id=sid, socket_source_id=sid))
    gpu_rows = [
        ("GPU01", "GeForce-GT-1030-2G-LP-OC", "GeForce GT 1030", 2, 159, 69, 19, 3, 300, 0, 0, 30000),
        ("GPU02", "GeForce-GTX-1050-Ti-GAMING-X-4G", "GeForce GTX 1050 Ti", 4, 229, 131, 39, 3, 300, 1, 0, 50000),
        ("GPU03", "GeForce-GTX-1650-D6-VENTUS-XS-OCV1", "GeForce GTX 1650", 4, 179, 115, 42, 3, 300, 1, 0, 55000),
        ("GPU04", "GeForce-GTX-1660-SUPER-VENTUS-XS-OC", "GeForce GTX 1660 SUPER", 6, 204, 128, 42, 3, 450, 0, 1, 60000),
        ("GPU05", "Radeon-RX-6600-MECH-2X-8G", "Radeon RX 6600", 8, 235, 125, 46, 4, 500, 0, 1, 110000),
        ("GPU06", "GeForce-RTX-2060-VENTUS-6G-OC", "GeForce RTX 2060", 6, 226, 128, 41, 3, 500, 0, 1, 120000),
        ("GPU07", "GeForce-RTX-3060-VENTUS-2X-12G-OC", "GeForce RTX 3060", 12, 235, 124, 42, 4, 550, 0, 1, 140000),
        ("GPU08", "GeForce-RTX-3060-Ti-VENTUS-2X-OC", "GeForce RTX 3060 Ti", 8, 232, 124, 52, 4, 600, 0, 2, 180000),
        ("GPU09", "Radeon-RX-6700-XT-MECH-2X-12G-OC", "Radeon RX 6700 XT", 12, 247, 131, 51, 4, 650, 0, 2, 210000),
        ("GPU10", "GeForce-RTX-4060-VENTUS-2X-BLACK-8G-OC", "GeForce RTX 4060", 8, 199, 120, 41, 4, 550, 0, 1, 250000),
        ("GPU11", "GTX-960-GAMING-2G", "GeForce GTX 960", 2, 267, 139, 36, 3, 400, 0, 1, 45000),
        ("GPU12", "GeForce-RTX-3070-VENTUS-2X-OC", "GeForce RTX 3070", 8, 232, 124, 52, 4, 650, 0, 2, 220000),
    ]
    gpus = []
    source("SRC_GPU01_POWER", "MSI GT 1030 launch models: auxiliary power", "https://www.tomshardware.com/news/msi-gt-1030-graphics-cards%2C34472.html", "MSI GDDR5 GT 1030 launch family: no external power", "technical_reference")
    for gid, sku, chip, vram, length, height, thick, gen, watts, six, eight, price in gpu_rows:
        source("SRC_" + gid, "MSI " + sku, f"https://www.msi.com/Graphics-Card/{sku}/Specification", "Memory; Card Dimension; Interface; Recommended PSU; Power connectors; DirectX")
        gpus.append(dict(gpu_id=gid, exact_model="MSI " + sku.replace("-", " "), manufacturer="MSI", sku=sku,
                         gpu_chip=chip, vram_gb=vram, length_mm=length, height_mm=height,
                         thickness_mm=thick, pcie_generation=gen, required_system_w=watts,
                         connector_6pin_count=six, connector_8pin_count=eight, directx_major=12,
                         price_krw=price, spec_kind="manufacturer_spec", source_id="SRC_" + gid,
                         connector_source_id="SRC_GPU01_POWER" if gid == "GPU01" else "SRC_" + gid))
    ram_rows = [
        ("RAM01", "KVR26N19S8/8", "DDR4", 1, 8, 2666, 15000),
        ("RAM02", "KVR26N19S8/8", "DDR4", 2, 8, 2666, 25000),
        ("RAM03", "KVR32N22S8/8", "DDR4", 2, 8, 3200, 30000),
        ("RAM04", "KVR32N22D8/16", "DDR4", 2, 16, 3200, 55000),
        ("RAM05", "KVR32N22S8/8", "DDR4", 4, 8, 3200, 50000),
        ("RAM06", "KVR48U40BS6-8", "DDR5", 2, 8, 4800, 45000),
        ("RAM07", "KVR32N22D8/16", "DDR4", 1, 16, 3200, 28000),
        ("RAM08", "KVR26N19S8/8", "DDR4", 1, 8, 2666, 12000),
    ]
    rams = []
    for model in dict.fromkeys(r[1] for r in ram_rows):
        source("SRC_RAM_" + model.replace("/", "_").replace("-", "_"), "Kingston " + model,
               "https://www.kingston.com/datasheets/" + model.replace("/", "_") + ".pdf", "p.1 module capacity; DDR; speed")
    for rid, model, ddr, count, size, speed, price in ram_rows:
        rams.append(dict(ram_id=rid, model=f"Kingston {model} x{count}", module_model=model,
                         ddr_type=ddr, total_gb=count * size, module_count=count, module_gb=size,
                         speed_mts=speed, price_krw=price, kit_kind="scenario_bundle_of_identical_modules",
                         source_id="SRC_RAM_" + model.replace("/", "_").replace("-", "_")))
    source("SRC_SSD_SATA", "Kingston A400", "https://www.kingston.com/datasheets/SA400S37_en.pdf", "p.2 Specifications; part numbers")
    source("SRC_SSD_NVME", "Kingston NV2", "https://www.kingston.com/datasheets/SNV2S_en.pdf", "p.2 Specifications; part numbers")
    storage = records("storage_id model interface form_factor capacity_gb price_krw source_id", [
        ("SSD01", "Kingston SA400S37/240G", "SATA", "2.5inch", 240, 20000, "SRC_SSD_SATA"),
        ("SSD02", "Kingston SA400S37/480G", "SATA", "2.5inch", 480, 35000, "SRC_SSD_SATA"),
        ("SSD03", "Kingston SNV2S/500G", "NVMe", "M.2_2280", 500, 40000, "SRC_SSD_NVME"),
        ("SSD04", "Kingston SNV2S/1000G", "NVMe", "M.2_2280", 1000, 65000, "SRC_SSD_NVME"),
        ("SSD05", "Kingston SNV2S/250G", "NVMe", "M.2_2280", 250, 30000, "SRC_SSD_NVME"),
        ("SSD06", "Kingston SA400S37/120G", "SATA", "2.5inch", 120, 12000, "SRC_SSD_SATA"),
    ])
    psus = []
    for pid, model, watts, form, combo, price, kind, depth, sata in [
        ("PSU01", "unknown", 350, "ATX", 0, 20000, "synthetic_profile", 140, 5),
        ("PSU02", "MSI MAG A500DN", 500, "ATX", 2, 35000, "manufacturer_spec", 150, 5),
        ("PSU03", "MSI MAG A550BN", 550, "ATX", 2, 45000, "manufacturer_spec", 140, 5),
        ("PSU04", "MSI MAG A650BN", 650, "ATX", 2, 50000, "manufacturer_spec", 140, 5),
        ("PSU05", "MSI MAG A750BN PCIE5", 750, "ATX", 2, 60000, "manufacturer_spec", 140, 5),
        ("PSU06", "Corsair CV450 CP-9020209-NA", 450, "ATX", 2, 42000, "manufacturer_spec", 125, 6),
        ("PSU07", "unknown", 300, "TFX", 0, 25000, "synthetic_profile", 175, 5),
    ]:
        sid = "SRC_SCENARIO"
        if pid in {"PSU02", "PSU03", "PSU04", "PSU05"}:
            sid = "SRC_" + pid
            source(sid, model, "https://www.msi.com/Power-Supply/" + model[4:].replace(" ", "-") + "/Specification", "Power Watt; connectors; Dimensions")
        elif pid == "PSU06":
            sid = "SRC_PSU06"
            source(sid, model, "https://www.corsair.com/ww/it/p/psu/cp-9020209-na/cv-series-cv450-450-watt-80-plus-bronze-certified-psu-cp-9020209-na", "CV450 DC cable list; Tech Specs")
        psus.append(dict(psu_id=pid, exact_model=model,
                         display_name=model if kind == "manufacturer_spec" else f"가상 {form} {watts}W·GPU 보조전원 없음",
                         rated_w=watts, form_factor=form, depth_mm=depth, pcie_6pin_count=0,
                         pcie_8pin_count=0, pcie_6plus2pin_count=combo,
                         eps_8pin_count=2 if pid == "PSU05" else 1, sata_power_count=sata,
                         price_krw=price, spec_kind=kind,
                         upgrade_available="yes" if kind == "manufacturer_spec" else "no", source_id=sid))
    cases = []
    for cid, name, length, height, thick, form, depth in [
        ("CASE01", "가상 슬림 장착 조건", 220, 145, 40, "TFX", 180),
        ("CASE02", "가상 M-ATX 장착 조건", 270, 150, 50, "ATX", 180),
        ("CASE03", "가상 미들타워 장착 조건", 320, 160, 65, "ATX", 180),
        ("CASE04", "가상 소형 큐브 장착 조건", 245, 145, 45, "ATX", 150),
    ]:
        cases.append(dict(case_id=cid, model="unknown", display_name=name, spec_kind="synthetic_profile",
                          gpu_clearance_mm=length, gpu_height_limit_mm=height, gpu_thickness_limit_mm=thick,
                          gpu_bracket_support="full_height,low_profile", psu_form_factor=form,
                          psu_depth_limit_mm=depth, supported_board_form="Micro-ATX", sata_25_bays=1, source_id="SRC_SCENARIO"))
    tables = dict(cpus=cpus, gpus=gpus, ram=rams, storage=storage, psus=psus, motherboards=boards, cases=cases)
    index = {name: {r[next(iter(r))]: r for r in rows} for name, rows in tables.items()}

    def fits(gid, pid, cid):
        g, p, c = index["gpus"][gid], index["psus"][pid], index["cases"][cid]
        return (g["length_mm"] <= c["gpu_clearance_mm"] and g["height_mm"] <= c["gpu_height_limit_mm"]
                and g["thickness_mm"] <= c["gpu_thickness_limit_mm"] and p["rated_w"] >= g["required_system_w"]
                and p["pcie_6plus2pin_count"] >= g["connector_6pin_count"] + g["connector_8pin_count"]
                and p["form_factor"] == c["psu_form_factor"] and p["depth_mm"] <= c["psu_depth_limit_mm"])

    fixed = [
        (180000, "CPU10", "GPU01", "MB01", "RAM01", "SSD02", "PSU01", "CASE03", "gpu_ram_ssd_psu_upgrade"),
        (240000, "CPU10", "GPU02", "MB01", "RAM03", "SSD03", "PSU02", "CASE03", "gpu_upgrade"),
        (320000, "CPU10", "GPU11", "MB01", "RAM03", "SSD03", "PSU02", "CASE03", "keep_build"),
        (210000, "CPU09", "GPU01", "MB01", "RAM03", "SSD03", "PSU07", "CASE01", "fixed_case_limit"),
        (220000, "CPU10", "GPU01", "MB02", "RAM03", "SSD04", "PSU01", "CASE02", "gpu_psu_upgrade"),
        (200000, "CPU07", "GPU01", "MB03", "RAM08", "SSD06", "PSU01", "CASE04", "two_dimm_slots"),
        (230000, "CPU10", "GPU11", "MB01", "RAM03", "SSD03", "PSU02", "CASE02", "unknown_os_security"),
        (250000, "CPU09", "GPU02", "MB01", "RAM03", "SSD04", "PSU03", "CASE03", "valorant_reference_cpu_gpu"),
        (260000, "CPU10", "GPU11", "MB02", "RAM02", "SSD02", "PSU02", "CASE02", "nvme_upgrade"),
        (245000, "CPU09", "GPU02", "MB01", "RAM02", "SSD02", "PSU02", "CASE03", "windows10_reference_build"),
    ]
    pcs = []

    def add_pc(values, os_name="Windows 11", availability="available"):
        price, cpu, gpu, board, ram, drive, psu, case, scenario = values
        missing = os_name == "unknown"
        pcs.append(dict(pc_id=f"PC{len(pcs)+1:03d}", price_krw=price, cpu_id=cpu, gpu_id=gpu,
                        board_id=board, ram_id=ram, storage_id=drive, psu_id=psu, case_id=case,
                        os=os_name, os_build="unknown" if missing else ("19045" if os_name == "Windows 10" else "26100"),
                        os_arch="unknown" if missing else "x64", tpm_enabled="unknown" if missing else "yes",
                        tpm_version="unknown" if missing else "2.0", secure_boot="unknown" if missing else "yes",
                        free_storage_gb="unknown", availability=availability, scenario_note=scenario,
                        scenario_source_id="SRC_SCENARIO", initial_boot_status="scenario_assumed",
                        installed_bios="unknown", case_identity_status="scenario_only"))

    for i, row in enumerate(fixed, 1):
        add_pc(row, "unknown" if i == 7 else ("Windows 10" if i == 10 else "Windows 11"))
    rng = random.Random(SEED)
    pairs = [("CPU03", "MB01"), ("CPU03", "MB02"), ("CPU04", "MB01"), ("CPU04", "MB02"),
             ("CPU09", "MB01"), ("CPU10", "MB01"), ("CPU10", "MB02"),
             ("CPU06", "MB03"), ("CPU07", "MB03"), ("CPU08", "MB04")]
    for i in range(11, 36):
        cpu, board = rng.choice(pairs)
        case = rng.choice(["CASE02", "CASE03", "CASE04"])
        gpu, psu = rng.choice([(g, p) for g in index["gpus"] for p in index["psus"] if fits(g, p, case)])
        add_pc((rng.randrange(230000, 420000, 10000), cpu, gpu, board,
                rng.choice(["RAM01", "RAM02", "RAM03", "RAM04"]), rng.choice(list(index["storage"])),
                psu, case, "seeded_normal_build"), rng.choice(["Windows 11", "Windows 10", "unknown"]),
               "sold_out" if i in {18, 29} else "available")
    pcs[10] = {**pcs[9], "pc_id": "PC011", "scenario_note": "tie_with_PC010"}
    pcs[-1].update(case_id="unknown", case_identity_status="unknown", initial_boot_status="unverified", scenario_note="unknown_case_identity")
    tables["used_pcs"] = pcs
    support = []
    for game in ("valorant", "fortnite"):
        for level in ("minimum", "recommended", "high"):
            for category, rows in (("cpu", cpus), ("gpu", gpus)):
                for part in rows:
                    pid = part[f"{category}_id"]
                    passing = (game == "valorant" and ((category == "cpu" and pid == "CPU09") or (category == "gpu" and pid == "GPU02"))) or (game == "fortnite" and ((category == "cpu" and pid == "CPU10") or (category == "gpu" and (pid in {"GPU09", "GPU12"} or (pid == "GPU11" and level != "high")))))
                    support.append(dict(support_id=f"SUP_{game}_{level}_{pid}", game_id=game, target_level=level,
                                        part_type=category, part_id=pid, status="PASS" if passing else "UNKNOWN",
                                        basis="publisher_reference_or_higher_profile_same_game" if passing else "no_reviewed_game_comparison",
                                        source_id="SRC_VAL" if game == "valorant" else "SRC_FN", policy_source_id="SRC_POLICY"))
    tables["game_hardware_support"] = support
    tables["sources"] = sources
    return tables


def make_rules():
    rules = []

    def add(rid, sid, location, subject, field, op, value, unit, app):
        rules.append(dict(rule_id=rid, source_id=sid, location=location, subject=subject, applicability=app,
                          field=field, operator=op, value=value, unit=unit, review_status="source_checked",
                          reviewer="Codex", checked_date=DATE))

    for game, sid in (("valorant", "SRC_VAL"), ("fortnite", "SRC_FN")):
        for level in ("minimum", "recommended", "high"):
            app = dict(game_id=game, target_level=level)
            pre = f"RULE_{game.upper()}_{level.upper()}"
            for part in ("cpu", "gpu"):
                add(pre + "_" + part.upper(), sid, "Specs table / profile", part, part + "_id", "reviewed_support", "game_hardware_support.csv", "id", app)
            add(pre + "_RAM", sid, "RAM / Memory", "ram", "total_gb", ">=", 4 if game == "valorant" else (8 if level == "minimum" else 16), "GB", app)
            if game == "valorant" or level != "minimum":
                add(pre + "_VRAM", sid, "Video Memory / discrete graphics note", "gpu", "vram_gb", ">=", 1 if game == "valorant" else (8 if level == "high" else 2), "GB", app)
            if game == "fortnite" and level != "minimum":
                add(pre + "_SSD", sid, "Hard Drive", "storage", "interface", "==", "NVMe", "interface", app)
    for rid, sid, subject, field, op, val, unit, app in [
        ("RULE_VAL_OS", "SRC_VAL", "pc", "os,os_build,os_arch,tpm_enabled,tpm_version,secure_boot", "valorant_os", {"windows10_min_build":19041,"windows11_tpm":"2.0","windows11_secure_boot":True}, "mixed", {"game_id":"valorant"}),
        ("RULE_VAL_ISA", "SRC_VAL", "cpu", "instruction_support", "contains_any", ["SSE4.2","AVX","AVX2"], "instruction", {"game_id":"valorant"}),
        ("RULE_VAL_DX", "SRC_VAL", "gpu", "directx_major", ">=", 11, "version", {"game_id":"valorant"}),
        ("RULE_FN_OS", "SRC_FN", "pc", "os,os_build,os_arch", "fortnite_os", {"minimum_windows10_build":19045,"enterprise_21h2_build":19044}, "mixed", {"game_id":"fortnite"}),
        ("RULE_FN_DX", "SRC_FN", "gpu", "directx_major", ">=", 11, "version", {"game_id":"fortnite","target_level":"recommended"}),
        ("RULE_HW_CPU_SOCKET", "SRC_POLICY", "cpu,motherboard", "socket", "equal_fields", None, "socket", {"scope":"all_builds"}),
        ("RULE_HW_CPU_BOOT", "SRC_SCENARIO", "pc", "initial_boot_status", "scenario_boot_evidence", "scenario_assumed", "status", {"scope":"fixed_cpu_board"}),
        ("RULE_HW_DDR", "SRC_POLICY", "ram,motherboard", "ddr_type,supported_ddr", "equal_fields", None, "DDR", {"scope":"all_builds"}),
        ("RULE_HW_RAM_SLOT", "SRC_POLICY", "ram,motherboard", "module_count,ram_slots", "left_lte_right", None, "count", {"scope":"all_builds"}),
        ("RULE_HW_RAM_CAPACITY", "SRC_POLICY", "ram,motherboard", "total_gb,max_ram_gb", "left_lte_right", None, "GB", {"scope":"all_builds"}),
        ("RULE_HW_SSD", "SRC_POLICY", "storage,motherboard,case", "interface,form_factor", "storage_fit", None, "interface", {"scope":"all_builds"}),
        ("RULE_HW_GPU_SIZE", "SRC_POLICY", "gpu,case", "length_mm,height_mm,thickness_mm", "dimensions_fit", None, "mm", {"scope":"all_builds"}),
        ("RULE_HW_PSU_WATT", "SRC_POLICY", "gpu,psu", "required_system_w,rated_w", "left_lte_right", None, "W", {"scope":"all_builds"}),
        ("RULE_HW_PSU_CONN", "SRC_POLICY", "gpu,psu", "connector_counts", "allocate_connectors_once", None, "count", {"scope":"all_builds"}),
        ("RULE_HW_PSU_FORM", "SRC_POLICY", "psu,case", "form_factor,depth_mm", "psu_fit", None, "mixed", {"scope":"all_builds"}),
    ]:
        add(rid, sid, "Source section and product-specific source_id; see data policy", subject, field, op, val, unit, app)
    return {"dataset_version":VERSION, "rules":rules, "note":"데이터 원본. 앱의 세션별 검색 근거 등록·도구 입력 검증은 별도 개발 단계. 프로젝트 정책은 제조사 개별 수치와 함께 사용."}


def build(output: Path, *, baseline=False):
    """Reproduce the approved snapshot, or explicitly recreate the small teaching baseline."""
    if not baseline:
        manifest = json.loads((ROOT / "data/manifest.json").read_text(encoding="utf-8"))
        if output.resolve() != ROOT:
            for section in ("data", "knowledge", "docs"):
                shutil.copytree(ROOT / section, output / section, dirs_exist_ok=True)
        return manifest
    if output.resolve() == ROOT:
        raise ValueError("Choose a separate --output for the legacy baseline")
    tables = make_dataset()
    for directory in ("data", "knowledge"):
        (output / directory).mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with (output / "data" / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    rules_path = output / "knowledge" / "rules.json"
    rules_path.write_text(json.dumps(make_rules(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    generated = sorted([output / "data" / f"{name}.csv" for name in tables] + [rules_path])
    manifest = dict(dataset_version=VERSION, generated_date=DATE, seed=SEED, synthetic_prices=True,
                    scope="teaching_simulation_not_real_purchase_advice",
                    tables={name:{"rows":len(rows), "primary_key":next(iter(rows[0])), "columns":list(rows[0])} for name, rows in tables.items()},
                    sha256={p.relative_to(output).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in generated})
    (output / "data" / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--baseline", action="store_true", help="Generate the original small dataset in a separate directory")
    args = parser.parse_args()
    manifest = build(args.output.resolve(), baseline=args.baseline)
    print(f"dataset {VERSION}: {sum(t['rows'] for t in manifest['tables'].values())} rows written")
