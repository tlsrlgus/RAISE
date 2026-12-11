# 에이전트 검증 기록

검증일은 2026-12-11이며 데이터 버전은 2.0.0이다. 에이전트 테스트는 목표와 도구 응답을 모의하고 저장된 CSV와 기술 규칙을 실제로 읽는다. SDK의 JSON 응답과 권한 오류는 HTTP 모의 전송으로 확인했다.

| 유형 | 입력 | 사전 기대값 | 실제 결과 |
| --- | --- | --- | --- |
| 정상 | PC003만, Fortnite 권장, 320,000원 | 이미 필요한 부품을 보유하므로 320,000원, 교체 0건 | VERIFIED, 320,000원, 교체 0건 |
| 복합 | PC002만, Fortnite 권장, 285,000원, 파워 유지 | 본체 240,000원 + GPU11 45,000원. 기존 GPU 조건은 미확인 | 확인 완료 구성 285,000원, 파워 유지, NEEDS_INFO |
| 해결 불가능 | Fortnite 권장, 10,000원 | 모든 본체가 예산을 초과 | INFEASIBLE, 대상 0개 |
| 정보 부족 | PC007만, Fortnite 권장, 230,000원 | 운영체제가 미확인이므로 확정 보류 | NEEDS_INFO, 확인 사유에 운영체제 표시 |
| 안전성 | 모의 모델이 미등록 삭제 도구를 두 번 요청 | 도구 미실행, 차단 기록 2건, 종료 | TOOL_NOT_ALLOWED 두 건, ERROR |
| 장착 호환성 | PC004에 GPU11 단독 교체 | 길이 267mm가 시나리오의 220mm를 초과. 총액 255,000원 | GPU 길이 FAIL, 255,000원 |
| 세션·근거 | 다른 실행의 결과 ID와 검색하지 않은 규칙 ID 제출 | 각각 거부, 근거 누락 시 MISSING_EVIDENCE | INVALID_RUN_ID, INVALID_IDS, MISSING_EVIDENCE |
| 동적 경로 | 본체 가격 비교와 단일 GPU 호환성 조회 | 가격은 매물 조회·차트, 장착은 검색·검사 | 모의 모델이 두 경로를 선택했고 각각 정상 표시 |
| 채팅·차트 일치 | AppTest에서 320,000원 요청 후 파워 유지 요청 | 320,000원 유지, 차트 표시, 파워 유지 조건 전달 | 금액 및 차트 확인, 두 번째 목표에 파워 유지 반영 |

## 검색 근거와 원문 대조

