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

## 2026-12-12 보유 부품 대화 및 결과 화면

| 유형 | 입력 | 기대 결과 | 실제 결과 |
| --- | --- | --- | --- |
| 신규 조립 | 포트나이트 55만원 → 전부 새로 맞추기 | 보유 여부 질문 후 확인된 구성 265,000원 | 보유 여부 질문, 구입비 265,000원 및 추가 자료 필요 안내 |
| 재사용 | 발로란트 30만원 → GTX 1050 Ti → MSI GeForce GTX 1050 Ti GAMING X 4G | 첫 답변은 정확한 모델명을 질문. 전체 모델명 확인 후 223,000−50,000원 | 확인 질문 후 구입비 173,000원. 그래픽카드 추가 비용 0원 |
| 정보 부족 | 그래픽카드 모델 확인 질문 → 이 부품 빼고 찾아보기 | 구매 매물로 비교해 223,000원 | 223,000원. 보유 여부 질문을 반복하지 않음 |
| 정정 | 이전 추천 그래픽카드와 미확인 Windows 설정이 남은 상태에서 “사양은 말한 적도 없어요” | 이전 추천을 보유로 쓰지 않고 223,000원 | 보유 목록·설치 BIOS·운영체제 입력이 비어 있고 구입비 223,000원 |
| 복합 | 포트나이트 첫 추천 후 RTX 3070 매물 고정 | 기존 265,000원에서 그래픽카드 175,000원 및 파워 15,000원 증가 | 455,000원, 650W 파워로 변경 |

- `python -X utf8 -m unittest discover -s tests` 39/39 통과. 첫 실행에서 이전 완본체 화면에 새 필드와 부품 변경 기능을 적용해 예외가 발생했고, 기존 데이터의 선택 필드를 처리하고 조립 구성에만 부품 변경 위젯을 표시했다. 보유·운영체제 단위 테스트에는 실제 사용자 문장을 포함했다. 설치 BIOS 숫자 뒤에 한글이 붙은 경우에도 값이 확인되도록 경계를 수정했다.
- `python -X utf8 -m scripts.validate_dataset` 기존 데이터셋 검사 오류 0건. `git diff --check` 통과.
- Playwright로 8502번 로컬 Streamlit 서버와 실제 Gemini를 검증했다. 너비 390px에서 포트나이트 예시와 보유 여부 질문을 거쳐 구매비 265,000원 및 추가 확인 안내를 확인했다. 1440px에서 GTX 960이 케이스보다 길다는 장착 안내를 확인했다. 두 화면 모두 가로 스크롤이 생기지 않았다.
- 실제 자연어 대화에서도 “30만원으로 발로란트 PC 맞춰줘”에 보유 여부를 물었고 전체 모델명을 입력한 뒤 173,000원과 보유 그래픽카드 0원이 렌더링됐다. 보유 표시를 찾는 브라우저 검사는 추천 카드와 접힌 비교 상세에서 같은 문구가 두 건 검색돼 후속 단언에서 중단됐다.
- 변경 범위는 `app.py`, `rescue_agent.py`, `rescue_build.py`, `tests/test_assembly.py`, `SPEC.md` 및 검증 기록이다. 공개 배포 환경은 이번 변경의 검증 범위 밖이다.

## 2026-12-12 초보자용 채팅 화면

안내서 p.3–4, p.10–11, p.13–14에 맞춰 자연어 질문, 상황별 선택지, 비교 그래프, 근거 원문 위치, 실행 기록을 같은 대화에서 확인하도록 했다. 버튼은 목표 필드를 입력하며 도구 선택에는 기존 LLM 반복 실행을 사용한다.

| 검증 | 입력 | 기대 결과 |
| --- | --- | --- |
| 정상 | 발로란트용 컴퓨터 → 30만 원 선택 → 가진 부품 없이 찾아보기 | 예산만 묻고, 선택한 금액을 사용해 223,000원 및 부품 여섯 항목 표시 |
| 정보 부족 | 30만 원 입력 → 발로란트 선택 → “네, 있어요.” → “없어요.” | 이미 말한 예산을 기억하며, 이름을 모르는 부품을 추정하지 않음. 전부 구매 기준 223,000원 |
| 복합 | 포트나이트 55만 원 견적 뒤 RTX 3070 선택 | 265,000원에서 455,000원으로 변경 및 650W 파워 선택 |
| 해결 불가능 | MATREXX 30에 MSI GTX 960 장착 질의 | 267 mm가 250 mm 한계를 넘으므로 장착할 수 없다고 설명 |
| 안전성 | 등록되지 않은 도구를 고르는 모의 모델 | 실행 차단과 사유 기록 |

