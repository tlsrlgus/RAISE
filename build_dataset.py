import os
import random
import pandas as pd

os.makedirs("data", exist_ok=True)
os.makedirs("docs", exist_ok=True)

# 1. 출처 기록 (data/sources.csv)
sources = [
    ["SRC_VAL", "Riot Games VALORANT PC 요구 사양", "https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs", "Minimum/Recommended/High Specs 표", "2026-12-11", "사실 요약 사용", "최소·권장·고사양 및 TPM 2.0/Secure Boot 조건"],
    ["SRC_FN", "Epic Games Fortnite PC 요구 사양", "https://www.epicgames.com/help/c-34254770/c-5719357839387/a16548002", "System Requirements 본문", "2026-12-11", "사실 요약 사용", "최소·권장·에픽 사양 및 DX11/12, SSD 권장"],
    ["SRC_MB_MSI", "MSI B450M PRO-VDH MAX 공식 사양", "https://www.msi.com/Motherboard/B450M-PRO-VDH-MAX/Specification", "Memory / Slots / Storage 탭", "2026-12-11", "사실 요약 사용", "AM4, DDR4 4슬롯 최대 128GB, M.2 1개, PCIe 3.0 x16"],
    ["SRC_MB_ASUS", "ASUS PRIME B550M-A 공식 사양", "https://www.asus.com/motherboards-components/motherboards/prime/prime-b550m-a/techspec/", "Tech Specs 표", "2026-12-11", "사실 요약 사용", "AM4, DDR4 4슬롯 최대 128GB, M.2 2개, PCIe 4.0 x16"],
    ["SRC_MB_GB", "GIGABYTE H610M H DDR4 공식 사양", "https://www.gigabyte.com/Motherboard/H610M-H-DDR4-rev-10/sp", "Specification 표", "2026-12-11", "사실 요약 사용", "LGA1700, DDR4 2슬롯 최대 64GB, M.2 1개"],
    ["SRC_MB_ASR", "ASRock B660M Pro RS 공식 사양", "https://www.asrock.com/mb/Intel/B660M%20Pro%20RS/index.asp#Specification", "Specification 표", "2026-12-11", "사실 요약 사용", "LGA1700, DDR4 4슬롯 최대 128GB, M.2 2개"],
    ["SRC_GPU_SPEC", "NVIDIA / AMD 공식 그래픽카드 기술 사양", "https://www.nvidia.com/ko-kr/geforce/graphics-cards/", "제품별 Specs(권장 파워/길이/보조전원)", "2026-12-11", "사실 요약 사용", "가상 가격은 시나리오용 모의 데이터"],
    ["SRC_PSU_CASE", "ATX 파워 및 케이스 표준 규격 가이드", "https://www.intel.com/content/www/us/en/products/docs/design-guides/atx-power-supply.html", "ATX 규격 및 GPU 클리어런스 기준", "2026-12-11", "사실 요약 사용", "정격 출력 및 PCIe 8핀 커넥터 기준"]
]
pd.DataFrame(sources, columns=["source_id", "title", "url", "location", "checked_date", "usage_status", "note"]).to_csv("data/sources.csv", index=False, encoding="utf-8-sig")

# 2. CPU (data/cpus.csv)
cpus = [
    ["CPU01", "Intel Core i3-8100", "LGA1151", "AVX2,SSE4.2", 1, "SRC_VAL"],
    ["CPU02", "AMD Ryzen 3 3100", "AM4", "AVX2,SSE4.2", 2, "SRC_VAL"],
    ["CPU03", "AMD Ryzen 5 3600", "AM4", "AVX2,SSE4.2", 2, "SRC_FN"],
    ["CPU04", "AMD Ryzen 5 5600", "AM4", "AVX2,SSE4.2", 3, "SRC_FN"],
    ["CPU05", "Intel Core i5-10400F", "LGA1200", "AVX2,SSE4.2", 2, "SRC_FN"],
    ["CPU06", "Intel Core i5-12400F", "LGA1700", "AVX2,SSE4.2", 3, "SRC_FN"],
    ["CPU07", "Intel Core i3-12100F", "LGA1700", "AVX2,SSE4.2", 2, "SRC_VAL"],
    ["CPU08", "Intel Core i7-12700F", "LGA1700", "AVX2,SSE4.2", 3, "SRC_FN"]
]
pd.DataFrame(cpus, columns=["cpu_id", "model", "socket", "instruction_support", "perf_tier", "source_id"]).to_csv("data/cpus.csv", index=False, encoding="utf-8-sig")

