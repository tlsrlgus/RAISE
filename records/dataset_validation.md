# 데이터셋 2.0.0 검증 기록

- 작업일: 2026-12-11 (한국 시간)
- 요청 범위: 종합기획서에 맞는 데이터 최종본 개선 및 GitHub 업로드
- 검증자: Codex. 팀원이 실행·승인했다고 기록하지 않음.
- 범위: 데이터 생성·품질·고정 구성 예시. 앱·LLM·RAG 검색·최적화 도구·배포 테스트는 미실행.

## 변경 내용

초기 데이터의 CPU/보드 소켓 불일치와 초기 전원 조건 위반을 제거했다. 랜덤 생성은 호환되는 초기 GPU/PSU/케이스 풀에서 수행한다. CPU05(i5-10400F) 및 사용하지 않는 CPU01/02를 제거하고 공식 게임 표의 Ryzen 5 2600X/3700X를 추가했다. 임의 perf_tier를 삭제하고 114행의 게임별 PASS/UNKNOWN 매핑을 만들었다. GPU 12종을 개별 MSI SKU로 식별하고 실제 치수·6핀/8핀 전원·권장 PSU를 반영했다. RAM/SSD/교체 PSU는 개별 사양 출처를 연결했다.

CASE01~04는 내부 키이며 model=unknown인 가상 프로필로 표시했다. 가상 PSU01/07은 초기 유지 전용이다. PC035는 케이스 미상, PC007은 OS·보안 미상이다. BIOS 설치 정보는 보드 제품 공통 속성에서 매물 속성으로 옮겨 unknown으로 유지했다. 초기 작동은 명시적 시나리오 가정이다. 최적해를 암시하는 매물 설명을 제거하고 동점·품절·DDR·슬롯·길이·복합 교체 예시를 보존했다.

출처 37개, CSV 10종, 구조화 규칙, 매니페스트, 데이터 문서, 생성기, QA 코드·테스트 및 데이터 전용 의존성을 추가·수정했다. GPU01의 보조전원 없음은 MSI 제품 사양 외에도 해당 MSI 출시 모델들을 다룬 기술 기사에 연결했다. SPEC·AGENTS·종합기획서의 범위는 변경하지 않았다. README의 이전 6개 도구 목록과 SPEC의 5개 도구 목록은 기존 불일치이며 이번 데이터 작업에서는 변경하지 않았다.

## 실행 전 기대값

tests/dataset_cases.json을 첫 테스트 실행 전에 작성했다. 예산·추가 비용의 기대값은 고정 가격의 독립 합산이며 실행 결과에서 가져오지 않았다.

| 사례 | 기대값 / 근거 | 최종 실제 결과 |
|---|---|---|
| normal | PC002 240000 + GPU11 45000 = 285000원, Fortnite 권장 PASS | 일치 |
| multi_upgrade | 180000 + 45000 + 25000 + 30000 + 35000 = 315000원, PASS | 일치 |
| psu_forbidden | 같은 구성에서 PSU 교체 금지 조건 위반 FAIL | 일치 |
| budget_too_low | 총비용 285000원 > 예산 284999원, FAIL | 일치 |
| unknown_os | PC007 OS 미상, 230000원, UNKNOWN | 일치 |
| gpu_length | PC004 GPU11 길이 267mm > 가상 제한 220mm, FAIL | 일치 |
| ram_slots | MB03 2슬롯 < RAM05 4모듈, FAIL | 일치 |
| ddr_generation | DDR4 보드에 RAM06 DDR5, FAIL | 일치 |
| sata_not_nvme | PC009 SATA SSD는 Fortnite 권장 NVMe 조건에 FAIL | 일치 |
| unreviewed_gpu | RTX 3060의 해당 게임 비교 근거 미등록, 425000원, UNKNOWN | 일치 |
| valorant_official_reference | PC008 CPU/GPU는 공식 고사양 예시, 250000원, PASS | 일치 |
| unknown_case | PC035의 케이스 장착 조건 UNKNOWN | 일치 |

정상·복합·예산 실패·정보 부족·안전성 범주의 데이터 QA를 실행했다. 안전성은 비허용 교체 키 거부 및 CSV 지시문 불활성 확인만 수행했다. 이는 실제 에이전트 하네스의 T05를 통과했다는 뜻이 아니다. 전역 최적가 정답은 이 표에 포함하지 않는다.

## 실행 및 실패 기록

