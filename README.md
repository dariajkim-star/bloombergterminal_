# IBD Research Automation Lab

OpenCV 기반 IB(투자은행) 리서치 자동화 + 시장 데이터 터미널 웹 애플리케이션.
블룸버그 터미널 스타일 UI에서 리서치 자동화 5개 모듈 + 시장 데이터 6개 모듈을 제공하는 프로토타입입니다.

![stack](https://img.shields.io/badge/FastAPI-OpenCV%205.0-orange) ![python](https://img.shields.io/badge/Python-3.12-blue)

## 기능

### 리서치 자동화 (OpenCV)

| 키 | 모듈 | 설명 |
|----|------|------|
| F1 | **EXTRACT** — 표/차트 추출 | IR deck·사업보고서·PDF에서 표 영역 감지 → 격자선 기반 셀 분리 → 셀별 OCR → CSV 다운로드. 차트의 축/막대 요소 구분 |
| F2 | **PIPELINE** — 실적 데이터 파이프라인 | 복수 기업 IR 이미지 배치 처리 → 매출/EBITDA/CAPEX/가이던스 추출 → QoQ 변화율 → 컨센서스 대비 BEAT/MISS 요약 테이블 |
| F3 | **ALT-DATA** — 대체데이터 분석 | 위성사진에서 원유 저장탱크 감지(HoughCircles) + floating-roof 그림자 비율로 저장량 추정 → 유가 방향성 시그널. 주차장/야드 차량 카운팅으로 리테일 매출·출하량 프록시 |
| F4 | **DILIGENCE** — DD 문서 검증 | 스캔 계약서 기울기 자동 보정, 품질 지표, 서명·도장·체크박스 감지, pHash 중복 스캔본 탐지, VDR 체크리스트 생성 |
| F5 | **DECK QC** — 피치북/CIM 검수 | 슬라이드 해상도·선명도 검사, 표/차트/로고 위치 감지, 중복 슬라이드 탐지 |

### 시장 데이터 터미널 (무료 소스)

| 키 | 모듈 | 설명 | 데이터 소스 |
|----|------|------|------------|
| F6 | **MKT** — 시장 모니터 | 주식·지수·선물·환율·원자재·금리·크립토 워치리스트, 전일대비/거래량 급증 감지/스파크라인, 심볼 클릭 시 차트, 60초 자동갱신, 상단 라이브 티커바 | Yahoo Finance (지연) |
| F7 | **NEWS** — 뉴스 와이어 | 매크로/한국시장/유가/M&A/지정학/크레딧 카테고리 헤드라인 피드 + 자유 검색, 1시간 내 속보 강조 | Google News RSS |
| F8 | **EQTY** — 기업분석 | 재무제표(매출/영업이익/순이익/EBITDA + YoY·마진), PER/PBR/EV·EBITDA 멀티플, 1년 주가차트, 애널리스트 컨센서스(목표가·투자의견), 주주구성, 경쟁사 comps 비교 | Yahoo Finance |
| F9 | **BOND** — 금리/채권 | 미 국채 수익률 곡선(현재/1M/1Y 비교), 2s10s 스프레드·커브 형태 판정, IG/BBB/HY 신용 스프레드 시계열(CDS 대용), 회사채 발행금리 간이 추정기, 한국 10Y | FRED 공개 CSV |
| F10 | **DEAL** — 딜 데이터 | M&A precedent transactions(EV/EBITDA 멀티플 통계·섹터 필터), IPO 트래커, DCM 발행 내역, 자문사 리그테이블 | 샘플 데이터셋* |
| — | **XLS** — 엑셀 연동 | 블룸버그 스타일 BDP/BDH/BDS/BQL 터미널 콘솔 + 엑셀 `WEBSERVICE()` 연동 가이드 (애드인 불필요), CSV 내보내기 | Yahoo Finance |

\* 무료 공개 딜 API가 없어(Bloomberg/CapIQ/PitchBook 모두 유료) 교육용 가상 데이터로 구성. UI에 SAMPLE DATA 표기.

## 스크린샷

| 화면 | 설명 |
|------|------|
| ![F1 표 추출](docs/screenshots/shot_f1_extract.png) | **F1 EXTRACT** — 샘플 IR 표 검출(주황 박스)·셀 격자·OCR 추출 결과 |
| ![F3 대체데이터](docs/screenshots/shot_f3_altdata.png) | **F3 ALT-DATA** — 위성사진 원유 탱크 6기 감지, floating-roof 그림자 비율로 저장률 추정 |
| ![F6 시장](docs/screenshots/shot_f6_market.png) | **F6 MKT** — 라이브 워치리스트(주식·지수·환율·원자재·금리·크립토), 거래량 급증 감지·10D 스파크라인 |
| ![F8 기업분석](docs/screenshots/shot_f8_equity.png) | **F8 EQTY** — 삼성전자 재무 스탯·1Y 주가·연간 재무 테이블·애널리스트 컨센서스 |
| ![F9 금리](docs/screenshots/shot_f9_bond.png) | **F9 BOND** — 미 국채 수익률 곡선·2s10s 스프레드·신용 스프레드 |
| ![F10 딜](docs/screenshots/shot_f10_deal.png) | **F10 DEAL** — M&A precedent transactions (SAMPLE DATA) |

## 빠른 시작

```bash
# 1. 의존성 설치
pip install -r requirements.txt

# 2. (선택) OCR 엔진 — 미설치 시 영역 감지만 동작
winget install UB-Mannheim.TesseractOCR

# 3. 데모용 샘플 이미지 생성
python samples/generate_samples.py

# 4. 서버 실행
uvicorn backend.main:app --port 8600

# 5. 브라우저에서 http://localhost:8600 접속
```

각 탭의 `<GO>` 버튼으로 번들 샘플 데모를 즉시 실행할 수 있고,
실제 PDF/이미지를 업로드해 분석할 수도 있습니다. F1~F5 키로 탭 전환.

## 프로젝트 구조

```
ibd-research-lab/
├── backend/
│   ├── main.py                 # FastAPI 앱 + 라우팅 + 정적 서빙
│   └── modules/
│       ├── table_extract.py    # F1: 표 감지·셀 분리·OCR·차트 요소
│       ├── pipeline.py         # F2: 배치 추출·QoQ·beat/miss
│       ├── altdata.py          # F3: 탱크 저장량·차량 카운팅
│       ├── dd_docs.py          # F4: 기울기보정·서명·도장·체크박스·pHash
│       ├── deck_audit.py       # F5: 슬라이드 검수·중복 감지
│       ├── ocr_utils.py        # Tesseract 래퍼 (미설치 시 graceful degradation)
│       ├── market.py           # F6: 시세·시계열·BDP 필드맵 (yfinance + TTL캐시)
│       ├── news.py             # F7: Google News RSS 헤드라인
│       ├── company.py          # F8: 프로필·재무·컨센서스·comps
│       ├── bonds.py            # F9: FRED 국채커브·신용스프레드·발행금리 추정
│       ├── deals.py            # F10: M&A/IPO/DCM·리그테이블 (샘플)
│       └── excel_link.py       # XLS: BDP/BDH/BDS/BQL 미니 파서
├── frontend/                   # 블룸버그 터미널 스타일 SPA (vanilla JS + Chart.js)
│   ├── app.js                  # F1~F5 로직
│   └── app_market.js           # F6~XLS 로직
├── samples/
│   ├── generate_samples.py     # 합성 데모 데이터 생성기 (F1~F5)
│   └── deals.json              # 딜 샘플 데이터셋 (F10)
├── docs/API_SPEC.md            # REST API 명세
├── docs/ARCHITECTURE.md        # 처리 파이프라인 설명
├── DEPLOYMENT.md               # 배포 가이드
└── requirements.txt
```

## 엑셀 연동 (블룸버그 애드인 대응)

서버가 실행 중이면 엑셀에서 애드인 없이 바로 사용:

```
=NUMBERVALUE(WEBSERVICE("http://localhost:8600/api/excel/bdp?ticker=005930.KS&field=PX_LAST&format=text"))
```

| 블룸버그 | 이 프로젝트 | 용도 |
|---|---|---|
| `BDP` | `GET /api/excel/bdp` | 현재/단일 값 (PX_LAST, PE_RATIO 등 20개 필드) |
| `BDH` | `GET /api/excel/bdh` | 과거 시계열 (JSON/CSV — 파워쿼리 연동) |
| `BDS` | `GET /api/excel/bds` | 멀티행 (재무제표, 기관보유, 배당이력) |
| `BQL` | `POST /api/excel/bql` | `get(px_last, pe_ratio) for('AAPL','005930.KS')` 벌크 조회 |

웹 UI의 XLS 탭에서 터미널 콘솔로 4개 함수를 직접 테스트하고 CSV로 내보낼 수 있습니다.

## 데이터 소스와 한계

- **Yahoo Finance (yfinance)**: 무료·키 불필요. 시세는 15~20분 지연 — 진짜 실시간 트레이딩용이 아닌 리서치/모니터링 용도. 한국 종목 일부 필드(PER 등) 결측 있음
- **FRED CSV**: 미 국채 CMT 금리·ICE BofA OAS. 키 불필요, 1영업일 지연
- **Google News RSS**: 헤드라인 무료 피드. 초단타 속보(블룸버그 <GO> 속도)는 아님
- **딜 데이터**: 샘플 — 실무에서는 Bloomberg/Refinitiv/CapIQ 등 유료 단말 필요
- 서버 재시작 시 캐시 초기화 (시세 60초 / 프로필 10분 / FRED 1시간 TTL)

## 핵심 OpenCV 기법

- **표 추출**: adaptive threshold → 모폴로지 open(수평/수직 커널)으로 선 마스크 분리 → 선 교차 프로파일로 행/열 경계 복원 → 셀 crop → Tesseract(숫자 화이트리스트) OCR
- **탱크 저장량**: median blur → HoughCircles(param2=55) → 탱크 내부 어두운 픽셀 비율(그림자) → `fill ≈ 1 − 2.5 × shadow_ratio`
- **기울기 보정**: Canny → HoughLinesP → 수평 텍스트 라인 각도 중앙값 → 아핀 회전
- **서명 감지**: 문서 하단 40%에서 가로로 길고 스트로크 밀도가 낮은(0.05~0.5) connected component
- **도장 감지**: HSV 빨간 대역(0-10°, 165-180°) 마스크 → 원형 비율 필터
- **중복 감지**: 32×32 DCT 저주파 8×8 비트해시(pHash) → 해밍 거리 ≤ 6

## API

전체 명세는 [docs/API_SPEC.md](docs/API_SPEC.md) 참조.
서버 실행 후 `http://localhost:8600/docs` 에서 Swagger UI로 직접 테스트 가능.

## 한계 (프로토타입)

- 합성 샘플 기준으로 튜닝됨 — 실제 저품질 스캔/위성사진에는 파라미터 조정 필요
- OCR 정확도는 원본 해상도에 민감 (권장: 200dpi 이상 렌더링)
- 탱크 저장량 추정은 태양 고도각/촬영 시각 보정이 없는 단순 모델
- 인증/권한 없음 — 사내망 또는 로컬 전용으로 사용