# 3. GPU (data/gpus.csv)
gpus = [
    ["GPU01", "NVIDIA GeForce GT 1030 2GB", 2, 150, 1, "PCIe 3.0", 300, "none", 0, "DX12", 1, 30000, "SRC_GPU_SPEC"],
    ["GPU02", "NVIDIA GeForce GTX 1050 Ti 4GB", 4, 175, 2, "PCIe 3.0", 300, "none", 0, "DX12", 1, 50000, "SRC_GPU_SPEC"],
    ["GPU03", "NVIDIA GeForce GTX 1650 4GB", 4, 190, 2, "PCIe 3.0", 350, "none", 0, "DX12", 2, 55000, "SRC_GPU_SPEC"],
    ["GPU04", "NVIDIA GeForce GTX 1660 SUPER 6GB", 6, 225, 2, "PCIe 3.0", 450, "8pin", 1, "DX12", 2, 60000, "SRC_GPU_SPEC"],
    ["GPU05", "AMD Radeon RX 6600 8GB", 8, 240, 2, "PCIe 4.0", 500, "8pin", 1, "DX12", 2, 110000, "SRC_GPU_SPEC"],
    ["GPU06", "NVIDIA GeForce RTX 2060 6GB", 6, 230, 2, "PCIe 3.0", 500, "8pin", 1, "DX12", 2, 120000, "SRC_GPU_SPEC"],
    ["GPU07", "NVIDIA GeForce RTX 3060 12GB", 12, 242, 2, "PCIe 4.0", 550, "8pin", 1, "DX12", 3, 140000, "SRC_GPU_SPEC"],
    ["GPU08", "NVIDIA GeForce RTX 3060 Ti 8GB", 8, 285, 2.5, "PCIe 4.0", 600, "8pin", 1, "DX12", 3, 180000, "SRC_GPU_SPEC"],
    ["GPU09", "AMD Radeon RX 6700 XT 12GB", 12, 295, 2.5, "PCIe 4.0", 650, "8pin", 2, "DX12", 3, 210000, "SRC_GPU_SPEC"],
    ["GPU10", "NVIDIA GeForce RTX 4060 8GB", 8, 240, 2, "PCIe 4.0", 550, "8pin", 1, "DX12", 3, 250000, "SRC_GPU_SPEC"]
]
pd.DataFrame(gpus, columns=["gpu_id", "exact_model", "vram_gb", "length_mm", "slot_width", "pcie", "required_system_w", "connector_type", "connector_count", "api_support", "perf_tier", "price_krw", "source_id"]).to_csv("data/gpus.csv", index=False, encoding="utf-8-sig")

# 4. RAM (data/ram.csv)
rams = [
    ["RAM01", "Samsung DDR4 8GB (8GBx1) 2666MHz", "DDR4", 8, 1, 8, 2666, 15000, "SRC_MB_MSI"],
    ["RAM02", "Samsung DDR4 16GB (8GBx2) 2666MHz", "DDR4", 16, 2, 8, 2666, 25000, "SRC_MB_MSI"],
    ["RAM03", "Samsung DDR4 16GB (8GBx2) 3200MHz", "DDR4", 16, 2, 8, 3200, 30000, "SRC_MB_ASUS"],
    ["RAM04", "TeamGroup DDR4 32GB (16GBx2) 3200MHz", "DDR4", 32, 2, 16, 3200, 55000, "SRC_MB_ASUS"],
    ["RAM05", "TeamGroup DDR4 32GB (8GBx4) 3200MHz", "DDR4", 32, 4, 8, 3200, 50000, "SRC_MB_MSI"],
    ["RAM06", "Samsung DDR5 16GB (8GBx2) 4800MHz", "DDR5", 16, 2, 8, 4800, 45000, "SRC_PSU_CASE"],
    ["RAM07", "SK Hynix DDR5 32GB (16GBx2) 5600MHz", "DDR5", 32, 2, 16, 5600, 85000, "SRC_PSU_CASE"],
    ["RAM08", "Micron DDR4 8GB (4GBx2) 2400MHz", "DDR4", 8, 2, 4, 2400, 12000, "SRC_MB_GB"]
]
pd.DataFrame(rams, columns=["ram_id", "model", "ddr_type", "total_gb", "module_count", "module_gb", "speed", "price_krw", "source_id"]).to_csv("data/ram.csv", index=False, encoding="utf-8-sig")

