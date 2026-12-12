# PC RESCUE 증강 가상 시장 (3.2)

이 증강 데이터는 기말 프로젝트 시연용 **가상 데이터**다. 실제 제품 이름은 검색 및 학습 시나리오를 위한 식별자로만 사용한다. `SRC_EXP_SIM`, `SRC_EXP_GAME`, `ASM_EXP_SIM`이 붙은 행의 구체적인 치수, 가격, 커넥터 구성, 메인보드 사양, BIOS, 냉각 및 게임 성능 분류는 시뮬레이션 가정이다. 실제 제조사 사양 또는 실제 게임 FPS/벤치마크라고 주장하지 않는다. 기존 제조사 출처와 기존 공식 게임 근거 행은 유지한다. 기존 게임 요구조건 자체도 변경하지 않는다. 증강 행의 PASS/FAIL은 가상 성능 분류 기준의 판정이며 실제 게임 실행 보장이 아니다.

- 모델명 범위: Core 2 Duo/Quad, Athlon/Phenom/FX, Intel Core 1~14세대, Core Ultra 200S, AMD Ryzen AM4/AM5, GeForce GT/GTX/RTX 20~50, Radeon HD/R7/R9/RX 400~9000, Intel Arc A/B 등. 모든 출시 모델을 망라한 것은 아니다.
- 새 가상 메인보드/케이스/램/파워/저장장치 프로필은 실물 상품으로 간주하지 않는다. 구형 CPU 세대별 보드 묶음은 동일 소켓이어도 세대가 다른 보드와 교차 장착하지 않도록 묶음 안에서 선언했다. 실제 장치 BIOS는 제조사 확인 필요.
- 16핀은 시뮬레이션 커넥터 개수만 검사한다. 12VHPWR/12V-2x6 실제 케이블 정격, 어댑터, PSU 케이블 결선, 물리적 여유, ReBAR, CPU별 소비전력 및 실시간 시세는 검증하지 않는다. 노트북/내장 GPU/서버 특수 사양은 별도 범위다.
- 실제 사용 중인 일반 GPU 모델명을 가상 제품 ID의 물리적 치수로 자동 승격하지 않는다. 일반 모델명은 성능 상담에 활용하고 정확한 장착에는 추가 자료가 필요하다.
- 조립 최적화는 실제 허용된 모든 후보를 대상으로 한다. 검증된 상위 35개 및 최소 비용과 경쟁할 수 있는 미확인 후보를 찾을 때, 확정된 제약 실패 및 비용 하한으로 분기를 제거한다. `evaluated+pruned=count`로 조합 수를 확인한다. 실패 사유별 건수는 가지치기 단계의 사유를 포함하므로 이전 방식의 전수 사유별 집계와 같지 않다.
- 기존 35개 PC와 21개 조립 매물의 ID와 행은 보존한다. 16핀 필드만 기존 GPU/PSU 행에 0으로 확장한다. 기존 가격 기준 회귀 테스트는 시장 범위 확대 때문에 결과가 달라질 수 있다. `build_dataset.py`는 증강 전 스냅샷 재생성 도구이므로 적용 후 그대로 실행하면 안 된다. 동일 증강 CSV를 다시 적용하면 ID 중복 없이 병합된다. 이전 스냅샷 재현성 검증은 별도 원본 백업에서 수행한다.
- 최초 API에 전체 대형 카탈로그를 전달하지 않는다. 모델/ID 관련 후보만 제공하며 실제 탐색은 서버 전체 데이터에서 수행한다.

실제 제품군 명칭 확인용 공식 페이지(개별 가상 사양을 검증하는 출처가 아님):
- NVIDIA GeForce 50: https://www.nvidia.com/ko-kr/geforce/graphics-cards/50-series/
- NVIDIA 제품군 비교: https://www.nvidia.com/ko-kr/geforce/graphics-cards/compare/
- AMD GPU 제품군: https://www.amd.com/ko/products/specifications/graphics.html
- Intel Core Ultra Series 2 / Plus 모델명: https://www.intel.com/content/www/us/en/support/articles/000099656/processors.html
- AMD Ryzen 최신 모델명: https://www.amd.com/ko/products/processors/desktops/ryzen.html
