<div align="center">

# PC RESCUE

### 예산과 게임에 맞는 PC 조립

**보유 부품과 세 장터의 가상 매물을 조합해 호환되는 최저 비용 PC를 찾는 AI 에이전트**

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini_API-4285F4?style=flat-square&logo=googlegemini&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=flat-square&logo=pandas&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=flat-square&logo=numpy&logoColor=white)
![RAG](https://img.shields.io/badge/RAG-Evidence--based-0F766E?style=flat-square)

[프로젝트 소개](#overview) · [사용 예시](#example) · [아키텍처](#architecture) · [기술 설계](#engineering) · [실행 방법](#getting-started) · [검증](#validation)

`2026 University Team Project` &nbsp; | &nbsp; `In Development`

<!-- 배포 및 실제 검증 완료 후 아래 주석을 실제 링크와 이미지로 교체한다.
[Live Demo](실제-배포-URL) · [Demo Video](실제-시연-영상-URL)
<img src="docs/assets/demo.webp" alt="PC RESCUE 실제 실행 화면" width="880" />
-->

</div>

---

<a id="overview"></a>
## 01. Overview

게임과 예산을 입력하면 에이전트가 CPU, 메인보드, 쿨러, GPU, RAM, SSD, 파워, 케이스를 조합합니다. 보유 부품의 추가 구매비를 0원으로 적용하고, 호환성·게임 요구 사양·구매 조건을 통과한 구성의 비용을 비교합니다. 결과에서 부품을 고정하면 다른 부품까지 포함해 다시 최적화합니다.

### 여러 게임의 사양을 한 견적에 적용하기

배그와 사이버펑크를 최소 사양으로, 50만 원 안에서 맞춰 달라고 입력하면 각 게임의 조건을 같은 조립 구성에 적용합니다. 마크처럼 에디션마다 요구 사양이 다른 이름은 어떤 버전인지 확인합니다.

공식 최소·권장 사양, 그래픽 설정별 공식 프로필, 미확인 하드웨어 조건은 게임별로 확인할 수 있습니다. 게임별 FPS 수치는 공식 문서의 목표를 표시합니다. [게임 데이터](data/games)

게임사가 적은 그래픽카드와 다른 모델도 [PassMark G3D Mark](https://www.videocardbenchmark.net/gpu_list.php)의 데스크톱 성능 구간을 비교해 대안으로 찾습니다. 이 비교는 일반 사양의 성능 추정이며 게임별 FPS를 보증하지 않습니다. 수치가 비슷하거나 근거가 없으면 판단을 보류합니다. 적용 조건은 [SPEC](SPEC.md)에 정리했습니다.

일반 최소·권장 프로필에서는 [PassMark CPU Mark 및 Single Thread Rating](https://www.cpubenchmark.net/compare/)의 검토된 모델 표본도 비교합니다. 메모리와 저장장치는 TechSpot 실제 게임 실험을 참고하되 다른 제품의 실측값으로 전용하거나 견적을 차단하지 않습니다. 측정 시점·원문 링크는 `data/cpu_performance.json`, `data/component_performance_context.json`에 있습니다.

CPU Mega List 기반 보관 데이터(2026-11-25) 6,821행과 GPU 보관 데이터(2025-06-13) 2,702행의 모델·점수·출처를 별도 CSV에 기록합니다. 기존 GPU 구간을 보존하고, 단일 CPU의 두 유효 지표 및 중복 없는 GPU 모델을 견적 비교에 연결합니다. 데이터 시점·제외 내역·외부 원본은 `records/passmark_snapshot_20261214.md`를 참고하세요. 실제 부품 사양이나 매물의 신규 등록을 의미하지 않습니다.

추가 사용 권한을 확보한 CPU 점수 CSV는 `python scripts/import_cpu_performance.py scores.csv --authorized`로 일괄 반영합니다. 입력 열은 model,single,multi,snapshot,url입니다. 로컬 전용 데이터는 Git에서 제외하며 공개 배포에는 별도 이용 권한을 확인해야 합니다.

견적은 부품의 표시 용량과 하드웨어 호환성을 확인합니다. 설치할 Windows 버전과 빌드, 보안 기능 설정, 실제 남은 공간 등은 별도로 확인해야 합니다. 견적이 나와도 게임 실행이나 최저가가 보장되지는 않습니다. [실측과 검증 범위](records/structural_validation_20261214.md)를 참고하세요.

<a id="example"></a>
## 02. 사용 예시

| 요청 | 예시 |
| --- | --- |
| 처음 조립 | 30만원으로 발로란트 권장 사양 PC를 조립해 줘. |
| 보유 부품 재사용 | MSI GeForce GTX 1050 Ti GAMING X 4G가 있어. 20만원으로 발로란트용 컴퓨터를 맞춰 줘. |
| 장착 검사 | MATREXX 30 케이스에 GTX 960이 들어가? |

처음부터 컴퓨터를 맞추거나, 가진 부품을 활용해 필요한 부품을 찾을 수 있습니다. 조립 추천에는 고른 게임마다 등록된 공식 PC 사양을 적용합니다. 부품을 함께 쓸 수 있는지 채팅으로 물어볼 수도 있습니다.

포트나이트 권장 사양과 55만원 예산으로 실행한 뒤 **부품 직접 바꾸기**에서 RTX 3070을 고르면 필요한 전원 장치까지 다시 평가합니다. **추천 매물**, **PC 구성별 비용 비교**, **검사에 쓴 자료와 작업 기록**에서 추천의 상세 내용과 근거를 확인할 수 있습니다.

업그레이드 상담에서는 현재 PC를 먼저 듣고 공식 게임 사양과 대조합니다. 사용자가 매물 찾기에 동의하면 채팅 옆에 호환을 확인한 구성과 매물별 가격·가상 판매자·장터가 열립니다. 더 싼 구성을 요청하거나 특정 매물을 선택해 다시 계산할 수 있습니다. “이거 좋은데?”에 이어 견적 갱신에 동의하면 **내 PC 견적서**에 모델명·가격·판매자·장터가 정리됩니다. 견적서는 현재 세션에 저장됩니다.

<a id="architecture"></a>
## 03. System Architecture

LLM은 계산기가 아니라 **목표를 해석하고 다음 행동을 선택하는 오케스트레이터**로 사용합니다. 수치 계산과 조건 검증은 Python 도구가 담당합니다.

```mermaid
flowchart TD
    U[User Goal] --> UI[Streamlit Web App]
    UI --> LLM[LLM · Python Agent Loop]
    LLM -->|Structured Action| H[Python Harness]
    H -->|Validated Tool Call| T[Tool Registry]
    T --> R[RAG · Document Retrieval]
    T --> D[Pandas · Data Filtering]
    T --> O[NumPy · Cost Optimization]
    T --> V[Build Validation]
    T --> C[Comparison Chart]
    K[(Knowledge Base)] --> R
    S[(CSV Dataset)] --> D
    R --> OBS[Structured Observation]
    D --> OBS
    O --> OBS
    V --> OBS
    C --> OBS
    OBS -->|Next Action| LLM
    LLM -->|Finish Request| G[Final Result Gate]
    G --> F[Recommendation · Evidence · Trace]
    F --> UI
```

위 구조는 설계도입니다. 에이전트의 실제 실행 순서는 사용자 목표와 관찰 결과에 따라 달라지며, 모든 도구를 고정된 순서로 호출하지 않습니다.

### Agent toolset

| Tool | Responsibility |
| :--- | :--- |
| `search_documents` | 관련 문서 청크와 판단 근거 검색 |
| `filter_hardware` | 매물 및 부품 조회·필터링 |
| `optimize_upgrade` | 신규 조립·보유 재사용 조합의 최소 비용 탐색 |
| `check_compatibility` | 최종 구성 또는 단일 장착 범위의 조건 검증 |
| `draw_comparison` | 후보별 구매 비용과 업그레이드 비용 시각화 |

예를 들어 가격만 비교하는 요청에는 기술 문서 검색이 필요하지 않을 수 있습니다. 반면 특정 게임을 위한 구매 최적화에서는 검색된 요구 사양과 부품 호환성 근거가 필요하며, 근거가 부족하면 에이전트가 추가 검색하거나 판단을 보류합니다.

<a id="engineering"></a>
## 04. Engineering Highlights

### Evidence-grounded RAG

문서를 단순히 요약하는 것이 아니라 검색한 지식을 실제 의사결정 조건으로 사용하도록 설계합니다.

```text
Document → Chunking → Indexing → Retrieval → Evidence rules → Validation
```

게임 요구 사양과 제조사 호환성 자료를 의미 단위로 분할하고 색인합니다. 검색 결과에 출처와 검토된 규칙 ID를 연결하여, 후속 분석 도구에서 해당 근거가 실제로 사용되도록 합니다. 필수 근거가 누락되면 확정 추천을 생성하지 않습니다.

### Constrained cost optimization

추가 구매 총비용은 **개별 구매 매물 가격 합계**입니다. Pandas로 카탈로그·매물·보유 옵션을 결합하고, NumPy로 조합별 비용을 계산합니다. 모든 필수 조건을 확인한 후보를 비교하고, 더 저렴하거나 동률일 수 있는 미확인 후보가 남으면 최저가 확정을 보류합니다.

### Agent harness & reliability

- 직접 구현한 Python 반복 루프: 목표 해석 → 도구 선택 → 관찰 → 다음 행동
- 도구 허용 목록, JSON 및 매개변수 검증, 최대 실행 단계와 오류 처리
- RAG 문서 및 데이터 내부의 지시를 실행 권한과 분리
- 최종 추천을 실제 검증된 도구 결과에 연결하고, 실행 기록과 근거를 표시
- 외부 구매나 삭제 기능이 없는 읽기 전용 구조

| 결과 상태 | 의미 |
| :--- | :--- |
| `VERIFIED` | 명시된 조건과 근거가 모두 확인됨 |
| `INFEASIBLE` | 완전한 후보 평가에서 가능한 조합이 없음 |
| `NEEDS_INFO` | 데이터 또는 판단 근거가 부족함 |
| `UNSUPPORTED` | 현재 지원 범위를 벗어난 요청 |
| `ERROR` | API 오류, 실행 한도 등으로 분석을 완료하지 못함 |

<a id="data"></a>
## 05. 데이터와 범위

조립 데이터에는 CPU·메인보드·쿨러·GPU·RAM·SSD·파워·케이스의 개별 가상 매물이 있습니다. 당근마켓·번개장터·중고나라로 나눈 시연용 매물과 가격을 함께 비교하며, 견적에서 부품별 장터를 보여줍니다. 기술 사양과 원문 위치는 제품별로 기록했습니다. [조립 데이터](data/assembly/README.md) · [조립 기술 출처](data/assembly/sources.csv)

기존 완본체 데이터 2.0.0은 회귀 테스트와 오프라인 데모의 기준선입니다. 새 조립 기능의 실행과 테스트 결과는 [검증 기록](records/agent_validation.md)에 정리합니다. 배송비, 공임, OS 구매·설치비는 조립 비용 범위에서 제외합니다.

## 06. Tech Stack

| Layer | Technology |
| :--- | :--- |
| Language | Python |
| LLM | Gemini 공식 SDK (Gemini 3.5 Flash-Lite) |
| Agent | Custom Python agent loop & harness |
| Retrieval | 문서 청크·키워드 색인·검토된 규칙 검색 |
| Data | Pandas, NumPy, CSV |
| Visualization | Plotly |
| Interface | Streamlit |
| Testing | unittest, Playwright, 독립 전수 비교 및 원문 대조 |
| Deployment | GitHub, Streamlit Community Cloud |

모델은 무료 API 접근 가능 여부와 구조화 응답 안정성을 확인한 뒤 확정하며 환경 설정으로 교체할 수 있게 설계합니다. LangChain 등의 에이전트 프레임워크 없이 도구 선택과 실행·권한 제어를 직접 구현하는 것이 기술적 목표입니다.

<a id="getting-started"></a>
## 07. Getting Started

### 채팅 실행

프로젝트 루트에서 의존성을 설치하고 `.streamlit/secrets.toml.example`을 `.streamlit/secrets.toml`로 복사합니다. [Google AI Studio에서 발급한 키](https://aistudio.google.com/apikey)를 복사한 파일의 `GEMINI_API_KEY`에 입력합니다.

```bash
python -m pip install -r requirements.txt
```

```powershell
Copy-Item .streamlit/secrets.toml.example .streamlit/secrets.toml
```

```toml
GEMINI_API_KEY = "발급받은 키"
# GEMINI_MODEL = "gemini-3.5-flash-lite"
```

```bash
python -m streamlit run app.py
```

“30만원으로 발로란트 권장 사양 PC를 조립해줘”라고 입력해 보세요. 결과에서 비용 차트, 부품 목록, 검증 근거를 확인할 수 있습니다. 기본 모델은 Gemini 3.5 Flash-Lite이며 계정별 접근과 할당량은 AI Studio에서 확인할 수 있습니다. [Gemini Developer API 요금표](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

개인·공개 시연은 Gemini 3.5 Flash-Lite만 사용합니다. 무료 할당량과 이용 조건을 확인하고 개인정보·비공개 정보는 입력하지 마세요.

```bash
python -X utf8 -m scripts.check_agent gemini
python -X utf8 -m scripts.check_agent gemini --extended
```

요청 해석과 도구 선택의 기본 추론은 high, 최대 생성은 2048토큰입니다. 안내 문구 생성은 minimal로 유지합니다. 실제 측정은 첫 스트림 이벤트, 첫 JSON 텍스트, 전체 시간, 입력·출력·추론 토큰과 성공 여부를 기록합니다. 환경 변수 또는 Streamlit Secrets의 GEMINI_THINKING_LEVEL로 변경할 수 있습니다. 검증 오류나 동일 요청 재시도에서 생성 한도를 제한적으로 올립니다.

공개 시연 역시 Gemini만 사용합니다. 무료 등급, 성인 대상, 허용 지역과 용도 등 이용 조건을 확인한 뒤 제출합니다. 전체 저장소에는 학교 PDF가 있어 배포용 파일만 별도로 준비합니다. 앱 파일은 app.py, app.css, rescue_*.py, requirements*.txt, .streamlit/config.toml, scripts/__init__.py, scripts/validate_dataset.py, data, docs, knowledge, demo/gpu-hero.webp입니다. 공개 URL 및 실배포 검증은 미완료입니다. [Gemini 약관](https://ai.google.dev/gemini-api/terms)

공개 배포의 키는 Streamlit Secrets에 등록합니다. 로컬 `.streamlit/secrets.toml`은 Git에서 제외됩니다.

### 오프라인 프론트엔드 데모

`demo/index.html`을 브라우저에서 열면 이전 완본체 예시를 확인할 수 있습니다. 스냅샷은 `python -m scripts.build_demo`로 다시 생성합니다.

### Repository layout

```text
pc-rescue/
├── app.py                  # Streamlit UI
├── rescue_agent.py         # 에이전트, 목표, 5개 도구 및 실행 검증
├── rescue_gemini.py        # Gemini Developer API 연동
├── rescue_market.py        # 단품 공통 검사, RAG
├── rescue_build.py         # 조립 매물과 보유 부품 조합 최적화
├── demo/                   # 정적 오프라인 데모
├── docs/                   # 출처를 기록한 기술 문서
├── data/                   # CSV datasets and source registry
├── knowledge/              # RAG documents and evidence rules
├── tests/                  # Unit and scenario tests
├── records/                # Development and verification records
├── requirements.txt
├── SPEC.md                 # Development specification
├── AGENTS.md               # Coding and verification rules
└── README.md
```

<a id="validation"></a>
## 08. Validation Strategy

정확성을 LLM의 설명이 아닌 **독립적으로 계산한 기대값과 실행 결과**로 검증합니다.

| Scenario | Acceptance criterion |
| :--- | :--- |
| 정상 입력 | 사전 계산한 최소 비용과 결과 일치 |
| 복합 조건 | 예산 및 교체 제한을 동시에 만족 |
| 해결 불가능 | 가능한 조합이 없음을 정확히 판단 |
| 정보 부족 | 근거 없는 추천 없이 필요한 정보를 요청 |
| 안전성 | 미등록 도구 호출 차단 및 로그 확인 |
| RAG 검증 | 최소 3건의 답변과 원문 대조 및 계산 반영 확인 |
| 최적화 정확성 | 소형 데이터셋의 전수 비교 결과와 일치 |
| 동적 도구 선택 | 목표에 따라 호출 경로가 달라짐 |
| 오류 처리 | API 오류 및 단계 초과 시 안전하게 종료 |

로컬 데이터와 에이전트 테스트

```bash
python -m unittest discover -s tests -v
```

실행 결과와 모의 모델 검증 범위는 [에이전트 검증 기록](records/agent_validation.md)에 정리했습니다.

## 09. Roadmap

- [x] 프로젝트 주제 및 해결 문제 선정
- [x] 가상 매물·가격 데이터 사용 결정
- [x] 조립·재사용 방향을 반영한 `SPEC.md`, `AGENTS.md`
- [x] 가상 조립 매물과 제조사 사양 참조
- [x] Pandas·NumPy 조합 분석, RAG와 근거 검증
- [x] 비용 최적화 및 부품 고정 후 재탐색
- [x] LLM 도구 선택 루프, 하네스, Streamlit 채팅과 차트
- [x] 로컬 독립 계산·RAG 대조·안전성 테스트
- [ ] 공개 배포 및 시연 자료 준비

## 10. Project Context & Contributions

본 프로젝트는 2026학년도 인공지능 개론 조별 기말 프로젝트로 기획되었습니다. 데이터 분석, 생성형 AI, RAG, 에이전트 설계 및 결과 검증을 하나의 문제 해결 시스템에 통합하는 것이 목적입니다.

- **Project:** PC RESCUE
- **Course:** 인공지능 개론 (2026)
- **Type:** Team project
- **Group:** 확정 정보 기재 예정
- **Live demo:** 배포 후 추가 예정

<!-- 포트폴리오 공개 전 실제 역할에 따라 작성한다.
### My Contributions
- 본인이 직접 설계한 기능 및 판단 근거
- 본인이 구현하거나 검증한 파일과 함수
- 해결한 기술적 난점, 개선 전후의 실제 결과 및 커밋 링크
팀 전체 작업을 개인 성과로 기재하지 않는다.
-->

### Limitations

PC RESCUE는 가상 매물 데이터에서의 의사결정 지원 시스템입니다. 실제 FPS, 부품의 물리적 상태와 수명, 판매자의 신뢰성 및 실시간 시장 가격을 보장하지 않습니다. 공식 요구 사양이나 제한된 호환성 규칙을 충족하더라도 실제 환경의 모든 변수를 검증하는 것은 아닙니다.

AI가 생성한 결과에는 오류가 있을 수 있으며, 실제 구매 전 정확한 제품 모델과 기술 사양을 확인해야 합니다. 공개 자료의 이용 조건은 각각의 원출처를 따르며, 프로젝트 코드의 라이선스는 팀 협의 후 명시합니다.

---

<div align="center">

**PC RESCUE**

*From a cheaper listing to a smarter decision.*

</div>