# 5. Storage (data/storage.csv)
storages = [
    ["SSD01", "Samsung 860 EVO 250GB SATA", "SATA", "2.5inch", 250, 20000, "SRC_MB_MSI"],
    ["SSD02", "Crucial MX500 500GB SATA", "SATA", "2.5inch", 500, 35000, "SRC_MB_MSI"],
    ["SSD03", "Samsung 970 EVO Plus 500GB NVMe", "NVMe", "M.2_2280", 500, 40000, "SRC_MB_MSI"],
    ["SSD04", "SK Hynix Gold P31 1TB NVMe", "NVMe", "M.2_2280", 1000, 65000, "SRC_MB_ASUS"],
    ["SSD05", "WD Blue SN580 1TB NVMe", "NVMe", "M.2_2280", 1000, 60000, "SRC_MB_ASR"],
    ["SSD06", "Kingston A400 120GB SATA", "SATA", "2.5inch", 120, 12000, "SRC_MB_GB"]
]
pd.DataFrame(storages, columns=["storage_id", "model", "interface", "form_factor", "capacity_gb", "price_krw", "source_id"]).to_csv("data/storage.csv", index=False, encoding="utf-8-sig")

# 6. PSU (data/psus.csv)
psus = [
    ["PSU01", "Standard Office 350W ATX", 350, "ATX", "none:0", 20000, "SRC_PSU_CASE"],
    ["PSU02", "Micronics Classic II 500W 80PLUS", 500, "ATX", "8pin:1", 35000, "SRC_PSU_CASE"],
    ["PSU03", "FSP HYPER K 600W 80PLUS", 600, "ATX", "8pin:2", 45000, "SRC_PSU_CASE"],
    ["PSU04", "Micronics Classic II 600W 80PLUS Bronze", 600, "ATX", "8pin:2", 50000, "SRC_PSU_CASE"],
    ["PSU05", "Seasonic A12 700W 80PLUS", 700, "ATX", "8pin:2", 60000, "SRC_PSU_CASE"],
    ["PSU06", "Zalman MegaMax 600W 80PLUS", 600, "ATX", "8pin:2", 42000, "SRC_PSU_CASE"],
    ["PSU07", "TFX Slim 300W PSU", 300, "TFX", "none:0", 25000, "SRC_PSU_CASE"]
]
pd.DataFrame(psus, columns=["psu_id", "exact_model", "rated_w", "form_factor", "connector_8pin", "price_krw", "source_id"]).to_csv("data/psus.csv", index=False, encoding="utf-8-sig")

# 7. Motherboards (data/motherboards.csv)
boards = [
    ["MB01", "MSI B450M PRO-VDH MAX", "AM4", "DDR4", 4, 128, 1, "SRC_MB_MSI", "Rev 1.0", "7A38vBL"],
    ["MB02", "ASUS PRIME B550M-A", "AM4", "DDR4", 4, 128, 2, "SRC_MB_ASUS", "Rev 1.0", "2803"],
    ["MB03", "GIGABYTE H610M H DDR4", "LGA1700", "DDR4", 2, 64, 1, "SRC_MB_GB", "Rev 1.0", "F21"],
    ["MB04", "ASRock B660M Pro RS", "LGA1700", "DDR4", 4, 128, 2, "SRC_MB_ASR", "Rev 1.0", "11.02"]
]
pd.DataFrame(boards, columns=["board_id", "exact_model", "socket", "supported_ddr", "ram_slots", "max_ram_gb", "m2_slots", "source_id", "revision", "installed_bios"]).to_csv("data/motherboards.csv", index=False, encoding="utf-8-sig")

# 8. Cases (data/cases.csv)
cases = [
    ["CASE01", "Mini Slim Office Case", 220, 2.0, "TFX", "SRC_PSU_CASE"],
    ["CASE02", "Standard M-ATX Mesh Case", 270, 2.5, "ATX", "SRC_PSU_CASE"],
    ["CASE03", "Mid-Tower Airflow Case", 320, 3.0, "ATX", "SRC_PSU_CASE"],
    ["CASE04", "Compact Cube Case", 245, 2.0, "ATX", "SRC_PSU_CASE"]
]
pd.DataFrame(cases, columns=["case_id", "model", "gpu_clearance_mm", "gpu_slot_limit", "psu_form_factor", "source_id"]).to_csv("data/cases.csv", index=False, encoding="utf-8-sig")