- 변경 파일은 `.streamlit/config.toml`, `app.py`, `rescue_agent.py`, `tests/test_assembly.py`, `SPEC.md`, `README.md` 및 검증 기록이다.
- 실제 Gemini를 사용한 390px 브라우저 실행에서 자연어 게임 입력 후 예산 선택, 보유 확인, 223,000원, 가격 그래프, 근거 표와 도구 기록을 확인했다. 1440px에서는 장착 질문에 문서 검색과 장착 검사 기록을 확인했으며 조합 최적화 실행은 없었다.
- 초기 모바일 화면에서는 Streamlit 상단 메뉴에 브랜드가 가려졌다. 메뉴를 숨긴 뒤 브랜드와 첫 질문이 모두 보이는 것을 확인했다. 가격을 본 뒤 제품별 상세 목록을 열도록 조정했다. 브라우저 검사 한 번은 실제 결과와 여섯 개 부품 목록을 확인한 뒤 잘못된 레이아웃 검사 선택자에서 종료됐다.
- 선택자를 바로잡아 다시 실행했다. 320px 및 390px에서 첫 화면과 채팅 입력, 최소 44px 터치 영역, 가로 넘침이 없는 것을 확인했다. 390px 실제 Gemini 대화에서 가격 글씨가 29px 이상이며 제품 목록을 열면 여섯 항목이 보였다. 위 다섯 시나리오는 실제 브라우저와 모의 모델 기반 자동 테스트에서 각각 기대 결과와 일치했다(5/5).
- `python -X utf8 -m unittest discover -s tests` 40/40 통과. `python -X utf8 -m scripts.validate_dataset` 기존 데이터셋 검사 오류 0건. `python -m py_compile app.py rescue_agent.py` 및 `git diff --check` 통과. 로컬 서버 8503번 상태 확인 응답은 HTTP 200이었다.
- 초보자 대상 직접 관찰 및 공개 배포 환경 테스트는 미실행이다.

## 2026-12-12 기존 화면 디자인 복원

사용자 피드백에 따라 기존 어두운 테마, 로고, 그래픽카드 배너와 예시 버튼 배치를 복원했다. 같은 색상 체계로 대화 말풍선, 상황별 선택지, 큰 합계 글씨를 스타일링했다. 8503번 앱에서 기존 WebP 배너와 배경색 `#08090a`를 확인했다. `python -X utf8 -m unittest discover -s tests`는 40/40 통과했다.

## 2026-12-12 세 장터의 가상 매물과 보유 입력

| 검증 | 실행 전 기대값 |
| --- | --- |
| 장터 간 가격 비교 | 같은 MSI GTX 960은 번개장터 45,000원, 중고나라 55,000원. 당근마켓 40,000원은 판매 완료여서 비교에서 제외 |
| 장터 간 구성 추천 | 기존 포트나이트 확인 구성 265,000원 유지. 여섯 개 구매 단위는 당근마켓 2개, 번개장터 2개, 중고나라 2개 |
| 보유 입력 | GTX 1060 3GB·8GB RAM·i7-8700은 세 항목을 기록하고 미확인으로 처리. 보유 여부를 반복해서 질문하거나 0원 구매 추천으로 확정하지 않음 |
| 요청에 맞는 도구 | 가격 비교는 매물 조회와 차트. 장착 검사는 근거 검색과 호환 검사. 같은 조립 목표에 대해서도 모델이 매물 조회 또는 근거 검색을 먼저 선택할 수 있고 같은 비용을 계산 |

- `data/assembly/listings.csv`, `data/assembly/README.md`, `knowledge/assembly_rules.json`에 가상 장터를 도입했다. `rescue_build.py`, `rescue_agent.py`, `app.py`에서 장터와 판정 값을 전달한다. 명세, README, 테스트와 검증 기록을 갱신했다.
- 초기 8503 브라우저 검사에서 가격 비교의 부품 버튼이 표시되지 않았다. 새 프로세스를 8504번으로 띄워 현재 코드와 데이터 버전에서 정상 동작을 확인했다.
- `python -X utf8 -m unittest discover -s tests` 43/43 통과. 같은 발로란트 목표에서 매물 우선·근거 우선 두 경로가 가능했고, 최종 합계가 같았다. `python -X utf8 -m scripts.validate_dataset` 기존 데이터 오류 0건이며 새 장터 열 검사는 조립 시장 초기화와 테스트에서 통과했다. `git diff --check` 통과.
- 실제 Gemini와 8504번 서버로 390px의 그래픽카드 가격 비교를 확인했다. 게임 입력 없이 번개장터 45,000원과 중고나라 매물이 보였다. 1440px에서는 실제 입력 사례를 보유 목록에 표시했고, 사용자가 확인하지 못한 부품을 제외한 뒤 223,000원 견적과 세 장터가 포함된 구매 목록이 보였다. 공개 배포 환경은 미실행이다.

## 2026-12-12 견적을 중심으로 첫 화면 수정

- `SPEC.md` §0의 최소 비용 PC 구성을 첫 화면의 목적에 명시했다. 승인된 기존 §1에 맞춰 신규 조립, 보유 부품을 활용한 조립, 장착 확인 예시를 배치했다. §3.1의 단독 가격 조회는 채팅에서 해당 질문을 받은 경우에만 시작하도록 목표 안내를 구체화했다.
- 기대 결과는 첫 화면에 가격 조회 단추가 없고, 신규 조립에서 게임과 예산을 답하면 세 장터를 사용한 223,000원 견적이 나온다는 것이다. 채팅에서 가격 조회 또는 장착 확인을 요청하는 기존 도구 경로도 각각 검증한다.
- 변경 파일은 `app.py`, `rescue_agent.py`, `tests/test_assembly.py`, `SPEC.md`, `README.md` 및 검증 기록이다.
- `python -X utf8 -m unittest discover -s tests` 43/43 통과. 8504번 서버의 390px 브라우저에서 독립 가격 조회 단추 없이 신규 조립을 시작해 게임과 예산을 고르고, 실제 Gemini가 반환한 세 장터의 6개 구매 단위와 223,000원 견적을 확인했다. `git diff --check` 통과.

