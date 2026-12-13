# 복수 조건 변경 승인 수정 — 2026-12-14

- 기존 조건 제안은 하나를 승인하는 즉시 재탐색하고 나머지 선택지를 폐기했다. 여러 조건을 개별 승인/유지/미결정으로 선택한 뒤 전체 확정 버튼으로 한 번만 실행하도록 수정했다. 단일 제안의 기존 승인/거절 동작은 유지한다.
- 동일한 목표 스냅샷에서 고정 부품, 구매 조건, 제조사, 장터 조건의 승인된 변경만 병합한다. 여러 제조사·장터 해제가 서로 덮어쓰지 않으며 서로 다른 비교 프로필의 동시 승인은 차단한다. 전체 거절은 재탐색하지 않는다. 목표 확정 전 오류는 결정과 제안을 복구하고, 확정 후 오류는 기존 목표 유지/재시도 경로를 이용한다.
- 하네스가 확인된 변경을 전달할 뿐 에이전트의 도구 선택, RAG, 호환성 검증 및 가격 계산은 수정하지 않았다.
- 실행: `python -X utf8 -m unittest discover -s tests -p test_recovery_batch.py` 7/7. 기존 `test_dataset.py` 11/11, `test_dialogue.py` 10/10, `test_expanded_data.py` 11/11, `test_goal_contract.py` 13/13. 합계 52/52. 수정 Python 파일 구문 검사와 `git diff --check` 통과.
- Streamlit 및 Google GenAI SDK가 실행 환경에 없어 AppTest, Playwright, 실제 Gemini 및 전체 회귀 테스트는 미실행이다. `test_agent.py`, `test_game_profiles.py` 실행 시 의존성 import 단계에서 차단됐다. 기존 화면 회귀 테스트와 브라우저 검증기의 조건 승인 단계는 새 동작에 맞춰 수정했다. 팀원의 독립 확인은 필요하다.