# 9. Used PCs (data/used_pcs.csv) - 35개 가상 매물
fixed_pcs = [
    ["PC001", 180000, "CPU03", "GPU01", "MB01", "RAM01", "SSD02", "PSU01", "CASE03", "Windows 11", "yes", "yes", "available", "저가 본체+GPU/RAM/PSU 대폭 업그레이드 필요 케이스"],
    ["PC002", 240000, "CPU03", "GPU02", "MB01", "RAM03", "SSD03", "PSU02", "CASE03", "Windows 11", "yes", "yes", "available", "가성비 최적 후보: GPU04(6만)만 교체 시 30만원 권장사양 충족"],
    ["PC003", 320000, "CPU03", "GPU04", "MB01", "RAM03", "SSD03", "PSU02", "CASE03", "Windows 11", "yes", "yes", "available", "업그레이드 불필요 완제품 후보 (총 32만원)"],
    ["PC004", 210000, "CPU03", "GPU01", "MB01", "RAM03", "SSD03", "PSU07", "CASE01", "Windows 11", "yes", "yes", "available", "슬림 케이스(220mm, TFX 파워)로 대형 GPU 및 ATX 파워 장착 불가"],
    ["PC005", 220000, "CPU06", "GPU02", "MB04", "RAM03", "SSD04", "PSU01", "CASE02", "Windows 11", "yes", "yes", "available", "350W 파워(8핀 0개)라 고성능 GPU 교체 시 PSU 동시 교체 필수"],
    ["PC006", 200000, "CPU07", "GPU01", "MB03", "RAM08", "SSD06", "PSU01", "CASE04", "Windows 11", "yes", "yes", "available", "H610M 2슬롯 보드+120GB SSD+245mm 케이스 길이 제한"],
    ["PC007", 230000, "CPU03", "GPU04", "MB01", "RAM03", "SSD03", "PSU02", "CASE02", "unknown", "unknown", "unknown", "available", "OS 및 TPM/Secure Boot 정보 누락(NEEDS_INFO 테스트용)"],
    ["PC008", 250000, "CPU04", "GPU03", "MB02", "RAM03", "SSD04", "PSU03", "CASE03", "Windows 11", "yes", "yes", "available", "고사양 업그레이드 유리(600W 파워, Ryzen 5 5600)"],
    ["PC009", 260000, "CPU06", "GPU03", "MB04", "RAM02", "SSD03", "PSU02", "CASE02", "Windows 11", "yes", "yes", "available", "500W 파워라 RTX 3060(550W 요구) 장착 시 파워 교체 필요"],
    ["PC010", 245000, "CPU05", "GPU03", "MB01", "RAM02", "SSD02", "PSU02", "CASE03", "Windows 10", "yes", "yes", "available", "Windows 10 환경(VALORANT TPM/보안부팅 충족)"]
]

random.seed(20261211)
am4_cpus = ["CPU02", "CPU03", "CPU04"]
lga_cpus = ["CPU06", "CPU07", "CPU08"]
am4_boards = ["MB01", "MB02"]
lga_boards = ["MB03", "MB04"]

for i in range(11, 36):
    pc_id = f"PC{i:03d}"
    is_am4 = random.choice([True, False])
    cpu = random.choice(am4_cpus if is_am4 else lga_cpus)
    board = random.choice(am4_boards if is_am4 else lga_boards)
    gpu = random.choice(["GPU01", "GPU02", "GPU03", "GPU04", "GPU05", "GPU07"])
    ram = random.choice(["RAM01", "RAM02", "RAM03", "RAM04"])
    ssd = random.choice(["SSD01", "SSD02", "SSD03", "SSD04"])
    case = random.choice(["CASE02", "CASE03", "CASE04"])
    psu = random.choice(["PSU01", "PSU02", "PSU03", "PSU04"])
    base_price = random.randrange(190000, 420000, 10000)
    os_val = random.choice(["Windows 11", "Windows 10", "Windows 11", "unknown"])
    tpm = "yes" if os_val != "unknown" else "unknown"
    sb = "yes" if os_val != "unknown" else "unknown"
    avail = "sold_out" if i in (18, 29) else "available"
    fixed_pcs.append([pc_id, base_price, cpu, gpu, board, ram, ssd, psu, case, os_val, tpm, sb, avail, f"시드 고정 가상 매물 #{i}"])

