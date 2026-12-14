# PC RESCUE 데이터셋 2.0.0

2026-12-11 기준으로 정리한 **기말 프로젝트용 가상 시장 데이터 최종 스냅샷**이다. 실제 매물·가격·재고·실시간 시세·구매 가능성을 의미하지 않는다. 데이터 단계의 최종본이며 앱·RAG·하네스·배포 완료를 주장하지 않는다.

## 파일과 재생성

정형 데이터 10종: used_pcs, cpus, gpus, ram, storage, psus, motherboards, cases, sources, game_hardware_support. PC 35개, 보드 4종, GPU 12개, RAM 묶음 8개, SSD 6개, PSU 7개다. 실제 교체 후보는 PSU02~06만 포함하므로 GPU/RAM/SSD/PSU 합계 31개다. 가상 초기 PSU01/07은 유지할 수 있지만 구매 교체 후보에는 포함하지 않는다.

`manifest.json`은 버전·생성일·시드·테이블별 행 수·컬럼·기본 키·생성 파일 SHA-256을 기록한다. CSV는 UTF-8 BOM이며 원화·mm·W·GB·MT/s는 필드명으로 구분한다. 비용 및 물리 치수는 정수다. 메모리 속도는 MHz 대신 MT/s이다. `unknown`은 결측을 뜻하며 0이나 정상값으로 바꾸지 않는다.

```powershell
python -m pip install -r requirements-data.txt
python build_dataset.py
python -m scripts.validate_dataset
python -m unittest discover -s tests -v
# 별도 경로에서 재현: 원본 폴더를 덮어쓰지 않음
python build_dataset.py --output C:/Temp/pc-rescue-check
```

생성기는 현재 작업 디렉터리에 의존하지 않고 기본적으로 스크립트가 있는 프로젝트에 출력한다. 모듈 import는 쓰기를 일으키지 않는다. `--output`은 CSV·매니페스트·구조화 규칙만 생성하며 사람이 검토하는 Markdown 요약은 덮어쓰지 않는다. 난수는 지역 Random 객체와 시드 20261211을 사용한다. 랜덤 초기 구성도 물리 공간·전원 조건을 만족하는 풀에서만 생성한다.

## 가상 조건과 식별자

- `pc_id`, `case_id` 등은 관계 연결용 불변 키다. 숫자는 제품 등급·성능·유형을 의미하지 않는다. UI는 제품명 또는 display_name을 표시한다. 기존 v1 ID를 유지한 일부 부품도 세부 모델을 바로잡았으므로 버전 간 결과 캐시를 재사용하지 않는다.
- 매물 가격·교체 가격·재고·OS·보안·초기 작동 가정은 가상 조건이다. 특정 가격을 최적해로 유도하는 설명은 제거했다. 최적해는 데이터와 목표로 계산해야 한다.
- CASE01~04는 실제 제품이 아닌 **재사용 가능한 가상 장착 프로필**이다. model=unknown / spec_kind=synthetic_profile로 구분한다. 실제 제품 미상 입력에는 프로필을 추정 배정하지 않는다. PC035는 case_id=unknown으로 유지한다.
- PSU01/07은 가상 초기 전원 구성이다. 가상 조건이라는 출처를 붙이고 교체 구매 후보에서 제외한다. PSU02~06은 개별 제조사 제품 사양을 사용한다.
- RAM은 공식 데이터시트가 있는 동일 모듈의 가상 묶음이다. 동일 모듈 구성과 가격을 설계한 것이며 제조사 인증 키트를 지어내지 않는다. RAM01/08은 같은 모듈의 서로 다른 가상 판매 옵션으로 가격이 다르다.
- initial_boot_status=scenario_assumed는 고정 CPU·보드가 작동한다고 정한 시나리오다. 실제 부팅·BIOS 확인 기록이 아니다. installed_bios는 매물 속성으로 두고 unknown이다. 보드 제품 전체에 같은 설치 BIOS를 부여하지 않는다.
- GPU·RAM·SSD·교체 PSU·보드의 제품 사양과 가상 가격을 분리한다. sources.csv의 source_kind는 manufacturer / game_publisher / technical_reference / project_policy / synthetic을 구분한다. 가상 조건의 출처 경로는 로컬 문서이며 공식 URL처럼 꾸미지 않는다.

## 성능 비교 및 판정 정책

