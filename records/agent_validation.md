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