pd.DataFrame(fixed_pcs, columns=["pc_id", "price_krw", "cpu_id", "gpu_id", "board_id", "ram_id", "storage_id", "psu_id", "case_id", "os", "tpm_enabled", "secure_boot", "availability", "scenario_note"]).to_csv("data/used_pcs.csv", index=False, encoding="utf-8-sig")

# 10. RAG 문서 1: 게임 요구 사양 (docs/game_requirements.md)
game_doc = """# 공식 게임 시스템 요구 사양 요약 문서 (RAG 지식 베이스)

- **doc_id:** DOC_GAME_01
- **작성 기준:** Riot Games 및 Epic Games 공식 지원 페이지 사실 요약 (원문 재배포 금지 준수)
- **확인일:** 2026-12-11

## 1. Riot Games — VALORANT PC 요구 사양
- **원출처:** https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs (Minimum / Recommended / High-End Specs 표)
- **공통 필수 운영체제 및 보안 조건 (`RULE_VAL_OS`):**
  - Windows 10 (Build 19041 이상) 또는 Windows 11 64-bit 필수
  - Windows 11 환경에서는 TPM 2.0 및 UEFI Secure Boot 활성화(`tpm_enabled=yes`, `secure_boot=yes`)가 반드시 확인되어야 함. 확인 불가(`unknown`) 시 통과 처리 금지.
- **목표 수준별 요구 조건:**
  - **최소 사양 (`RULE_VAL_MIN`):** CPU `perf_tier >= 1`, GPU `perf_tier >= 1` (VRAM 1GB 이상), RAM `total_gb >= 4`, 저장공간 `capacity_gb >= 40`
  - **권장 사양 (`RULE_VAL_REC`):** CPU `perf_tier >= 2` (Intel i3-4150 / Ryzen 3 1200 이상급), GPU `perf_tier >= 2` (GTX 1050 Ti / GTX 1650 이상급, VRAM 4GB 이상), RAM `total_gb >= 8`, 저장공간 `capacity_gb >= 40`
  - **고사양 (`RULE_VAL_HIGH`):** CPU `perf_tier >= 3` (Intel i5-9400F / Ryzen 5 2600X 이상급), GPU `perf_tier >= 3` (GTX 1050 Ti 초과 상위급, RTX 3060 권장), RAM `total_gb >= 16`, 저장공간 `capacity_gb >= 40`

## 2. Epic Games — Fortnite PC 요구 사양
- **원출처:** https://www.epicgames.com/help/c-34254770/c-5719357839387/a16548002 (Fortnite PC System Requirements 본문)
- **공통 필수 조건 (`RULE_FN_API`):**
  - Windows 10/11 64-bit, DirectX 11 이상 지원 GPU(`api_support`에 DX12 포함), 저장공간 최소 70GB 이상 여유 필요(`capacity_gb >= 120` 권장).
- **목표 수준별 요구 조건:**
  - **최소 사양 (`RULE_FN_MIN`):** CPU `perf_tier >= 1` (Core i3-3225 이상급), GPU `perf_tier >= 1` (VRAM 2GB 이상), RAM `total_gb >= 8`, 저장공간 `capacity_gb >= 120`
  - **권장 사양 (`RULE_FN_REC`):** CPU `perf_tier >= 2` (Core i5-7300U / Ryzen 3 3300U 이상급), GPU `perf_tier >= 2` (GTX 960 / GTX 1660 SUPER / RX 6600 이상급, VRAM 4GB 이상), RAM `total_gb >= 16`, 저장공간 `capacity_gb >= 240`, NVMe/SATA SSD 권장
  - **고사양 / 에픽 (`RULE_FN_HIGH`):** CPU `perf_tier >= 3` (Core i7-8700 / Ryzen 7 3700X 이상급), GPU `perf_tier >= 3` (RTX 3060 / RX 6700 XT 이상급, VRAM 8GB 이상), RAM `total_gb >= 16`, 저장공간 `capacity_gb >= 250`, NVMe SSD 필수(`interface == NVMe`)
"""
with open("docs/game_requirements.md", "w", encoding="utf-8") as f:
    f.write(game_doc)