공통 perf_tier는 폐기했다. game_hardware_support.csv는 게임·목표 수준·부품 ID별 PASS/UNKNOWN을 전부 명시한다. 공식 표에 직접 적힌 CPU/GPU와 같은 게임에서 더 높은 공식 프로필의 부품만 PASS 매핑한다. 후자는 SRC_POLICY의 명시적 해석이며 제조사가 모든 조합의 FPS를 보장했다는 뜻이 아니다. 게임 간 서열 전이는 하지 않는다.

VALORANT의 Ryzen 5 2600X·GTX 1050 Ti, Fortnite의 Ryzen 7 3700X·GTX 960·RTX 3070·RX 6700 XT를 포함하여 검증 가능한 경로를 확보했다. 다른 모델은 더 최신이어도 검토된 비교 근거가 없어 UNKNOWN이다. GTX 960을 에픽 기준 미달이라고 단정하지도 않고, RTX 3060을 RTX 3070 이상이라고 추정하지도 않는다. 새 비교 근거를 도입할 때 해당 게임·설정·원문 위치를 검토해 행과 출처를 갱신해야 한다. 일부 AMD CPU의 명령어 정보도 이번에 확인한 자료에 없으면 unknown이다.

확인된 FAIL이 하나라도 있으면 구성 탈락, FAIL 없이 미확인이 남으면 UNKNOWN이다. 미확인 후보를 지워 전체 최저가나 불가능을 확정하지 않는다. 전체 최적화 결과가 NEEDS_INFO가 될 수 있는 PC007 및 PC035를 의도적으로 유지한다. 실제 VERIFIED/INFEASIBLE/NEEDS_INFO 최종 출력은 향후 앱의 전수 탐색 및 근거 검증에서 결정한다. 데이터 QA의 PASS는 가상 조건에서의 개별 예시 판정이다.

knowledge/rules.json은 규칙 ID·원문 위치·대상·값·연산자·단위·적용 범위·확인자를 보존한다. compound operator는 문자열을 실행하지 않고 향후 Python의 허용 목록 함수로 구현해야 한다. 구조화 규칙 확인자는 Codex이며 팀의 최종 검토가 이뤄졌다고 기록하지 않는다. 개별 기술 수치는 부품의 source_id와 함께 인용한다.

설치 용량을 공식 자료에 없는 임의 기준으로 만들지 않았다. 드라이브 정격 capacity_gb와 free_storage_gb를 분리하고 후자는 unknown으로 남긴다. OS·게임 설치비, 기존 부품 재판매, 배송·공임·고장 진단·실제 FPS는 범위 밖이다. Windows 10의 세부 OS 적용 정책은 docs/game_requirements.md에 명시했다.

## 검증 사례와 한계

tests/dataset_cases.json의 기대값은 실행 전에 지정한 데이터 QA 기준이다. normal은 240000+45000=285000원, multi_upgrade는 180000+45000+25000+30000+35000=315000원이다. 이는 전체 시장 최적가 정답이 아니라 고정 구성의 독립 비용·판정 사례다. 정상·복합 제한·예산 실패·정보 부족·길이·DDR·슬롯·NVMe·공식 참조·미확인 비교 사례를 포함한다. PC010/011은 같은 비용과 구성의 동점 사례, PC018/029는 품절 사례다.

CSV 지시문 무시·미등록 키 거부 테스트는 데이터 QA만 검증하며 미구현 LLM 하네스의 안전성 테스트 완료를 의미하지 않는다. 데이터 변형·재현성·초기 구성 검사도 수행한다. 원문과의 사실 비교 기록은 records/dataset_validation.md에 기록한다. 실제 RAG 답변 비교는 검색 구현 이후에 실행해야 한다.


## 2026-12-12 증강 데이터
기존 스냅샷에 증강 가상 사양과 가상 성능 분류를 추가했습니다. 데이터·실제 사양·성능 판정 범위와 재현 절차는 [EXPANSION.md](EXPANSION.md)를 확인하세요. 앞의 수치와 정책은 증강 전 스냅샷에 해당합니다.

## 공개 성능 지표 교체

`open_benchmarks.csv`는 FPSHQ 공식 공개 순위표 및 API에서 수집한 CPU Gaming Score와 GPU Bench Score를 저장한다. 가상 매물 데이터와 분리하며 임의의 성능 점수를 생성하지 않는다. [출처: FPSHQ](https://fpshq.com/en/data/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). CPU/GPU 외 기존 사양 및 게임 요구 조건은 계속 사용한다. `python -m scripts.import_open_benchmarks`로 갱신한다.
