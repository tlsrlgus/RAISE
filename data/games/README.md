# 게임 사양 데이터

- publishers.json에는 직접 대조한 고객지원 및 개발사 문서의 PC 사양과 버전, 플랫폼, 확인일을 둔다.
- steam.json에는 Steam 판매 페이지 Windows 사양에서 추출한 최소·권장 항목을 둔다. 출처는 각 판매 페이지의 System Requirements 절이다. 파싱하지 못한 조건은 미확인으로 남긴다.
- data/hardware_comparisons.json에는 독립 측정 결과와 적용 범위를 둔다.
- 재게시용 자료에는 모델명, 수치, 조건 등 사실 정보를 요약했다.

게임을 등록할 때 고유 게임 및 프로필 ID, 공식 URL, 출처 위치와 확인일을 기록한다. 게임 JSON을 고치면 실행 시 별칭·프로필 인덱스를 다시 만든다. 관리자가 확인한 Steam 상점 응답 JSON으로 갱신할 때는 python -m scripts.import_steam_requirements <응답 디렉터리>를 실행한다.

python -X utf8 build_dataset.py --output <별도 디렉터리>는 현재 하드웨어·매물·게임 스냅샷을 복제한다. --baseline으로 이전 소형 하드웨어 기준선을 별도 디렉터리에 생성할 수 있다. python -X utf8 -m scripts.validate_dataset에서 데이터 참조와 프로필 무결성을 검사한다.

data/game_benchmarks.json은 외부 실측을 공식 요구 사양과 별도로 관리한다. 게임 ID를 기존 게임에 연결하며, 평균·1% 백분위와 해상도·설정·테스트 장비를 명시한다. 테스트 환경과 달라질 수 있는 요소는 화면에 표시한다.
