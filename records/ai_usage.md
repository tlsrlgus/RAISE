# AI 활용 기록

2026-12-11 / 도구: Codex / 단계: 데이터 검토 및 최종본 개선.

아래는 이 세션에서 사용자가 실제 입력한 프롬프트다. 팀원이 직접 작성한 보고서나 검토·승인 기록을 대신하지 않는다.

| 실제 프롬프트 | 수행 결과 |
|---|---|
| 현 데이터셋 상태 좀 평가해봐 | CSV 전수 무결성 및 초기 구성 확인, 공식 요구 사양 원문 대조, 데이터 범위·오류 평가 |
| 지금 종합기획서 읽고 데이터셋 저렇게 해도 되는게 맞는지 판단해 | 종합기획서 전부 읽고 가상 매물·가격·장착 조건 허용과 실제 기술 근거 의무를 구분. 앞선 평가의 과도한 부분 정정 |
| 그럼 데이터 최종본으로 개선해서 올려 | 데이터 버전 2.0.0, 생성기·문서·규칙·출처·검증 사례 및 테스트 구축. GitHub 업로드 요청 |
| 알아서 가장 적절한 것으로 | 미확인 비교를 임의 성능 등급으로 대체하지 않고 공식 참조 모델 및 게임별 매핑 사용 |

케이스 식별자에 관한 사용자의 추가 지적을 반영해 내부 키·화면 이름·실제 제품명·가상 조건을 구분했다. 새 매물마다 새 케이스를 생성하지 않고 프로필을 재사용하며 정확한 케이스 정보가 없는 PC035는 unknown으로 남겼다.

AI 오류 수정 사례: 테스트 코드가 생성된 규칙 ID의 VALORANT 접두사를 VAL로 잘못 참조해 최초 실행에서 KeyError가 발생했다. 실패한 테스트와 RAM 4GB 기대값을 유지한 채 조회 키를 수정했다. 최종 11개 데이터 테스트와 12개 하위 사례가 통과했다. 별도로 이전 데이터의 GTX 1650 무보조전원 가정과 RTX 3060 Ti 8핀 1개 가정을 개별 MSI 제품 사양으로 바로잡았다.

독립 검증: 고정 구성의 원화 기대값을 먼저 합산해 JSON에 기록하고 Pandas/NumPy 기반 데이터 QA 결과와 비교했다. 생성기와 별도로 작성한 QA에서 초기 조합을 검사했고, 별도 디렉터리 재생성 결과를 바이트 및 SHA-256으로 비교했다. 사실 대조와 실제 명령·결과는 dataset_validation.md에 기록했다.

팀의 역할 분담·검토·보고서 본문·설계 승인·실제 RAG 또는 앱 실행 결과는 생성하지 않았다. 이 파일은 수행한 AI 작업의 사실 기록이다.

## 2026-12-11 채팅 프론트엔드 데모

- 사용자의 요청은 “이제 DESIGN.MD를 참고하여 프론트엔드만을 만들어. 데모용.”이었다. 초기 화면을 게임·예산 선택 폼으로 설계한 뒤 사용자가 “채팅을 하면서 인터렉티브UI를 띄워주면 몰라도”라고 지적했다.
- Codex가 `demo/index.html`, `style.css`, `app.js`를 대화 중심으로 수정했다. 입력 조건이 부족하면 필요한 정보를 묻고 후속 발화에서 예산과 교체 제한을 이어받는다. 비용 비교, 현재·교체 부품, 근거, GPU 장착 검사 카드는 대화 안에 표시한다.
- `scripts/build_demo.py`는 데이터셋 검사 함수로 게임별 고정 예시와 판매 가능 가상 매물의 GPU 단독 교체 결과를 생성한다. 브라우저는 `demo/snapshot.js`에서 이를 조회한다. 라이브 AI, RAG, 전역 최적화와 공개 배포는 이번 시연 범위 밖이다.
- 브라우저 검사의 첫 실행은 설치된 Playwright와 브라우저 바이너리 버전 불일치로 중단됐다. 설치된 Chrome을 지정해 `tests/frontend_demo_smoke.py`를 실행한 결과 1440px와 390px에서 예시 질문, 후속 예산·교체 조건, 후보 전환, 검사 근거, 호환성, 새 대화가 통과했다. `python -m unittest discover -s tests -v`의 데이터 테스트 11개도 통과했다. 로컬 Streamlit 화면에서 첫 질문에 PC002와 285,000원이 표시되는 것을 확인했다.
- 헤더의 `demo/gpu-hero.webp`는 내장 ImageGen으로 생성한 장식 이미지다. 특정 매물의 실제 제품 사진으로 사용하지 않는다.

이미지 생성 프롬프트

> Wide cinematic monochrome studio photograph of a single unbranded black dual-fan desktop graphics card floating above matte black, viewed from slightly above in three-quarter perspective, long axis running diagonally from lower left to upper right. Large sculptural machined cooling fins, silver beveled metal housing and black fan blades with subtle cool lavender edge lighting, extremely crisp technical product photography. GPU occupies central 70% with generous pure near-black negative space all around, seamless near-black background #08090a. No type, text, logos, people or other objects. Landscape 3:2.

## 2026-12-11 Gemini 연동

- 사용자의 요청은 “이제 API만 넣으면 될 수 있도록 완성해봐”였다. Codex가 SPEC.md의 중고 본체·업그레이드 범위에서 도구 루프, 문서 검색, 후보 계산, 검증, Streamlit 채팅 및 Gemini SDK 연결을 구현했다.
- 팀의 범위 변경이나 실제 계정 권한은 확인되지 않았다. Google 문서의 무료 표준 텍스트 모델인 `gemini-3.5-flash-lite`를 기본값으로 택하고 키 없이도 실행할 수 있도록 SDK와 모델을 모의해 테스트했다.
- 구성 단위 금액을 CSV 원본에서 독립적으로 합산했고, 모의 모델이 제공한 임의 가격 문장은 결과에 사용하지 않았다. 세부 기대값, 원문 확인, 22개 자동 테스트 결과와 미실행 항목은 `agent_validation.md`에 기록했다.

## 2026-12-12 조립 최적화 전환

| 실제 요청 | 적용 |
|---|---|
| “지금 네 입장을 정리해봐. 최종검토자에게 보내게” | 완본체 업그레이드와 부품 조립의 문제 차이를 검토 의견으로 정리했다. |
| “이 방향을 기준으로 기존 코드의 재사용 가능성을 검토하고 SPEC.md 및 AGENTS.md의 수정안을 작성하라.” | 에이전트의 최초 추천, 검증된 묶음, 보유품 비용 0원, 변경 후 재최적화를 승인된 방향으로 문서화했다. |
| “일단 그럼 수정해서 완성해봐.” | 기존 검색·검사·에이전트·채팅을 활용해 조립 데이터와 후보 생성, 고정 후 재탐색을 연결했다. |

실제 Gemini가 예시의 게임 ID를 `Fortnite`로 반환해 소문자만 받던 검증에 걸렸다. 모델 스키마에 표준 ID를 명시하고 입력 대소문자와 지원 한국어 명칭을 정규화했다. Streamlit 위젯 테스트에서는 선택 변경을 먼저 반영하도록 테스트 상호작용 순서를 수정했다. 독립 계산과 실제 검증 범위는 [에이전트 검증 기록](agent_validation.md)에 남긴다.
