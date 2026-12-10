<div align="center">

# PC RESCUE

### Buy smarter. Upgrade only what matters.

**사용 목적과 부품 호환성을 고려하는 중고 PC 구매·업그레이드 비용 최적화 AI 에이전트**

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

> **가장 저렴한 컴퓨터가, 가장 저렴한 선택은 아닙니다.**

중고 PC의 판매 가격만으로는 원하는 게임을 실행하기 위해 얼마나 더 지출해야 하는지 알기 어렵습니다. 그래픽카드를 교체하려다가 파워까지 바꿔야 할 수도 있고, 메인보드나 케이스의 규격 때문에 계획했던 업그레이드가 불가능할 수도 있습니다.

PC RESCUE는 이 문제를 **구매와 업그레이드를 포함한 총비용 최소화 문제**로 정의합니다. 사용자의 자연어 목표를 이해하고, 정형 데이터를 분석하고, 관련 기술 문서를 검색하여 예산과 요구 사양, 호환성 조건을 만족하는 구매 대안을 찾는 것을 목표로 합니다.

| 기존의 구매 판단 | PC RESCUE의 접근 |
| :--- | :--- |
| 본체 가격 중심 비교 | 구매가 + 필요한 교체 비용 비교 |
| 부품 모델명 중심 판단 | 문서 기반 요구 사양·호환성 검증 |
| 사용자가 직접 조합을 계산 | Python 기반 후보 탐색 및 비용 최적화 |
| 추천 이유를 확인하기 어려움 | 출처, 제약 검사, 도구 실행 기록 제공 |

**개발 상태:** 가상 시장 데이터셋 2.0.0 및 데이터 QA를 구축했습니다. [데이터 설명](data/README.md)과 [실제 검증 기록](records/dataset_validation.md)을 참고하세요. 아래 앱·에이전트 기능은 설계이며, 구현·RAG 동작·배포 완료를 주장하지 않습니다.

<a id="example"></a>
## 02. What It Looks Like

사용자가 원하는 조건을 자연어로 입력합니다.

```text
40만 원 이하로 포트나이트 권장 사양을 충족하는 중고 PC를 찾아 줘.
부품을 교체해도 괜찮지만, 전체 비용이 가장 저렴했으면 좋겠어.
```

에이전트는 게임 요구 조건을 검색하고 매물과 교체 부품을 조사합니다. 이후 호환성이 확인된 구성의 총비용을 비교합니다.

| 후보 | 본체 가격 | GPU 교체 | RAM 교체 | 파워 교체 | 총비용 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| PC A | 180,000원 | 140,000원 | 30,000원 | 50,000원 | 400,000원 |
| **PC B** | **240,000원** | **60,000원** | **0원** | **0원** | **300,000원** |
| PC C | 320,000원 | 0원 | 0원 | 0원 | 320,000원 |

**추천 예시 — PC B**

- 최종 구매·업그레이드 비용: **300,000원**
- 예산 잔액: **100,000원**
- PC A 대비 총비용 절감: **100,000원**

> 위 결과는 세 후보가 모든 요구 조건을 충족한다고 가정한 가상 비용 예시입니다. 실제 매물, 실시간 시세 또는 앱 실행 결과가 아닙니다.

### Try these prompts

| 목적 | 입력 예시 |
| :--- | :--- |
| 최저 비용 탐색 | 40만 원 이하로 포트나이트 권장 사양을 충족하는 PC를 찾아 줘. |
| 복합 조건 최적화 | 파워를 교체하지 않고 발로란트 권장 사양을 충족하는 가장 저렴한 구성을 찾아 줘. |
| 데이터 분석 | 가상 매물 중 가장 저렴한 PC 3개를 비교해 줘. |

<!-- 실제 데이터셋 확정 후 위 예시를 배포 앱에서 직접 실행해 검증한다. -->

<a id="architecture"></a>
## 03. System Architecture