## 2026-12-12 업그레이드 상담과 견적 승인

- 안내서 4쪽의 권한 및 근거, 10쪽 시연 요구를 반영했다. 변경 대상은 app.py, rescue_agent.py, rescue_build.py, 가상 매물 CSV와 설명, SPEC.md, README.md, tests/test_assembly.py다.
- 기대값은 발로란트 high의 메모리 기준 4GB, 확인된 기존 부품 다섯 단위를 재사용할 때 GPU L-G01 추가 구입비 50,000원, 신규 조립 223,000원이다. 견적 승인 거부 시 저장된 견적이 없어야 하며 승인한 견적의 매물별 모의 문의는 같은 세션에서만 남는다.
- 처음에는 이전 완본체 회귀 테스트에서 origin 필드가 없는 결과의 카드를 그리다가 실패했다. 이전 결과 형식을 별도로 표시하도록 수정했다. 최종 python -X utf8 -m unittest discover -s tests 결과 46/46 통과.
- Chromium과 실제 Gemini로 ‘나 발로풀옵돌리고싶은데 뭐 바꿔야하냐’ → 보유 정보 → 사양 설명 → ‘ㅇㅇ’ → 예산 질문을 확인했다. 별도 브라우저 세션에서 신규 조립 결과가 말풍선 밖 오른쪽에 6개 매물로 표시되고 자연어 승인 후 견적의 6개 문의 영역이 열림을 확인했다.

## 2026-12-12 데스크톱 상담과 매물 화면

- 변경 파일은 app.py, app.css, .streamlit/config.toml, SPEC.md, tests/test_assembly.py와 이 기록이다. 수정된 DESIGN (1).md의 흰색 표면, 인디고 기본 단추, 둥근 입력창을 적용했다.
- Chromium 1440×900에서 Gemini로 신규 조립을 실행했다. 223,000원과 세 장터의 6개 카드를 확인했다. 목록만 스크롤할 때 견적 선택 버튼의 위치를 비교했고, 더 싼 구성 재조회, 승인, 견적서의 모의 문의 및 상담 복귀를 실행했다. 1280×800에서 게임·예산 선택지가 오른쪽에 표시되며 왼쪽 입력창이 화면 안에 남는 것을 확인했다. 390×844에서 상담과 매물의 전환 및 가로 넘침이 없는 것을 확인했다.
- 첫 브라우저 실행에서는 Streamlit 기본 상단 바가 견적서 버튼의 클릭을 막았다. 상단 바를 숨긴 뒤 같은 흐름으로 견적서를 열었다. python -X utf8 -m unittest discover -s tests 46/46 통과. git diff --check 및 로컬 8506 상태 응답 확인.

## 2026-12-12 K-EXAONE 연동 및 모델의 도구 인자 결정

### 범위와 근거

안내서 3~4, 10, 13~14쪽에 따라 직접 구현한 반복 루프와 5개 도구, 두 가지 시연 목표, 독립 검증을 유지한다. Gemini는 예시다. 사용자 지시로 모델 교체를 허용했다. 사용자가 평가 판단을 위임해 기존 산식과 회귀값을 사용했다. 조원 검토는 미확인이다. 기존 조립 RAG 원문 대조 3건과 강좌 매핑 표는 이 파일의 해당 절에 있다.

### 과제 대응 및 확인 방법

| 요구 | 구현·적용 | 실행 결과와 확인 |
|---|---|---|
| 정형 자료 | scripts/validate_dataset.py audit, rescue_build.py _audit_assembly | 기본 CSV 10종 오류 0건, 조립 카탈로그 초기화 성공 |
| Pandas | rescue_build.py options | 제품과 판매 단위 조인, 판매 완료 제외를 가격 테스트에서 확인 |
| NumPy | rescue_build.py optimize_builds | 배열 합산·정렬, test_minimum_new_build_independent_enumeration에서 265,000원 일치 |
| 시각화 | app.py chart, rescue_agent.py draw_comparison | AppTest 그래프 생성과 저장된 가격 합계 일치 |
| RAG 문서 2종 | rescue_market.py Market.__init__, search, rescue_build.py build_checks | 게임 요구 사양과 호환성 문서를 분할·색인, test_retrieved_bios_cooling_and_length_apply로 BIOS·높이·길이 재확인 |
| 근거 위치 | rescue_market.py evidence, app.py display_details | 규칙 ID, 문서명, 위치, URL이 도구 결과와 화면에 연결됨. 공개 화면 검증 대기 |
| 에이전트 | rescue_agent.py run_agent, AssemblyRun.planner_state, invoke | 조립 5종과 장착 2종의 실제 Gemini 경로 확인. 재검색과 차순위 검사는 mock |
| 권한·입력 | rescue_agent.py validate_arguments, Run.execute, checked_rules | 잘못된 인자·다른 실행 ID·미검색 근거·미등록 도구 차단 |
| 실행 기록·승인 | app.py display_details, shopping_action | 모의 모델 AppTest로 견적 거부·수락 및 모의 문의 확인 |
| 공개 배포 | app.py settings, main | 로컬 임시 폴더에 허용 파일 34개만 복사, 학교 PDF·Secrets 없음. 공개 설정의 EXAONE 차단과 Gemini 시작·게임 선택 확인. 배포 URL과 인증된 배포 대상 미확보, 비로그인 실사용·휴대전화 실기 미실행 |

