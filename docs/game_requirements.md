# 공식 게임 시스템 요구 사양 요약 문서 (RAG 지식 베이스)

- **doc_id:** DOC_GAME_01
- **작성 기준:** Riot Games 및 Epic Games 공식 지원 페이지 사실 요약 (원문 재배포 금지 준수)
- **확인일:** 2026-12-11

## 1. Riot Games — VALORANT PC 요구 사양
- **원출처:** https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs (Minimum / Recommended / High-End Specs 표)
- **공통 필수 운영체제 및 보안 조건 (`RULE_VAL_OS`):**
  - Windows 10 (Build 19041 이상) 또는 Windows 11 64-bit 필수
  - Windows 11 환경에서는 TPM 2.0 및 UEFI Secure Boot 활성화(`tpm_enabled=yes`, `secure_boot=yes`)가 반드시 확인되어야 함. 확인 불가(`unknown`) 시 통과 처리 금지.
- **목표 수준별 요구 조건:**
  - **최소 사양 (`RULE_VAL_MIN`):** CPU `perf_tier >= 1`, GPU `perf_tier >= 1` (VRAM 1GB 이상), RAM `total_gb >= 4`, 저장공간 `capacity_gb >= 40`
  - **권장 사양 (`RULE_VAL_REC`):** CPU `perf_tier >= 2` (Intel i3-4150 / Ryzen 3 1200 이상급), GPU `perf_tier >= 2` (GTX 1050 Ti / GTX 1650 이상급, VRAM 4GB 이상), RAM `total_gb >= 8`, 저장공간 `capacity_gb >= 40`
  - **고사양 (`RULE_VAL_HIGH`):** CPU `perf_tier >= 3` (Intel i5-9400F / Ryzen 5 2600X 이상급), GPU `perf_tier >= 3` (GTX 1050 Ti 초과 상위급, RTX 3060 권장), RAM `total_gb >= 16`, 저장공간 `capacity_gb >= 40`

## 2. Epic Games — Fortnite PC 요구 사양
- **원출처:** https://www.epicgames.com/help/c-34254770/c-5719357839387/a16548002 (Fortnite PC System Requirements 본문)
- **공통 필수 조건 (`RULE_FN_API`):**
  - Windows 10/11 64-bit, DirectX 11 이상 지원 GPU(`api_support`에 DX12 포함), 저장공간 최소 70GB 이상 여유 필요(`capacity_gb >= 120` 권장).
- **목표 수준별 요구 조건:**
  - **최소 사양 (`RULE_FN_MIN`):** CPU `perf_tier >= 1` (Core i3-3225 이상급), GPU `perf_tier >= 1` (VRAM 2GB 이상), RAM `total_gb >= 8`, 저장공간 `capacity_gb >= 120`
  - **권장 사양 (`RULE_FN_REC`):** CPU `perf_tier >= 2` (Core i5-7300U / Ryzen 3 3300U 이상급), GPU `perf_tier >= 2` (GTX 960 / GTX 1660 SUPER / RX 6600 이상급, VRAM 4GB 이상), RAM `total_gb >= 16`, 저장공간 `capacity_gb >= 240`, NVMe/SATA SSD 권장
  - **고사양 / 에픽 (`RULE_FN_HIGH`):** CPU `perf_tier >= 3` (Core i7-8700 / Ryzen 7 3700X 이상급), GPU `perf_tier >= 3` (RTX 3060 / RX 6700 XT 이상급, VRAM 8GB 이상), RAM `total_gb >= 16`, 저장공간 `capacity_gb >= 250`, NVMe SSD 필수(`interface == NVMe`)