LLM은 계산기가 아니라 **목표를 해석하고 다음 행동을 선택하는 오케스트레이터**로 사용합니다. 수치 계산과 조건 검증은 Python 도구가 담당합니다.

```mermaid
flowchart TD
    U[User Goal] --> UI[Streamlit Web App]
    UI --> LLM[Gemini · Agent Loop]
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
| `analyze_requirements` | 현재 구성의 부족한 사양 분석 |
| `optimize_upgrade` | 교체 조합 탐색 및 최소 비용 계산 |
| `validate_build` | 최종 구성의 요구 사양·호환성·예산 검증 |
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

최적화 목적은 단순한 PC 가격이 아닌 **전체 구매 비용**입니다.

$$
\min_{x \in \mathcal{F}} \left(C_{\mathrm{PC}} + C_{\mathrm{GPU}} + C_{\mathrm{RAM}} + C_{\mathrm{SSD}} + C_{\mathrm{PSU}}\right)
$$

`F`는 예산, 요구 사양, 물리적·전기적 호환성, 부품 교체 제한을 충족하는 지원 후보 조합의 집합입니다. 교체하지 않는 부품의 비용은 0으로 계산합니다. Pandas로 데이터를 결합·필터링하고 NumPy의 배열 연산과 논리 인덱싱으로 후보 비용을 계산합니다.

지원 범위 내에서만 최적성을 주장하며, 더 저렴할 수 있는 미확인 후보가 존재하면 전체 최저가로 단정하지 않습니다.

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
## 05. Data & Scope

| 데이터 | 구성 |
| :--- | :--- |
| 중고 PC 매물 및 가격 | 직접 설계한 가상 CSV |
| 교체 부품 가격 | 가상 가격 CSV |
| 하드웨어 사양 | 실제 제품 자료를 확인한 사양 |
| RAG 지식 | 공식 게임 요구 사양 및 제조사 기술 자료를 바탕으로 구축 |

현재 데이터는 가상 중고 데스크톱 35개, GPU·RAM·SSD·PSU 교체 후보 31개, 메인보드 4종입니다. CPU·메인보드·케이스 교체는 초기 버전에서 제외합니다. 케이스 ID는 재사용 가능한 가상 장착 프로필의 키이며 실제 제품명과 구분합니다. 근거가 없는 게임별 CPU/GPU 성능 비교는 `UNKNOWN`으로 남깁니다.

**자료 출처 후보** (구현 전 이용 조건과 기술 조건 검증 필요)

- [Riot Games · VALORANT 공식 지원](https://support-valorant.riotgames.com/)
- [Epic Games · Fortnite 공식 지원](https://www.epicgames.com/help/)
- [MSI · B450M PRO-VDH MAX 제품 사양](https://www.msi.com/Motherboard/B450M-PRO-VDH-MAX/Specification)
- 지원할 GPU·PSU·케이스의 제조사 공식 기술 문서

실제 참조 자료의 제목·URL·문서 위치·확인일·출처 유형은 [sources.csv](data/sources.csv)에 기록했습니다. 원문 PDF·표·이미지는 복제하지 않고 독립 작성한 사실 요약만 포함합니다. 위 링크 목록은 기획 단계의 출처 후보이며 실제 제품별 출처는 CSV를 기준으로 합니다. **가상 매물과 가격은 실제 시세 또는 현재 구매 가능성을 의미하지 않습니다.**

데이터만 검증하려면 `python -m pip install -r requirements-data.txt`, `python -m scripts.validate_dataset`, `python -m unittest discover -s tests -v`를 실행합니다. 버전·시드·스키마·파일 해시는 [manifest.json](data/manifest.json)에 기록합니다.

## 06. Tech Stack

| Layer | Technology |
| :--- | :--- |
| Language | Python |
| LLM | Gemini API / `google-genai` (공식 SDK) |
| Agent | Custom Python agent loop & harness |
| Retrieval | 자체 문서 청크·색인·검색 (TF-IDF 기반 예정) |
| Data | Pandas, NumPy, CSV |
| Visualization | Plotly |
| Interface | Streamlit |
| Testing | pytest, 독립 계산 및 원문 비교 |
| Deployment | GitHub, Streamlit Community Cloud |

모델은 무료 API 접근 가능 여부와 구조화 응답 안정성을 확인한 뒤 확정하며 환경 설정으로 교체할 수 있게 설계합니다. LangChain 등의 에이전트 프레임워크 없이 도구 선택과 실행·권한 제어를 직접 구현하는 것이 기술적 목표입니다.

<a id="getting-started"></a>
## 07. Getting Started

### 채팅 프론트엔드 데모

`demo/index.html`을 브라우저로 열면 로컬에서 시연할 수 있습니다. Streamlit으로 같은 화면을 실행하려면 프로젝트 루트에서 다음 명령을 사용합니다.

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

“40만원으로 포트나이트 권장 사양을 맞춰줘”라고 입력한 뒤 “그럼 파워는 그대로 써”라고 이어서 질문해 보세요. 답변 안에서 매물을 눌러 비용, 교체 부품, 검사 근거를 확인할 수 있습니다. 이 단계는 저장된 예시 구성과 로컬 문장 해석으로 동작합니다. 사용자 입력은 브라우저 메모리에서 처리되며 새로고침하면 대화가 초기화됩니다.

데이터 변경 후 시연용 스냅샷은 `requirements-data.txt`를 설치하고 `python -m scripts.build_demo`로 다시 생성합니다.

### 전체 에이전트 실행 계획

아래는 모델 연동 이후에 적용할 설정입니다. 채팅 데모는 API 키 없이 실행됩니다.

**Prerequisites:** Python, Git, [Google AI Studio API key](https://aistudio.google.com/apikey)

저장소를 내려받아 프로젝트 루트에서 가상환경을 생성합니다.

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

`.streamlit/secrets.toml`에 로컬 비밀 설정을 작성합니다. 다음 키 이름은 구현 예정 명세이며 실제 코드와 일치하도록 유지합니다.

```toml
GEMINI_API_KEY = "YOUR_API_KEY"
```

```bash
streamlit run app.py
```

API 키와 `.streamlit/secrets.toml`, `.env` 등은 GitHub에 커밋하지 않습니다. 배포 시에는 Streamlit Secrets를 사용합니다.

### Repository layout · planned

```text
pc-rescue/
├── app.py                  # Streamlit UI
├── agent.py                # LLM orchestration and agent loop
├── harness.py              # Permissions, validation and execution logs
├── tools.py                # Registered data and analysis tools
├── rag.py                  # Document indexing and retrieval
├── optimizer.py            # Cost optimization
├── validator.py            # Constraint and evidence checks
├── charts.py               # Cost comparison charts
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

테스트 실행 명령(구현 후):

```bash
python -m pytest -q
```

현재는 테스트 계획 단계이며 목표 달성률과 실제 실행 결과는 아직 측정하지 않았습니다. 구현 후 테스트 수, 성공·실패 기록, 평가 데이터 버전과 수정 내역을 공개 가능한 범위에서 기록합니다.

## 09. Roadmap

- [x] 프로젝트 주제 및 해결 문제 선정
- [x] 가상 매물·가격 데이터 사용 결정
- [ ] `SPEC.md`, `AGENTS.md` 작성 및 팀 검토
- [ ] CSV 구축 및 실제 사양·공식 근거 확인
- [ ] Pandas·NumPy 분석과 RAG 검색 구현
- [ ] 호환성 검사 및 최소 비용 조합 탐색
- [ ] LLM 도구 선택 루프 및 하네스 구현
- [ ] Streamlit UI와 시각화 통합
- [ ] 독립 계산·RAG 원문 비교·안전성 테스트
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
