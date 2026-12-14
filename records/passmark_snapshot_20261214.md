# PassMark 보관 데이터 확장 — 2026-12-14

사용자가 PassMark의 프로젝트 RAG 이용 및 GitHub 등록 허락을 받았다고 전달했다. 허락 원문은 이 작업에서 독립적으로 열람하지 못했다. 원본 웹사이트 직접 다운로드는 네트워크 DNS 오류로 실패하여 공개 보관 자료의 사실 데이터(모델, 점수, 출처)만 변환했다. 원본 프로그램 코드는 가져오지 않았다.

- CPU: https://github.com/felixsteinke/cpu-spec-dataset/blob/1615b15115a9c6f1af779451b355d7d40e0c3/dataset/benchmark-cpus.csv — 2026-11-25 보관 원본 6,821행. 공식 CPU Mega List 추출 자료. 원본 저장소 AGPL-3.0 라이선스 사본은 licenses/에 보존.
- GPU: https://github.com/ehan03/passmark/blob/a3202ba86751cb1dfeb21bfb7a70e90a37f58a27/data/raw/gpu/gpus.csv — 2025-06-13 보관 원본 2,702행. Eugene Han의 MIT 라이선스 사본은 licenses/에 보존.
- data/passmark_cpu_snapshot.csv 및 data/passmark_gpu_snapshot.csv에는 원본 모델·점수·출처와 스냅샷 날짜를 유지했다. 결측 CPU와 다중 소켓 결과도 사실 자료로 보관하지만 견적 판정에는 포함하지 않는다.
- CPU 활성 데이터 5,671개 레코드(기존 35개 포함), GPU 활성 구간 2,640개(기존 142개 보존, 보관 자료 2,498개 추가). 충돌 키는 임의의 점수 선택 없이 제외한다. AMD 일부 구형 모델의 고유 별칭은 런타임에서만 보충한다.
- CPU 카탈로그 167종 중 정규화 직접 일치 156종. 나머지 중 일부는 고유 별칭으로 매칭 가능하나 실제 Python 통합 실행으로 확인하지 못했다. 결측 점수는 생성하지 않았다.
- GPU의 2025년 자료는 현재 점수와 같다고 주장하지 않는다. 기존 2026년 검토 구간은 덮어쓰지 않았다. 최신 공식 전체 표와의 완전성 대조는 미실행.
- 장착·전력·호환성 정보 및 실제 판매 가능 여부는 기존 제품·매물 DB에서 별도 검증한다. 이 자료만으로 장착 가능 또는 실측 FPS를 보장하지 않는다.
- 원문: https://www.cpubenchmark.net/CPU_mega_page.html , https://www.videocardbenchmark.net/gpu_list.php , https://www.passmark.com/services/market-analysis.php .
- 양수 점수, 모델 중복, CPU 단일 소켓, 원문 URL, 행 수 및 기존 카탈로그 직접 매칭을 데이터 변환 코드에서 검사했다. 실제 Python 전체 테스트, Gemini, Streamlit 검증은 미실행. 스냅샷 날짜는 원본 저장소의 커밋 날짜이며 각 사용자 테스트의 측정일은 아니다.
