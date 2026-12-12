# 상담 UI의 모델 제안 및 하네스 검증 (2026-12-13)

- 기존 30/50만원, 발로란트/포트나이트, 고정 부품 가격/호환성 예시 등의 상담 UI 분기를 제거했다.
- Gemini가 기존 goal/dialogue/선택적 clarify 응답에 UI 제안을 포함할 수 있다. 없거나 검증 실패 시 일반 채팅으로 계속한다. UI 생성 전용 API 호출은 추가하지 않았다.
- Python은 표시 스키마, 현재 확인 조건, 입력 범위, 최신 대화와 목표 일치 여부를 검사한다. 일반 선택은 화면에 보인 문구를 자연어 입력으로 보내며 숨은 목표 변경을 허용하지 않는다. 예산 입력은 명시적 선택일 때 예산 필드만 변경한다. 무제한 예산 선택지도 모델이 제안한 경우에만 표시한다. 견적 저장, 보유품 확정 및 검증된 조건 변경 등은 기존 서버 검증 UI를 유지한다.
- 수정 파일: app.py, rescue_agent.py, rescue_gemini.py, rescue_dialogue.py, tests/test_dialogue.py, tests/test_adaptive_ui.py.
- 검증 예정: python -m unittest discover -s tests -p 'test_adaptive_ui.py'; python -m unittest discover -s tests -p 'test_dialogue.py'; 전체 회귀 및 실제 Gemini/Streamlit 시연. 로컬 환경의 github.com DNS 해석 실패로 저장소 복제와 전체 테스트 실행은 미실행이다.