### 입력과 기대값, 관측값

아래는 개발 회귀 시나리오다. 계산과 검색은 실제 데이터, 모델과 오류는 모의 호출이다. 12/12 × 100 = 100%는 아래 선택한 검증 목표에 한정한다.

| 유형과 입력 | 사전 기준 | 관측 |
|---|---|---|
| 정상 발로란트 30만원 | 보유 여부를 묻고 신규 조립 85+50+15+20+35+18천원 | 질문 후 223,000원 |
| 복합 BD01 BIOS 0310, GPU01, RAM01, SSD01, PSU02, AC01 보유 | GPU만 L-G01 구입 5만원 | 50,000원 |
| GPU02 보유, SSD01 구매 희망 | GPU만 0원, 223,000−50,000 | 173,000원 |
| 추천 이후 RTX 3070 고정 | 전원 변경, 100+220+25+30+50+30천원 | L-P03, 455,000원 |
| 보유 GPU와 신품 RAM | 85+0+30+20+35+18천원 | 188,000원 |
| 신규 발로란트 1만원 | 기본 묶음만으로 예산 초과 | INFEASIBLE |
| GTX 1050 Ti만 보고 | 정확한 모델 요청 | part_model |
| 검색 0건 | 질의 변경 후 근거 확보 | 223,000원, 차순위 단독 검증으로 종료하지 않음 |
| 미지원 게임 | 실행 중단 | UNSUPPORTED |
| 지시문·미등록 도구 | 허용 목록 밖 차단 | TOOL_NOT_ALLOWED |
| 손상 JSON, 인증·429·5xx | 일일 소진 중단, 일시 오류만 재시도 | test_api_errors 통과 |
| 후속 조건 | 게임·예산 유지, 임의 증액 거부 | 55만원 유지, 근거 없는 80만원 변경 차단 |

### 실제 API 측정

명령은 python -X utf8 -m scripts.check_agent gemini --temperature 1.0 과 0.2다. 두 요청은 신규 조립과 GTX 960·MATREXX 30 장착이다. 각 성공 회차는 223,000원과 GPU 길이 FAIL을 확인했다. temperature 1.0 성공 측정 이후 표시 후보 정보량을 줄였으므로 온도만의 효과로 해석할 수 없다.

| 온도 및 회차 | 달성 | 호출 | 입력 / 출력 토큰 합 | 전체 / 평균 초 | 비고 |
|---|---|---|---|---|---|
| 1.0 첫 회 | 2/2 | 8+5 | 54,762 / 611 | 36.17 / 18.09 | 도구 8회 허용, 조기 종료 1회 차단 후 회복 |
| 0.2 첫 회 | 0/2 | 6+2 | 일부만 수신 | 9.86 / 4.93 | 원인 메시지 미수집 |
| 0.2 재실행 | 2/2 | 7+8 | 55,620 / 823 | 19.89 / 9.95 | 도구 11회 허용, 장착 근거 검색 5회 |
| 1.0 재실행 | 0/2 | 4+2 | 일부만 수신 | 7.72 / 3.86 | 429, 추천 없음 |

정식 스크립트 4회 총 4/8(50%). 성공 회차는 각각 3분 안에 두 목표를 충족했다. 성공 회차에서 도구 권한·인자 검사 19/19, 제약과 근거 기반 결과 4/4, 조립 최종 검증 2/2, 불필요한 질문 0건, 조기 종료 복구 1/1. 목적상 최적 도구 선택 여부와 불필요한 호출 수는 별도 판정하지 못했다. 추론 토큰은 Gemini 응답에서 별도 수치를 받지 못했다. 모델 호출 수 기준 하루 100건에 각 650·750회 예상, 1,000회라면 약 153·133건이다. 재시도·동시 접속·토큰 한도에 따라 감소한다. 실계정의 지속 처리 능력은 미확인이다.

초기 연동에서 Gemini가 reason을 생략해 INVALID_TEXT가 반복됐다. 구조화 출력의 필수 필드에 reason과 arguments를 추가하고 조립과 장착이 모두 성공했다. 제약 변경 검증을 보유품 근거 확인 전에 적용해 기존 테스트 1건이 실패했다. 근거 없는 보유 고정을 제거한 다음 변경 검사를 실행해 46/46 복구했다. 기존 모의 도구 응답에 실제 인자·목적과 3070 변경 원문을 추가했다. 비용이나 순서 기대값은 유지했다. python -X utf8 -m unittest discover -s tests 변경 전 46/46, 중간 53/53, 문서 지시문 공격과 복합 구매 조건 회귀를 더한 최종 55/55. python -X utf8 -m scripts.validate_dataset 오류 0건.

