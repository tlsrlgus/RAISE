# 하네스 UI 및 채팅 응답 보수 (2026-12-13)

- 변경: app.py, app.css, rescue_decisions.py, rescue_agent.py, rescue_activity.py, tests/test_decisions.py, tests/test_activity.py.
- 하네스는 실행 및 검증만 기록하며, 사용자 동의는 별도 상담/견적 카드에서 처리한다. 중복 실행 등 검증 보류, 도구 실패, 연결 재시도, 최종 상태를 구분한다.
- 견적 승인 토큰은 현재 패널과 구성 ID 및 비용에 결속한다. 단독 긍정 답변은 견적 저장을 실행하지 않는다. 조건 변경 제안이 여러 개이면 선택을 요청한다.
- 검증 예정: python -m unittest discover -s tests -p 'test_decisions.py' 및 python -m unittest discover -s tests -p 'test_activity.py'. 로컬 GitHub 네트워크 연결이 되지 않아 전체 저장소를 복제하거나 실제 Streamlit/Gemini 및 회귀 테스트를 실행하지 못했다. 추가한 테스트는 미실행이다.
