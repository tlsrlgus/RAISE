# 하드웨어 호환성 — 적용 모델 및 시나리오 조건

- doc_id: DOC_HW_01
- 데이터 버전: 2.0.0 / 확인일: 2026-12-11 / 확인자: Codex
- 기술 사실은 개별 모델 출처를 대조하고 독립 요약했다. 원문·PDF·이미지를 재배포하지 않는다.
- 비교 연산 자체는 프로젝트 정책(SRC_POLICY), 개별 사양은 각 부품의 `source_id`가 근거이다. 정책 출처만으로 제품 수치를 검증했다고 간주하지 않는다.

## 메인보드·CPU·RAM

| ID | 정확한 모델 | 출처 | 주요 확인 위치 |
|---|---|---|---|
| MB01 | MSI B450M PRO-VDH MAX | https://www.msi.com/Motherboard/B450M-PRO-VDH-MAX/Specification | Processor / Memory / Storage |
| MB02 | ASUS PRIME B550M-A | https://www.asus.com/motherboards-components/motherboards/prime/prime-b550m-a/techspec/ | CPU / Memory / Storage |
| MB03 | GIGABYTE H610M H DDR4 rev.1.0 | https://www.gigabyte.com/Motherboard/H610M-H-DDR4-rev-10/sp | CPU / Memory / Storage Interface |
| MB04 | ASRock B660M Pro RS | https://www.asrock.com/mb/Intel/B660M%20Pro%20RS/index.asp#Specification | CPU / Memory / Storage |

MB01/02/04는 DDR4 4슬롯·최대 128GB, MB03은 DDR4 2슬롯·최대 64GB이다. RAM06의 DDR5 모듈은 이 보드들에 맞지 않는다. RAM05의 4모듈 묶음은 MB03에 맞지 않는다. 모듈 규격 출처는 Kingston의 개별 데이터시트이며 RAM 묶음은 동일 모듈을 모은 가상 판매 단위다. 제조사 인증 매치드 키트나 QVL 통과를 주장하지 않는다. 정격 MT/s는 실제 구동 속도의 보장이 아니며 CPU/보드에 따른 다운클럭은 허용한다.

`RULE_HW_CPU_SOCKET`: CPU와 보드의 소켓을 비교한다. 소켓 일치만으로 BIOS 지원까지 입증되지 않는다. CPU·보드를 바꾸지 않는 이 가상 시장은 `initial_boot_status=scenario_assumed`를 명시적 초기 조건으로 둔다(`RULE_HW_CPU_BOOT`). 실제 부팅 시험이나 특정 BIOS 설치를 확인했다는 의미가 아니다. `installed_bios=unknown`을 임의 버전으로 채우지 않는다. 실제 매물에 적용할 때 이 시나리오 가정을 재사용하지 않는다.

관련 규칙: `RULE_HW_DDR`, `RULE_HW_RAM_SLOT`, `RULE_HW_RAM_CAPACITY`.

## SSD

Kingston A400의 SA400S37은 SATA 2.5인치이고, NV2의 SNV2S는 M.2 2280 NVMe이다. M.2라는 모양만으로 SATA/NVMe를 혼동하지 않는다. 개별 출처: https://www.kingston.com/datasheets/SA400S37_en.pdf (p.2), https://www.kingston.com/datasheets/SNV2S_en.pdf (p.2).

`RULE_HW_SSD`: NVMe는 지원 인터페이스·M.2 길이·슬롯을 확인한다. SATA 2.5인치는 SATA 포트·PSU SATA 전원·케이스 베이를 확인한다. 시스템 드라이브 하나를 통째로 유지하거나 교체하므로 기존 드라이브와 신규 드라이브가 슬롯을 동시에 차지하지 않는다.

## GPU와 PSU

GPU01~12는 칩 이름만 있는 가상 보드가 아니라 제조사 MSI의 개별 SKU다. 각 `source_id`에 제품 사양 URL과 확인 위치가 있다. 길이·높이·두께는 mm로 저장한다. 2슬롯/2.5슬롯이라는 임의 환산 대신 케이스의 mm 제한과 직접 비교한다(`RULE_HW_GPU_SIZE`). 단, 케이블 여유·냉각·전체 시스템 안전까지 보증하지 않는다.

`RULE_HW_PSU_WATT`: 제조사의 권장 시스템 PSU 정격을 보수적인 채택 기준으로 사용한다. GPU 소비전력과 동일한 값이 아니다. 기준 미달은 이 데이터 정책에서의 FAIL이며 실제 부팅 불가능을 입증하는 값은 아니다.

`RULE_HW_PSU_CONN`: GPU의 6핀·8핀 요구 개수와 PSU의 고정 6핀·고정 8핀·6+2핀을 구분한다. 하나의 6+2핀을 두 개로 중복 계산하지 않는다. CPU EPS 8핀을 GPU PCIe 8핀으로 세지 않는다. 어댑터·변환 케이블은 지원하지 않는다.

`RULE_HW_PSU_FORM`: PSU 규격과 깊이를 케이스의 규격·장착 여유와 비교한다. PSU02~06만 제조사 제품 교체 후보이고 출처는 `data/sources.csv`에 있다. PSU01/07은 명시적 가상 초기 전원 구성이고 `upgrade_available=no`이므로 구매 교체 후보로 쓰지 않는다. PSU 품질이나 실제 안전성 인증을 생성하지 않는다.

## 케이스 식별

CASE01~04는 재사용 가능한 가상 장착 조건의 내부 키다. `model=unknown`, `spec_kind=synthetic_profile`, 화면용 `display_name`을 사용한다. ID는 케이스 분류명이나 모델명이 아니다. 매물이 늘어도 같은 프로필은 같은 ID를 참조한다. 가상 치수는 SRC_SCENARIO의 조건이며 제조사 실측 사양처럼 인용하지 않는다.

PC035는 `case_id=unknown`이다. 제품 정보가 없는 실제 입력을 임의의 CASE 프로필에 끼워 맞추지 않는 사례다. 케이스가 없으면 길이·높이·두께·PSU 장착 판정은 UNKNOWN이다. 새로 확인한 실제 제품을 카탈로그에 등록할 때에만 새 키를 발급한다.

데이터 QA는 `scripts/validate_dataset.py`에서 실행한다. 앱은 `rescue_market.py`에서 호환성과 비용을 검사하며, `rescue_agent.py`에서 현재 목표에 적용되는 검색 근거를 확인한다.

## CPU·메인보드·쿨러 호환성

ASUS CPU 지원표에서 PRIME B450M-A II의 Ryzen 5 2600X는 BIOS 0310부터, PRIME B550M-A의 Ryzen 7 3700X는 0307부터 명시한다. 메인보드 매물의 설치 BIOS를 CPU·보드 쌍의 지원 근거와 대조한다. AM4 부속을 포함한 NH-U9S 높이는 125mm이며 두 CPU는 제조사의 호환 목록에 포함된다. DeepCool 케이스의 쿨러 높이 한계는 MATREXX 30 151mm, CH370 165mm다. Windows 10 22H2 x64는 게임 조건을 평가하기 위한 시연용 설치 상태다. 출처와 가상 조건은 [조립 매물 자료](../data/assembly/README.md)에 기록했다.