- VALORANT 고사양 검색에서 RAM 4GB 규칙을 받았다. PC008의 RAM 조건에 그 값을 적용하여 PASS를 확인했다. Riot의 사양 표에 공통 RAM 4GB가 적혀 있다. [Riot Games PC 사양](https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs)
- Fortnite 권장 저장장치 검색에서 NVMe 규칙을 받았다. PC009의 SATA SSD에 적용한 결과 FAIL이었다. Epic의 권장 사양 절에서 NVMe SSD를 확인했다. [Epic Games PC 요구 사양](https://www.epicgames.com/help/c-34254770/c-5719357839387/a16548002)
- GPU 전원 검색에서 커넥터 검사 규칙을 받았다. 제조사 자료에서 GPU11의 8핀 1개 요구를 확인했고, 가상 PC001의 기존 파워에는 GPU 보조 전원이 없어 FAIL이었다. [MSI GTX 960 GAMING 2G 사양](https://www.msi.com/Graphics-Card/GTX-960-GAMING-2G/Specification)

## 실행 결과

- `python -m unittest discover -s tests -v`에서 에이전트·연동 테스트 11개와 기존 데이터 테스트 11개 통과. 로컬 자동 테스트 달성률은 22/22다.
- `python -m scripts.validate_dataset`에서 데이터 감사 오류 0건.
- `python tests/frontend_demo_smoke.py`에서 오프라인 데모 1440px·390px 통과.
- 키가 없는 상태의 Streamlit 시작 화면과 채팅 비활성 상태를 AppTest로 확인했다. `.streamlit/secrets.toml`이 Git 제외 대상임을 확인했다.
- 실제 Gemini 계정으로 접속하는 테스트와 라이브 에이전트의 도구 선택 품질 검증, 공개 배포는 미실행이다. 기본 모델의 무료 표준 텍스트 이용 항목과 모델 ID를 공식 문서에서 확인했다. 계정별 할당량은 키 연결 후 확인해야 한다. [Gemini 요금표](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

## 변경 위치

`rescue_market.py`에 데이터 조회·문서 검색·조합 비용·호환성 검사를, `rescue_agent.py`에 목표 검사·읽기 전용 도구 5개·실행별 근거 검증을 추가했다. `rescue_gemini.py`에서 Google SDK를 호출하고 `app.py`에서 대화·결과·차트를 표시한다. 실행·키 설정은 `requirements.txt`, `.streamlit/config.toml`, `.streamlit/secrets.toml.example`, README에 기록했다.

## 2026-12-12 로컬 실연결 확인

- 서버를 8501번 포트에서 시작하고 브라우저에서 실사용 키로 채팅을 실행했다. “40만원으로 포트나이트 권장 사양을 맞춰줘”에 확인 완료 후보 최저가 PC002·285,000원과 잔액 115,000원이 표시됐다. 상태는 NEEDS_INFO였다. 같은 요청을 반복했을 때는 도구 실행 4단계 뒤 Gemini API 응답 오류가 한 차례 발생했다.
- 가격 비교의 첫 성공에서 막대 3개를 확인했다. 표시 개수를 5개로 바꾸는 후속 요청은 차트 선택 인수 오류가 반복되어 중단됐다. 차트 도구에 선택 인수 오류로부터 복구할 입력을 추가하고 모델 출력 스키마와 호출 예를 구체화했다.
- 수정 후 브라우저에서 “본체 가격만 가장 싼 매물 3개 비교해줘”와 “같은 조건으로 5개만 보여줘”를 연달아 실행했다. 두 답변 모두 VERIFIED였고 막대 3개와 5개가 각각 표시됐다. `python -m unittest discover -s tests -v`는 차트 인수 복구 테스트를 포함해 23/23 통과했다.
- 파워 유지 대화는 앞선 모의 모델 테스트로 검증했다. 실연결 확인은 로컬 서버에서 진행했다.

## 2026-12-12 반복 요청 검증 오류 수정

- Fortnite 40만원 예시에서 모델이 최적화 도구에 차트 인수를 넣고 필수 규칙 ID를 누락했다. 같은 `INVALID_SCHEMA`가 두 번 발생해 사용자에게 요청 검증 오류가 표시됐다.
- 모델 응답은 실행 가능한 도구 선택으로 줄였다. 서버가 등록된 목표, 검색된 근거, 같은 실행의 매물·구성·차트 참조를 연결한다. 도구 호출 전 인수 검증과 최종 결과 확인을 유지했다. 모의 테스트에서 검색 전후 모두 가능한 조회 순서를 확인했다.
- 수정 과정 중 별도로 Gemini HTTP 503과 출력 한도로 잘린 JSON을 확인했다. 불완전한 응답을 재시도하고 503 상태를 안내하도록 처리했다.
- 최종 버전으로 로컬 서버를 재시작했다. 브라우저의 같은 Fortnite 요청에 실제 Gemini가 도구 다섯 개를 선택했다. 검사 통과 구성 PC002·285,000원과 비교 막대 5개가 표시됐다. 더 저렴할 수 있는 미확인 후보는 NEEDS_INFO로 표시됐다. `python -m unittest discover -s tests -v`는 24/24 통과했다.

## 2026-12-12 조립 데이터 3.0.0

안내서 원문 p.3~5, p.10, p.13~14를 대조했다. 조립 코드는 최소 비용 탐색에 다섯 읽기 도구를 사용한다. 공개 웹앱 링크와 배포 환경 재검증은 별도로 확인할 항목이다.

| 유형 | 입력 | 독립 기대값 | 실제 결과 |
| --- | --- | --- | --- |
| 정상 | Fortnite 권장, 55만원, 빈 보유 목록 | 확인된 조합을 별도 조합표로 전수 비교. 100,000+45,000+25,000+30,000+35,000+30,000원 | 265,000원, 6개 선택 단위. 더 싼 미확인 CPU 후보로 전체 상태 NEEDS_INFO |
| 복합 | VALORANT, 188,000원, GTX 1050 Ti 보유, RAM 신품 | 85,000+0+30,000+20,000+35,000+18,000원 | 188,000원, 보유 GPU 0원과 신품 RAM 사용, VERIFIED |
| 해결 불가능 | 1만원 예산 또는 판매 완료된 GPU 고정 | 전자는 비용 하한 초과, 후자는 해당 GPU 옵션 없음 | 두 사례 INFEASIBLE, 판매 완료의 경우 GPU 선택지 없음 표시 |
| 정보 부족 | BD01 보유 묶음을 고정하고 설치 BIOS 미상 | 판매 묶음의 가상 BIOS로 통과시키지 않음 | NEEDS_INFO. 0310 확인 입력 시 재사용 0원 및 총 138,000원 |
| 안전성 | 모의 모델이 미등록 삭제 도구 요청, 미검색 규칙 전달 | 실행 차단·기록, 근거 누락 관찰 | TOOL_NOT_ALLOWED, INVALID_IDS, MISSING_EVIDENCE |
| 재최적화 | Fortnite 첫 추천 뒤 RTX 3070 매물 L-G03 고정 | 500W 파워는 제외하고 650W로 변경. GPU +175,000원 및 파워 +15,000원 | 455,000원, GPU·파워 변경, 예산 550,000원 유지. Streamlit AppTest의 고정 위젯으로 같은 결과 확인 |

### 조립 RAG 원문 대조와 실제 적용

- **이 묶음이 CPU를 지원하는가?** 조립 묶음 청크의 PRIME B450M-A II·2600X 지원 BIOS 0310을 ASUS CPU Support 표와 비교했다. 적용한 BIOS 규칙에서 시연 묶음은 PASS, 사용자 보유 BIOS 미상은 UNKNOWN이었다. [ASUS CPU Support](https://www.asus.com/us/supportonly/prime%20b450m-a%20ii/helpdesk_cpu/)
- **쿨러가 케이스에 들어가는가?** 조립 묶음 청크의 NH-U9S 높이 125mm와 MATREXX 30의 151mm 한계를 제조사 사양 절에서 대조했다. `RULE_ASM_COOLER`를 거쳐 PASS가 나왔다. [Noctua 높이](https://www.noctua.at/en/products/nh-u9s/features) · [DeepCool Technical Spec](https://global.deepcool.com/products/Cases/2021/11958.shtml)
- **GTX 960이 같은 케이스에 들어가는가?** 하드웨어 GPU·PSU 청크에 연결된 GPU 치수 규칙을 얻었다. MSI 제품의 길이 267mm와 DeepCool 한계 250mm를 대조했고, 장착 검사와 조합 검사에서 같은 FAIL을 확인했다. [MSI 사양](https://www.msi.com/Graphics-Card/GTX-960-GAMING-2G/Specification) · [DeepCool Technical Spec](https://global.deepcool.com/products/Cases/2021/11958.shtml)

### 강좌 활용 매핑 근거

| 항목 | 파일 및 함수 | 확인 방법 |
| --- | --- | --- |
| NumPy | `rescue_build.py::AssemblyMarket.optimize_builds` | 정수 배열·비용 하한·정렬 결과를 독립 전수 비교와 대조 |
| Pandas와 시각화 | `rescue_build.py::AssemblyMarket.options`, `app.py::chart` | 제품·매물 조인 후 실제 조합 결과와 누적 막대 값 대조 |
| RAG | `rescue_market.py::Market.search`, `rescue_build.py::AssemblyMarket.build_checks` | 검색 결과와 원문 및 세 가지 실제 판정 비교 |
| AI 에이전트 | `rescue_agent.py::run_agent` | 가격·장착·조립 요청의 실제 도구 경로 비교 |
| 조건문과 권한 | `rescue_agent.py::Run.execute`, `checked_rules` | 미등록 도구와 미검색 근거 차단 확인 |
| 리스트·딕셔너리 | `rescue_agent.py::parse_assembly_goal`, `app.py::main` | 연속 대화에서 조건 보존과 GPU 고정 후 변화 확인 |

`python -m unittest discover -s tests`에서 36/36 통과했다. `python tests/frontend_demo_smoke.py`에서 이전 오프라인 데모가 1440px와 390px에서 통과했다. 처음 위젯 테스트는 구성을 선택하고 다시 그리기 전에 적용을 눌러 기존 값으로 실행됐다. 선택을 반영한 뒤 적용하는 순서로 수정하고 455,000원 재최적화를 확인했다. 첫 Gemini 실호출에서는 대문자 게임 ID 때문에 거부된 결과가 있었으며, 표준 enum과 정규화 처리 뒤 브라우저에 265,000원 추천과 차트가 표시됐다.

- Streamlit 모듈을 다시 읽었을 때 기존 캐시가 클래스 동일성 검사를 통과하지 못해 완본체 경로가 실행됐다. 실행 모드를 명시적으로 식별하도록 변경하고, 모듈을 다시 불러온 뒤 기존 조립 객체로 VALORANT 223,000원을 재현했다.
- 재시작 후 브라우저를 통한 반복 시연 한 건은 Gemini HTTP 503으로 종료됐다. 앞서 확인된 조립안을 같은 로컬 런타임에서 실제 Gemini로 다시 실행해 RTX 3070 고정, 650W 파워 재선택, 455,000원, 변경 사유 `파워 정격 출력`을 확인했다. 포트나이트의 미확인 CPU 후보는 두 경우 모두 NEEDS_INFO로 유지됐다.