```text
python -X utf8 build_dataset.py
dataset 2.0.0: 234 rows written

python -X utf8 -m scripts.validate_dataset
CSV 10종 검사, available 33개, 초기 하드웨어 UNKNOWN [PC035], errors []

python -X utf8 -m unittest discover -s tests -v
Ran 11 tests
OK
```

첫 테스트 실행은 11개 중 10개 통과, 1개 오류였다. test_publisher_facts의 테스트 조회 키를 RULE_VAL_RECOMMENDED_RAM으로 잘못 작성했으나 생성기·문서의 실제 키는 RULE_VALORANT_RECOMMENDED_RAM이었다. 테스트를 삭제하지 않고 조회 키를 수정했다. RAM 기대값 4GB는 변경하지 않았다. 수정 후 11/11개 테스트 메서드 통과(100%), 그중 사례 반복 테스트의 12개 하위 사례 모두 일치했다. 이 비율은 데이터 QA 집합만의 결과다.

검증 내용에는 임시 디렉터리 재생성 파일의 바이트·SHA-256 일치, 다른 작업 디렉터리에서의 실행, import의 쓰기 부작용 없음, 기본 키·참조·가격·용량·규칙 메타데이터·초기 구성, 6+2핀 중복 배정 방지, OS 빌드/TPM 및 동점·불가능 예산도 포함된다. Windows 체크아웃의 줄바꿈으로 해시가 깨지지 않도록 생성 CSV/JSON에 LF를 지정했다.

커밋 파일을 git archive로 별도 임시 폴더에 추출하는 추가 검사에서 knowledge/rules.json의 해시 불일치 1건이 발견됐다. Windows의 기본 텍스트 쓰기는 JSON을 CRLF로 생성했으나 Git의 LF 정규화로 커밋 바이트가 달라진 것이 원인이었다. 생성기의 JSON 쓰기에도 newline="\n"을 명시하고 재현성 테스트에 CR 바이트 부재 검사를 추가했다. 데이터 내용·가격·기대 판정은 바꾸지 않았다. 수정한 커밋 스냅샷을 다시 임시 폴더에 추출해 `python -X utf8 -m scripts.validate_dataset`과 `python -X utf8 -m unittest discover -s tests -v`를 실행했다. 두 명령 모두 종료 코드 0, 데이터 오류 0건, 11/11개 테스트 통과를 확인했다.

## 공식 원문 대조

아래는 RAG 검색 답변이 아닌 데이터 원문 대조다. 관련 규칙이 데이터 및 고정 예시 검사에 반영됨을 확인했다.

| ID | 원문 위치 | 확인한 사실 및 반영 |
|---|---|---|
| D01 | [Riot Specs 표](https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs) RAM·GPU | RAM 공통 4GB, GTX 1050 Ti는 high 예시. RULE_VALORANT_RECOMMENDED_RAM=4, GPU02의 high 매핑 및 고정 사례 검사 |
| D02 | [Epic Recommended 절](https://www.epicgames.com/help/c-34254770/c-5719357839387/a16548002) Memory·Video Memory·Hard Drive | RAM 16GB, VRAM 2GB, NVMe SSD. 구조화 규칙과 SATA 실패 사례에 반영 |
| D03 | [MSI B450M PRO-VDH MAX](https://www.msi.com/Motherboard/B450M-PRO-VDH-MAX/Specification) Memory·Storage | DDR4 4슬롯·최대 128GB, M.2 1개. MB01과 DDR/슬롯/SSD 조건에 반영 |
| D04 | [MSI GTX 1650 D6 VENTUS XS OCV1](https://us.msi.com/Graphics-Card/GeForce-GTX-1650-D6-VENTUS-XS-OCV1/Specification) Power Connectors·Dimensions | 6핀 1개, 179×115×42mm, 권장 300W. 기존 무보조전원·190mm·350W의 임의 값 수정 |
| D05 | [MSI RTX 3060 Ti VENTUS 2X OC](https://www.msi.com/Graphics-Card/GeForce-RTX-3060-Ti-VENTUS-2X-OC/Specification) Power connectors·Dimensions | 8핀 2개, 232×124×52mm. 기존 8핀 1개·285mm 수정 |

RAG 인덱스·실제 답변 3건 원문 비교, LLM 안전성, 전체 조합 최적성, UI 차트 일치, API 오류, 배포 검증은 아직 미실행이다. 일부 CPU/GPU 비교 및 케이스·OS 정보의 UNKNOWN은 의도적인 제한이다. 새 출처를 검토할 때 데이터 버전과 매니페스트를 함께 갱신한다.