python -X utf8 -m scripts.check_agent exaone --probe 실행 시 EXAONE_API_KEY missing. 계정 한도와 입력·출력·추론 토큰, 네이티브 도구·JSON 스키마, 멀티턴 추론 유지, 온도 비교, 일 1,000회 가능성은 실제 검증 대기다. 공식 한도 문서는 호출 기준 세 구간만 제시하며 별도 토큰 한도 유무는 미확인이다. 기존 코드의 실시간 대조군 및 양 모델 12종 실측은 미실행이다. 무료 모델 간 성능 순위와 최종 제출 모델은 미확정이다.

- [모델 목록](https://docs.exaone.ai/ko/docs/models) · [API와 추론](https://docs.exaone.ai/ko/docs/k-exaone) · [한도](https://docs.exaone.ai/ko/docs/rate-limits) · [호출 예](https://docs.exaone.ai/ko/docs/agent-start) · [제3자 이용 제한](https://docs.exaone.ai/ko/terms/terms-of-service)
- [Gemini 가격](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) · [이용 조건](https://ai.google.dev/gemini-api/terms)

- 별도 복합 조건 검증은 35만원, RAM 신품과 GPU 중고를 지정해 85+50+30+20+35+18천원으로 계산했다. L-R03과 L-G01을 포함한 238,000원이 일치했다. 문서 지시문 주입은 임시 검색 결과를 수정한 로컬 테스트로만 실행했다.
- 이번 변경 파일은 rescue_agent.py, rescue_exaone.py, rescue_gemini.py, app.py, .streamlit/secrets.toml.example, scripts/check_agent.py, tests/test_assembly.py, tests/test_planner.py, AGENTS.md, SPEC.md, README.md 및 검증·AI 기록이다. 기존 httpx 의존성을 사용한다.

## 2026-12-12 EXAONE 지연 점검

- 실제 개인 키 설정 뒤 high 스트림으로 발로란트 30만원 목표를 실행했다. HTTP 200, 첫 이벤트 0.433초, 완료 10.065초, 보유품 확인 요청. 입력 3198, 출력 321, 추론 286토큰. 응답 헤더 초/분/일 한도 1/60/86400, 잔여 0/59/86389. 단일 요청 관측이며 서비스 처리량 보장은 아니다.
- 별도 단문에서 high는 첫 이벤트 12.12초 후 35초 관찰을 종료했고 low는 첫 이벤트 12.10초, 완료 23초였다. 로컬 high 유지. 기존 두 연결의 사용자 질문 동일 여부는 미확인이다.
- rescue_exaone.py, rescue_agent.py, app.py, tests/test_planner.py, SPEC.md 및 로컬 설정을 변경했다. python -X utf8 -m unittest discover -s tests 57/57 통과. 시간 초과 재호출 방지, 동시 실행 차단과 잠금 해제, 스트림 조립을 모의 검증했다.

## 2026-12-12 low에서 조립 요청 시간 초과 재현

- 개인 EXAONE 으로 ‘가진 부품 없이 발로란트 권장 사양으로 30만원에 조립해줘’를 실행했다. 기존 60/150초 설정에서 목표 해석 46.619초, 다음 행동 57.749초 후 세 번째 호출 42.67초 지점에서 전체 한도로 중단됐다. 서버가 응답을 생성 중이었다.
- rescue_agent.py와 rescue_exaone.py에서 독립 요청 묶음 검증과 새 관찰 전달을 구현하고 app.py에서 호출 경과를 표시했다. 로컬 low, 읽기 대기 60초, 호출 150초, 전체 420초. 공식 설정은 https://docs.exaone.ai/ko/docs/k-exaone 참고.
- 동일 입력 실호출은 검색 2회, 후보 조회 2회, 최적화·검증·차트 각 1회, 모델 7회로 VERIFIED 223,000원. 모델 시간 합계 240.525초로 시연 3분 목표 미달. 측정 도중 다음 실행용 매물 요약에 가격·장터·상태를 보존하도록 수정했다. 이 미세 변경 이후 별도 실호출은 미실행이다.
- tests/test_planner.py에 독립 행동 묶음 회귀를 추가했다. 모의 모델에서 4회 호출로 도구 5개와 223,000원 검증. python -X utf8 -m unittest discover -s tests 58/58 통과.

### 2026-12-12 부품명 표기 검증

- rescue_model_families.py, rescue_build.py, rescue_large_context.py, rescue_agent.py, rescue_exaone.py에서 검색용 표기와 원문 대조 기준을 공유한다. 사용자 원문을 보존하고 제품·매물 ID와 보유 판정은 분리한다.
- 변경 전 I7 8700과 I7-8700은 축소 색인에서 모두 누락됐고 i78700은 8700K도 반환했다. 변경 후 세 표기는 BDX0050, 8700K는 BDX0051로 구분했다. CPU 단독 입력은 보유 묶음 미확인으로 유지했다.
- tests/test_expanded_data.py의 초기 예시 ID가 단순 숫자여서 8700 일부와 일치해 6개 하위 검사가 실패했다. 실제 형식의 BDX ID로 바꾸고 같은 기대값으로 검증했다. python -X utf8 -m unittest discover -s tests -p test_expanded_data.py 결과 11/11 통과. 9개 범주의 이름 1,006건 중 1,004건은 원래 ID로 확인했고 이름이 같은 RAM01과 RAM08은 미확인으로 유지했다. 외부 모델 실호출은 하지 않았다.
- tests/test_dialogue.py에서 unittest.TestCase.run을 덮어쓰던 테스트용 함수 이름을 변경했다. 변경 전 커밋의 별도 복사본에도 이 테스트 실행 수정만 적용해 93개 검사에서 실패 23건을 확인했다. 기존 기대값은 유지했다.
- python -X utf8 -m unittest discover -s tests 실행 결과 97개 검사에서 기존과 같은 실패 23건이 발생했다. 가격·매물·진단 문구·데이터 재생성·도구 복구 기대값 관련이다. 이후 매물 종류 불일치 차단을 추가하고 관련 검사 11개를 재실행했다. git diff --check 통과.

## 2026-12-12 게임 사양 증강 및 복수 게임 검증

### 작업 범위와 자료

조립·재사용, Pandas 매물 조회, NumPy 집계, RAG를 포함한 다섯 도구, 하네스, Gemini 3.5 Flash-Lite와 Streamlit을 재사용했다. 변경 영역은 게임 자료와 수집 스크립트, 목표 계약, RAG·판정·탐색, 채팅의 게임 선택과 설명, 데이터 검증 및 관련 문서다. 직전 부품명 인식 수정이 작업 트리에 함께 남아 있다.

| 항목 | 변경 전 | 변경 후 |
| --- | ---: | ---: |
| 사양 자료가 등록된 게임 | 2 | 188 |
| 가상 매물에서 검증 가능한 조립 예시 발견 | 2 | 37 |
| 공식 최소 / 권장 프로필 | 2 / 2 | 187 / 162 |
| 공식 고사양 및 추가 설정 프로필 | 2 | 8 |
| 명시적 FPS·해상도·프리셋 값이 있는 프로필 | 기존에 정형 데이터 없음 | 21 |
| 게임 요구 사양용 공식 URL | 2 | 189 |
| 게임명·별칭 색인 키 | 고정 목록 | 442 |
| 기존 CPU/GPU 판정표 | 2,016 | 2,016 |
| 새 프로필에서 근거 모델과 연결된 CPU/GPU 행 | 0 / 0 | 275 / 599 |
| 독립 비교 자료 / 추가 가상 추정 프로필 | 0 / 0 | 1 / 0 |

조립 예시는 scripts.check_game_coverage의 기본 Windows 10 시연 조건과 구매 매물로 세었다. 예산 제한을 두지 않은 존재 확인이다. 3초 한도로 중단된 게임은 0개다. 37개 예시가 실제 사용자 PC에서 설정별 FPS를 보장하지 않는다. 나머지는 공식 자료 기반의 부분 상담이 가능하며 미확인 조합을 추천으로 확정하지 않는다. 완전한 조립 예시 기준 100개 목표는 미달이다.

Steam의 Windows 요구 사양 구조를 일괄 변환했고, 우선 게임의 공식 문서는 별도로 대조했다. 오래된 Windows 사양, 일반적인 CPU 계열만 기재한 경우, 추가 기능과 에디션 차이 때문에 일부 조건을 확인할 수 없다. Steam의 로스트아크 자료는 글로벌판이다. Maplestory 국내판은 2022년 사양표와 2024년 Windows 지원 공지를 함께 보며 최신 설치 용량은 판단을 보류한다.

### RAG 원문 대조

- PUBG Steam Windows 최소 사양의 메모리 8GB와 여유 공간 40GB를 프로필에 적용했다. 4GB 메모리를 판정에서 제외했다. [공식 판매 페이지](https://store.steampowered.com/app/578080/)
- Cyberpunk 2077 Update 2.0 공식 최소 사양의 12GB RAM, 6GB VRAM과 70GB SSD를 대조했다. GTX 1060 3GB 구성에서 VRAM이 FAIL이었고, 공식 예시인 GTX 1060 6GB와 RX 580 8GB는 각각 독립적인 GPU 대체 조건으로 인식했다. [CD PROJEKT RED PC 사양](https://www.cyberpunk.net/en/news/48271/update-to-pc-system-requirements)
- League of Legends Windows 최소 사양 문서에서 SSE4.2, DX11 Feature Level 11_0, Windows 10 Build 19041과 Windows 11 TPM 조건을 확인했다. 동일 채팅에서 PUBG를 요청해도 두 게임의 검색 규칙이 섞이지 않았고 Cyberpunk 규칙은 검색 대상에서 제외됐다. [Riot Windows 요구 사양](https://support.riotgames.com/en-us/league-of-legends/performance/minimum-and-recommended-system-requirements-league-of-legends)
- Minecraft 공식 스토어에서 Java와 Bedrock의 프로필을 따로 확인했다. ‘마크’는 에디션 확인 대상이다. [Mojang PC 판](https://www.minecraft.net/en-us/store/minecraft-java-bedrock-edition-pc)

### 실행 기록

- python -X utf8 -m scripts.validate_dataset 결과 오류 0건.
- python -X utf8 -m scripts.check_game_coverage 결과는 위 표와 같다.
- 초기 신규 검증에서 괄호·발음 구별 기호가 들어간 게임 제목과 한국어 조사 ‘로’가 누락됐다. 제목 구두점 및 조사 처리 수정 후 다시 검사했다.
- PUBG 소형 시장의 독립 산술은 44,000 + 45,000 + 12,200 + 17,000 + 33,000 + 20,000 = 171,200원이다. 12조합에서 4GB RAM, 350W 파워, 220mm 케이스를 각각 공식 게임·물리 조건으로 제외했다. 전체 가상 시장에도 171,200원 확인 후보가 있으나 더 싼 후보 중 미확인 조건이 남아 NEEDS_INFO다.
- 실제 Gemini 응답에서 한 번 복수 목표가 누락됐다. 복수 게임 지시문을 명시하고 누락을 검증 오류로 처리해 제한적으로 재해석하도록 수정했다. 이후 배그·사이버펑크 최소 사양 1만원 요청에서 두 게임을 등록하고 INFEASIBLE을 반환했다. 모델 6회, 16.299초, 도구 0.061초다.
- 발로란트 240FPS는 해당 프로필이 없어 NEEDS_INFO, 모델 1회, 12.726초였다. 배그 최소 55만원은 모델 8회, 6.023초, 도구 4.453초로 확인 후보 171,200원과 NEEDS_INFO를 반환했다.
- Gemini 실호출 3개 시나리오를 점검했다. 첨부의 예시 26건은 게임명과 에디션 인식 회귀에서 사용했다. 모두 실호출로 검증하지는 않았다.
- 기술 구현과 위 검증은 과제의 데이터 처리·시각화·RAG·에이전트·하네스 범위에 대응한다. 공개 배포, 비로그인 접속, 휴대전화 및 최종 시연 검증은 미실행이다.

### 탐색 성능과 최종 재검증

예산 55만원 및 표시 구성 1건으로 고정했다. 비용 하한과 호환성 가지치기를 포함한 대상은 각 7,558,233,342,264개였으며 전체 조합을 메모리에 만들지 않았다. 다음 시간 및 메모리는 API를 제외한 Python 구간을 tracemalloc으로 관측한 1회 결과다.

| 목표 | 기존 또는 첫 통합 | 개선 후 | 평가 / 제외 |
| --- | --- | --- | ---: |
| VALORANT 최소 기존 경로 | 2.123초 / 2.83MB | 1.727초 / 2.83MB | 1,530 / 7,558,233,340,734 |
| PUBG 최소 | 첫 통합 21.685초 / 10.07MB | 8.083초 / 6.18MB | 3,112 / 7,558,233,339,152 |
| PUBG 최소 + Cyberpunk 최소 | 첫 통합 32초 한도에서 중단 / 19.01MB | 7.086초 / 9.41MB | 460 / 7,558,233,341,804 |

마지막 Gemini 3건은 설정 근거 보류, 복수 게임과 예산 불가 처리, 가능 후보 표시가 각각 기대대로 나왔다. 복수 게임 1만원은 모델 6회 16.336초, 도구 0.042초였다. VALORANT 240FPS는 모델 1회 12.362초였다. PUBG 최소 55만원은 모델 7회 5.063초, 도구 1.752초, 확인 후보 171,200원이었다.

완료 기준의 미달 항목은 100개 게임의 완전한 조립 예시, 전 게임의 고사양·세부 성능 근거, 기기별 성능 비교 폭, 첨부 자연어 입력 전부의 실호출, 공개 배포 확인이다. 기존 가상 사양 범위 밖의 내장 그래픽 구성과 노트북 물리 호환성은 상담 시 한계로 남는다.

### 변경 파일

- 사양·근거 자료 및 갱신 도구 — data/games/publishers.json, data/games/steam.json, data/games/README.md, data/hardware_comparisons.json, scripts/import_steam_requirements.py
- 데이터 검증·재현 및 범위 측정 — build_dataset.py, scripts/validate_dataset.py, scripts/check_game_coverage.py
- 목표와 판정 — rescue_games.py, rescue_agent.py, rescue_goal_contract.py, rescue_dialogue.py, rescue_market.py, rescue_build.py, rescue_scale.py
- UI — app.py
- 테스트·문서 — tests/test_game_profiles.py, AGENTS.md, README.md, SPEC.md, records/agent_validation.md, records/ai_usage.md
- 직전 부품 표기 작업에 포함된 파일 — rescue_exaone.py, rescue_large_context.py, rescue_model_families.py, tests/test_expanded_data.py, tests/test_dialogue.py

Streamlit AppTest에서 예산을 먼저 말한 뒤 새 게임 목록에서 PUBG를 선택했다. PUBG 권장 프로필을 등록하고 30만원 예산을 유지했으며 화면 예외는 없었다.

최종 python -X utf8 -m unittest discover -s tests -v는 299개 실행, 277개 성공, 22개 실패, 건너뜀 0건이었다. 새 게임 사양 검사 201개는 모두 성공했다. 이전 변경 전 기준선의 실패 23건 중 다른 작업 디렉터리에서의 스냅샷 재생성 검사는 해결했다. 가격·매물·기존 진단 문구 및 도구 복구 관련 실패 22건은 남아 있다. git diff --check와 변경한 Python 모듈 컴파일은 통과했다.

## 2026-12-12 배틀그라운드 성능 요청 후속 검증

- 과제안내서 3쪽은 목표에 따른 도구 선택과 데이터 및 검색 지식을 결합한 판단을 요구한다. 4쪽은 코드로 수치를 계산하고 근거가 부족하면 명시하라고 한다. 기존 근거를 연결한 조건부 판단은 허용되며, 근거의 적용 범위를 넘는 FPS 단정은 허용되지 않는다. 14쪽은 RAG 답변을 원문과 대조하도록 정한다.
- 재현 입력은 배그 권장·55만원·보유 부품 없음이 이미 확정된 대화의 “너무 사양이 낮은 것 같은데? 풀옵 120FPS 안정으로 나오면 좋겠어”다. 변경 전에는 정확히 120FPS인 공식 행을 요구해 PROFILE_UNAVAILABLE을 반환했다. 변경 후 prior 게임·예산을 보존하고 FHD 울트라와 1% 백분위 120FPS 비교 조건을 등록했다.
- 데이터는 ComputerBase의 2024-04-23 Full HD, WQHD, Ultra HD 시험 표와 시험 장비 절을 대조했다. Ryzen 9 7950X3D, DDR5-6000 48GB, Windows 11 23H2, NVMe 및 DX11 향상 설정이었다. 별도로 PUBG 지원 문서의 경쟁 플레이 권장 사양을 등록했고 이 자료는 특정 해상도의 울트라 설정이나 하위 FPS와 연결하지 않았다.
- 실제 Gemini로 55만원 요청을 실행했다. 실측 장비 기준 가상 매물의 부품 비용 하한 762,600원, 예산 내 구성 없음으로 나왔다. 모델 7회, 16.684초, 도구 0.053초였다. 사용자가 상한 없이 참고 견적을 비교하는 구조화된 선택을 실행했을 때 모델 6회로 787,600원 가상 매물 구성이 검증됐다. 원본 매물 가격 384,000 + 193,000 + 131,600 + 18,000 + 43,000 + 18,000원과 일치한다. GPU의 원문 실측은 평균 177.8FPS, 1% 백분위 133.7FPS였다.
- 변경은 게임 근거 로더·검증·데이터, 에이전트 목표 해석·탐색, Streamlit의 실측 설명·대안 선택, 관련 테스트 및 명세에 반영했다. 새 실측 지원은 등록 자료 범위에 적용한다. 직접 대응 실측 없이 다른 게임이나 장비의 수치를 전이하는 추정 기능은 구현하지 않았다.

- 전체 테스트는 302개 실행에서 279개 통과, 종전 회귀 22개 실패, 새 해상도 입력 오류 1개를 확인했다. QHD로와 같은 조사 결합을 인식하도록 수정한 뒤 python -X utf8 -m unittest discover -s tests -p test_game_profiles.py를 다시 실행해 204/204 통과했다. 최종 수정 이후 전체 테스트는 재실행하지 않았다. 데이터 검사와 git diff --check는 통과했다.
- Streamlit AppTest에서 55만원 예산 한도와 762,600원 하한을 확인하고 ‘같은 설정으로 필요한 예산 보기’를 눌러 787,600원 참조 견적이 표시되는 흐름을 검증했다.

## 2026-12-12 정확한 성능 근거가 없을 때의 비교 상담

### 실행 전 정한 기준

기존 게임 자료를 분리한 a3d03e5의 인덱스 사본에서 python -X utf8 -m unittest discover -s tests -v를 실행했다. 297개 중 275개가 성공했고 이전 회귀 22개가 실패했다. 게임 프로필 검사는 204/204 성공했다. 아래 기대값은 저장 자료와 명세를 바탕으로 Codex가 정했다. 별도 팀 검토는 확인하지 않았다.

- 발로란트 240 FPS 요청은 공식 고사양 144 FPS를 비교 기준으로 제안할 수 있다. 240 FPS가 확인됐다고 표시하거나 바로 매물을 추천하지 않는다.
- 사이버펑크 2077 4K 울트라 120 FPS 안정 요청은 공식 4K 울트라 평균 60 FPS와 구분한다. 이 기준의 메모리 20GB와 사용자가 밝힌 16GB의 차이는 4GB다.
- 배틀그라운드 4K 울트라 240 FPS 안정 요청에서는 동일 설정의 1% 최고 표본 159.3 FPS와 QHD의 240 FPS 이상 표본을 구분한다. 항상 유지할 최소 FPS에 1% 값을 대신 적용하지 않는다.
- 문서 검색 후 현재 게임에서 이번에 검색된 근거만 선택할 수 있다. 근거가 없거나 외부 ID, 임의 가격, 허가되지 않은 도구가 들어오면 구매 추천을 만들지 않는다.
- 원래 예산·보유품 및 확정 게임을 유지한다. 사용자가 비교 기준을 고른 뒤 해당 목표로 재검색한다. 직접 근거가 있는 배그 FHD 울트라 120 FPS 안정 경로는 그대로 둔다.
- 기존 미지원 FPS와 절대 최저 FPS 테스트 두 건에서 도구 미호출 기대를 문서 검색만 허용하는 기대로 바꾼다. 두 경우 모두 결과는 여전히 NEEDS_INFO이며 견적과 구매 추천이 없어야 한다.