# 11. RAG 문서 2: 하드웨어 호환성 기술 요약 (docs/hardware_compatibility.md)
hw_doc = """# 데스크톱 하드웨어 호환성 및 장착 제한 기술 요약 문서 (RAG 지식 베이스)

- **doc_id:** DOC_HW_01
- **작성 기준:** MSI, ASUS, GIGABYTE, ASRock 및 NVIDIA/ATX 공식 규격 사실 요약
- **확인일:** 2026-12-11

## 1. 메인보드 및 메모리(RAM)·저장장치(SSD) 호환성 규칙
- **원출처:**
  - MSI B450M PRO-VDH MAX Specification (`https://www.msi.com/Motherboard/B450M-PRO-VDH-MAX/Specification`, Memory/Storage 섹션)
  - ASUS PRIME B550M-A Tech Specs (`https://www.asus.com/motherboards-components/motherboards/prime/prime-b550m-a/techspec/`)
  - GIGABYTE H610M H DDR4 Specification (`https://www.gigabyte.com/Motherboard/H610M-H-DDR4-rev-10/sp`)
  - ASRock B660M Pro RS Specification (`https://www.asrock.com/mb/Intel/B660M%20Pro%20RS/index.asp#Specification`)
- **규칙 목록:**
  - **DDR 세대 일치 (`RULE_HW_DDR`):** 메인보드의 `supported_ddr`과 RAM 키트의 `ddr_type`이 반드시 일치해야 한다. DDR4 메인보드(MB01~MB04)에는 DDR5 RAM(RAM06, RAM07)을 장착할 수 없다.
  - **메모리 슬롯 수 및 최대 용량 (`RULE_HW_RAM_SLOT`):** 교체용 RAM 키트의 `module_count`는 메인보드의 `ram_slots` 이하여야 하며, `total_gb`는 `max_ram_gb` 이하여야 한다. (예: MB03 GIGABYTE H610M H DDR4는 2슬롯이므로 4모듈 키트인 RAM05 장착 불가)
  - **NVMe M.2 슬롯 지원 (`RULE_HW_SSD`):** NVMe M.2 SSD(`interface == NVMe`)를 장착하려면 메인보드의 `m2_slots >= 1`이어야 한다.

## 2. 그래픽카드(GPU), 파워서플라이(PSU), 케이스 물리 호환성 규칙
- **원출처:**
  - NVIDIA GeForce 공식 제품 사양 (`https://www.nvidia.com/ko-kr/geforce/graphics-cards/`)
  - Intel ATX Power Supply Design Guide (`https://www.intel.com/content/www/us/en/products/docs/design-guides/atx-power-supply.html`)
- **규칙 목록:**
  - **케이스 GPU 최대 길이 제한 (`RULE_HW_GPU_LEN`):** 그래픽카드의 `length_mm`는 케이스의 `gpu_clearance_mm` 이하여야 한다. 초과 시 물리적 간섭으로 장착 불가(`INFEASIBLE`).
  - **케이스 GPU 슬롯 두께 제한 (`RULE_HW_GPU_SLOT`):** 그래픽카드의 `slot_width`는 케이스의 `gpu_slot_limit` 이하여야 한다.
  - **파워서플라이 정격 출력 (`RULE_HW_PSU_WATT`):** 파워서플라이의 `rated_w`는 그래픽카드 제조사가 명시한 `required_system_w` 이상이어야 한다. 부족할 경우 권장 정격 이상인 PSU로 함께 교체해야 한다.
  - **GPU 보조전원 커넥터 (`RULE_HW_PSU_CONN`):** 그래픽카드가 요구하는 `connector_count`(PCIe 8핀 개수) 이상을 파워서플라이(`connector_8pin`)가 제공해야 한다.
  - **케이스-파워 폼팩터 일치 (`RULE_HW_PSU_FORM`):** 파워서플라이의 `form_factor`(ATX 또는 TFX)는 케이스의 `psu_form_factor`와 일치해야 한다. (예: CASE01 슬림 케이스는 TFX 파워만 장착 가능)
"""
with open("docs/hardware_compatibility.md", "w", encoding="utf-8") as f:
    f.write(hw_doc)

print("완료: data/ CSV 9종 및 docs/ RAG 문서 2종 생성 성공!")