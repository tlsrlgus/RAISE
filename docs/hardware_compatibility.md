# 데스크톱 하드웨어 호환성 및 장착 제한 기술 요약 문서 (RAG 지식 베이스)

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
