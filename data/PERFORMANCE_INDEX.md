# PC RESCUE 성능 지표

본 표의 CPU/GPU 점수는 **가상 상대 성능 지표**이며 실제 PassMark, 3DMark, 게임 FPS 측정값이 아니다. 발표 및 보고서에 반드시 명시한다. 실제 부품명과 공개 사양을 이용해 아키텍처, 코어, 클럭, 메모리 대역폭 등의 자체 비교 공식을 적용한다. 사양이 없는 제품은 제품군·연도 기반 근사값이다. 일반적인 우열 비교를 위한 수업 시뮬레이션이며 근접 모델의 실제 순위는 달라질 수 있다. RAM, SSD, 메인보드, 파워, 케이스는 기존 사양 및 호환성 데이터만 사용한다.

Data from [TechAPI](https://github.com/GetTechAPI/TechAPI/tree/c731536329f65a802d88aec8ed17219684484f97/data), [data license](https://github.com/GetTechAPI/TechAPI/blob/c731536329f65a802d88aec8ed17219684484f97/data/LICENSE.md), CC BY-SA 4.0. 파생 표 `performance_index.csv`는 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)으로 배포한다. 변경 사항: 모델명 정규화, 중복 제거, 사양 필드 선택, 자체 점수 산출 및 모델별 대표값 추가. 외부 벤치마크 점수 필드는 가져오지 않는다. 원본 카탈로그의 모든 사양 정확성을 독립 검증한 것은 아니다.

재현: `python -m scripts.build_performance_index` (고정된 공개 카탈로그 커밋에서 재생성). `method`는 산출 근거 유형을 구분한다. `calibration`은 직접 정한 대표값, `spec-estimate`는 사양 기반, `family-estimate`는 모델군 기반 근사값이다. CPU와 GPU의 점수 단위는 별개다.

최종 보정: 최신 Core Ultra 및 Ryzen 일부 CPU의 기본 클럭·코어 누락으로 발생한 역전과 일부 GPU 제품군의 비정상 순위를 자체 보정했다. 제품명 목록에는 카탈로그의 미출시/추정 모델이 있을 수 있으며, 등록 자체가 실제 출시나 매물 존재를 뜻하지 않는다. 전체 제품의 실제 성능 순위는 검증하지 않았다.
