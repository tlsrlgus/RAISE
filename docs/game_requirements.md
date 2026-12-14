# 게임 요구 사양 — 독립 작성 사실 요약

- doc_id: DOC_GAME_01
- 데이터 버전: 2.0.0 / 확인일: 2026-12-11 / 확인자: Codex
- 원문 PDF·표·이미지는 포함하지 않는다. 아래 내용은 공식 자료를 대조한 요약이다.
- 수치·규칙 원본: `knowledge/rules.json`. CPU/GPU 적용 판정: `data/game_hardware_support.csv`.
- `high`는 VALORANT의 High-end, Fortnite의 Epic Quality Presets에 대응한다.

## VALORANT

출처: SRC_VAL, [Riot 공식 PC 사양](https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs), Specs 표 및 Windows Requirements.

| 수준 | CPU 공식 예시 | GPU 공식 예시 |
|---|---|---|
| minimum | Intel i3-540 / AMD Athlon 200GE | Intel HD 4000 / Radeon R5 220 |
| recommended | Intel i3-4150 / Ryzen 3 1200 | GeForce GT 730 / Radeon R7 240 |
| high | Intel i5-9400F / Ryzen 5 2600X | GTX 1050 Ti / Radeon R7 370 / Intel Arc A310 |

RAM은 공통 4GB, 외장 GPU 사용 시 VRAM은 최소 1GB이다. SSE4.2 또는 AVX와 DirectX 11 지원을 확인한다. Windows 10은 64비트 Build 19041 이상, Windows 11은 64비트가 요구된다. Windows 11에서는 TPM 2.0과 UEFI Secure Boot 활성화가 필요하다. OS·버전·보안 정보가 없으면 UNKNOWN이다.

관련 규칙: `RULE_VALORANT_{MINIMUM,RECOMMENDED,HIGH}_{CPU,GPU,RAM,VRAM}`, `RULE_VAL_OS`, `RULE_VAL_ISA`, `RULE_VAL_DX`.

## Fortnite

출처: SRC_FN, [Epic 공식 PC 요구 사양](https://www.epicgames.com/help/c-34254770/c-5719357839387/a16548002), Minimum / Recommended / Epic Quality Presets 절.

| 수준 | CPU 공식 예시 | GPU 공식 예시 | RAM | VRAM | 저장장치 |
|---|---|---|---:|---|---|
| minimum | Core i3-3225 | Intel HD 4000 / Radeon Vega 8 | 8GB | 별도 수치 미기재 | 별도 유형 미기재 |
| recommended | Core i5-7300U / Ryzen 3 3300U | GTX 960 / Radeon R9 280 / 동등 DX11 GPU | 16GB 이상 | 2GB | NVMe SSD |
| high | Core i7-8700 / Ryzen 7 3700X | RTX 3070 / RX 6700 XT / 동등 GPU | 16GB 이상 | 8GB 이상 | NVMe SSD |

minimum 절은 Windows 10 22H2 64비트 또는 Windows 10 Enterprise 21H2 64비트를 명시한다. recommended/high 절은 Windows 10/11 64비트를 명시한다. 프로젝트는 일반 Windows 10에서 22H2(Build 19045) 이상으로 통일하고 Windows 11을 지원 범위에 포함한다. 이 OS 합성 정책은 공식 표의 각 절과 구분한다. Windows 10 Enterprise는 21H2(Build 19044) 이상을 허용한다.

관련 규칙: `RULE_FORTNITE_{MINIMUM,RECOMMENDED,HIGH}_{CPU,GPU,RAM}`, recommended/high의 `_VRAM`, `_SSD`, `RULE_FN_OS`, recommended의 `RULE_FN_DX`.

## 적용과 한계

CPU/GPU 모델이 같거나 같은 게임의 더 높은 공식 프로필에 직접 명시된 경우 직접 일치로 판정한다. 일반 최소·권장 프로필에 한해 `data/performance_index.csv`의 자체 상대 성능 지표로 공식 대안과 비교할 수 있다. GPU는 지수 및 VRAM 조건, CPU는 동일 공식 대안의 싱글·멀티코어 지수가 각각 10% 이상 높아야 한다. 높은 프로필의 부품을 낮은 프로필에 사용하는 것은 프로젝트의 명시적 해석 정책(SRC_POLICY)이다. 서로 다른 게임으로 전이하지 않는다. 다른 모델은 빠를 것 같더라도 비교 근거가 없으면 UNKNOWN이며, 하위 사양이라는 뜻이 아니다. 제품명 숫자·세대를 직접 순위로 사용하지 않는다. 지표는 실측 FPS 프로필이나 물리 호환성 검사를 대체하지 않는다. 제조사별 GPU SKU는 실제 칩·VRAM 및 별도의 물리·전원 조건을 함께 확인한다.

최초 데이터의 RAM 8/16GB(VALORANT), SATA 허용(Fortnite 권장), RTX 3060(Fortnite 에픽), 설치 용량 40/70/120/240/250GB 규칙은 제거했다. 이 출처들에 없는 저장 용량 기준을 공식 요구 조건으로 생성하지 않는다. 드라이브 정격 용량은 설치 여유 공간과 다르며 `free_storage_gb=unknown`을 정격 용량으로 치환하지 않는다. 설치 공간 문의에는 별도 최신 근거와 매물 여유 공간이 필요하다. FPS·설정별 성능 보증은 지원하지 않는다.

앱은 게임·사양 수준별 청크를 색인하며, 현재 실행에서 검색한 규칙을 게임 사양 검사에 사용한다.
