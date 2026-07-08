# API 명세서 — IBD Research Automation Lab

Base URL: `http://localhost:8600`
모든 응답은 `application/json`. 업로드는 `multipart/form-data`.
Swagger UI: `/docs`, OpenAPI 스키마: `/openapi.json`

공통 필드: 이미지 결과가 있는 응답은 `overlay_png_b64` (base64 PNG, 감지 결과 주석 오버레이)를 포함한다.

---

## 시스템

### `GET /api/health`
서버·OCR 상태 확인.

**응답**
```json
{ "status": "ok", "opencv": "5.0.0", "ocr_available": true, "samples_ready": true }
```

### `GET /api/samples`
번들 샘플 파일명 목록. → `{ "samples": ["ir_alpha_semicon.png", ...] }`

### `GET /api/samples/{name}`
샘플 이미지 PNG 반환. 존재하지 않으면 `404`.

---

## F1 — 표/차트 추출

### `POST /api/extract/table`
PDF 또는 이미지에서 표 감지 + 셀 분리 + OCR.

| 파라미터 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `file` | file | O | PDF / PNG / JPG |
| `page` | int form | X | PDF 페이지 (0-base, 기본 0) |
| `do_ocr` | bool form | X | OCR 수행 여부 (기본 true) |

**응답**
```json
{
  "ocr_enabled": true,
  "n_tables": 1,
  "n_text_blocks": 2,
  "tables": [{
    "id": 1,
    "bbox": [40, 130, 920, 350],
    "n_rows": 5, "n_cols": 3,
    "data": [["Metric","Q1 2026","Q2 2026"], ["Revenue","12,450","13,820"]]
  }],
  "overlay_png_b64": "...",
  "pdf_pages": 12,          // PDF 업로드 시에만
  "page": 0                 // PDF 업로드 시에만
}
```

### `POST /api/extract/chart`
차트 이미지에서 축(axes)·막대(bars) 요소 감지.

| 파라미터 | 타입 | 필수 |
|---|---|---|
| `file` | file | O |

**응답**: `{ "n_axes": 4, "n_bars": 5, "bars": [[x,y,w,h],...], "overlay_png_b64": "..." }`

---

## F2 — 실적 데이터 파이프라인

### `POST /api/pipeline/run`
복수 IR 이미지 배치 처리 → 지표 추출 → QoQ → 컨센서스 beat/miss.

| 파라미터 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `files` | file[] | X | 미지정 시 번들 샘플 5개사로 실행 |

인식 지표: `Revenue/Sales/매출`, `EBITDA`, `CAPEX`, `Guidance`. 컨센서스는 `samples/consensus.json`에서 파일명(기업명) 매칭.

**응답**
```json
{
  "n_companies": 5,
  "n_datapoints": 20,
  "verdict_summary": { "BEAT": 10, "INLINE": 3, "MISS": 7 },
  "table": [{
    "company": "Alpha Semicon", "metric": "REVENUE",
    "prev_q": 12450.0, "curr_q": 13820.0, "qoq_pct": 11.0,
    "consensus": 14051, "surprise_pct": -1.6, "verdict": "MISS"
  }],
  "details": [{ "company": "...", "n_tables": 1, "metrics_found": ["revenue"], "overlay_png_b64": "..." }]
}
```
`verdict`: surprise > +1% → `BEAT`, < −1% → `MISS`, 그 외 `INLINE`.

---

## F3 — 대체데이터

### `POST /api/altdata/tanks`
위성사진에서 원유 저장탱크 감지 및 저장량 추정.

| 파라미터 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `file` | file | X | 미지정 시 번들 샘플 |

**응답**
```json
{
  "n_tanks": 6,
  "tanks": [{ "center": [160,162], "radius": 90, "shadow_ratio": 0.026, "fill_estimate": 0.94 }],
  "avg_fill_estimate": 0.662,
  "signal": "재고 증가 추세 → 유가 하방 압력 시사",
  "overlay_png_b64": "..."
}
```

### `POST /api/altdata/vehicles`
주차장/공장 야드 차량 카운팅.

| 파라미터 | 타입 | 필수 |
|---|---|---|
| `file` | file | X (미지정 시 샘플) |

**응답**: `{ "n_vehicles": 36, "boxes": [[x,y,w,h],...], "occupancy_note": "...", "overlay_png_b64": "..." }`

---

## F4 — DD 문서 검증

### `POST /api/dd/analyze`
스캔 문서 종합 분석 (기울기·품질·서명·도장·체크박스·pHash).

| 파라미터 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `file` | file | X | 스캔 PDF/이미지 |
| `sample` | str form | X | 번들 샘플명 (`dd_contract_scan.png` 등) |

**응답**
```json
{
  "skew_angle_deg": -2.49,
  "deskew_applied": true,
  "quality": { "sharpness": 535.8, "sharpness_ok": true, "contrast": 28.8, "contrast_ok": false },
  "n_stamps": 1, "stamps": [{ "bbox": [648,918,104,104], "area": 8500 }],
  "n_signatures": 1, "signatures": [{ "bbox": [200,940,360,60], "stroke_density": 0.12 }],
  "n_checkboxes": 2, "checkboxes": [{ "bbox": [79,679,33,33], "checked": true }],
  "phash": "1011...",
  "issues": ["미체크 체크박스 1개 발견"],
  "status": "REVIEW",
  "overlay_png_b64": "..."
}
```
`status`: 이슈 없으면 `PASS`, 있으면 `REVIEW`.

---

## F5 — 피치북/CIM 검수

### `POST /api/deck/audit`
슬라이드 이미지 배치 검수 + 중복 감지.

| 파라미터 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `files` | file[] | X | 미지정 시 번들 샘플 3장 |

**응답**
```json
{
  "n_slides": 3,
  "slides": [{
    "name": "deck_slide_1.png",
    "resolution": [1600, 900], "resolution_ok": true,
    "sharpness": 812.3, "sharpness_ok": true,
    "n_tables": 2, "n_chart_bars": 5, "n_logo_candidates": 1,
    "phash": "...", "issues": [], "status": "PASS",
    "overlay_png_b64": "..."
  }],
  "duplicates": [{ "a": "deck_slide_1.png", "b": "deck_slide_1_copy.png", "hamming": 0, "verdict": "동일본" }]
}
```
중복 판정: 해밍 거리 ≤ 2 → `동일본`, ≤ 6 → `유사본(확인 필요)`.

---

## F6 — 실시간 시장 데이터

### `GET /api/market/quotes`
워치리스트 배치 시세 (60초 캐시).

| 파라미터 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `symbols` | str | X | 쉼표 구분 심볼. 미지정 시 기본 12종 (삼성전자·KOSPI·S&P·선물·환율·WTI·금·美금리·BTC 등) |

**응답**
```json
{
  "quotes": [{
    "symbol": "005930.KS", "label": "삼성전자", "class": "EQUITY",
    "last": 296000.0, "prev_close": 318000.0,
    "chg": -22000.0, "chg_pct": -6.92,
    "volume": 33812345, "vol_surge": 2.4,
    "spark": [310000, ...], "asof": "2026-07-06"
  }],
  "delayed": true, "source": "Yahoo Finance (지연 시세)"
}
```
`vol_surge`: 최근 거래량 ÷ 직전 5일 평균 (≥2면 거래량 급증).

### `GET /api/market/history`
| 파라미터 | 기본 | 설명 |
|---|---|---|
| `symbol` | 필수 | 심볼 |
| `period` | 1y | 1d/5d/1mo/6mo/1y/5y/max |
| `interval` | 1d | 1m/5m/1h/1d/1wk |

**응답**: `{ "symbol", "n", "series": [{ "date","open","high","low","close","volume" }] }`

---

## F7 — 뉴스 속보

### `GET /api/news/headlines`
| 파라미터 | 설명 |
|---|---|
| `category` | macro / korea / oil / ma / geo / credit (기본 macro) |
| `q` | 자유 검색어 (지정 시 category 무시) |
| `limit` | 기본 30 |

**응답**: `{ "query", "n", "items": [{ "title","source","link","published","age_min" }] }` — `age_min` 오름차순.

---

## F8 — 기업 분석

### `GET /api/company/profile?ticker=`
개요·밸류에이션·컨센서스·주주구성. 404: 심볼 오류.
```json
{
  "name": "Samsung Electronics Co., Ltd.", "sector": "Technology",
  "price": 296000.0, "market_cap": 1943700000000000, "currency": "KRW",
  "valuation": { "per_trailing": null, "per_forward": 4.1, "pbr": 2.1, "ev_ebitda": 14.2, "beta": 1.1 },
  "range_52w": { "high": 340000, "low": 170000 },
  "consensus": { "target_mean": 470289.7, "upside_pct": 58.9, "rec_label": "Buy", "n_analysts": 28 },
  "ownership": { "insiders_pct": 20.1, "institutions_pct": 35.4 }
}
```

### `GET /api/company/financials?ticker=`
연간(최대 5기)/분기 손익: 매출·영업이익·순이익·EBITDA + `revenue_yoy_pct`, `op_margin_pct`.

### `GET /api/company/chart?ticker=&period=1y`
일봉 시계열 (history와 동일 스키마).

### `GET /api/company/comps?tickers=A,B,C`
경쟁사 밸류에이션 비교. **응답**: `{ "table": [{ticker, NAME, PX_LAST, PE_RATIO, EV_TO_EBITDA, ...}], "stats": { "PE_RATIO": {"mean","median"}, ... } }`

---

## F9 — 채권·금리

### `GET /api/bonds/yield_curve`
미 국채 커브 3개 스냅샷 + 커브 판정.
```json
{
  "curves": { "latest": { "date": "2026-07-02", "points": [{"maturity_yr": 2, "yield_pct": 4.14}, ...] },
              "1m_ago": {...}, "1y_ago": {...} },
  "spread_2s10s_bp": 35.0, "curve_shape": "정상 (우상향)",
  "kr_10y": { "date": "2026-05-01", "yield_pct": 4.08 }
}
```

### `GET /api/bonds/credit_spreads?days=365`
IG/BBB/HY OAS 요약 + 주간 시계열. **응답**: `{ "summary": [{"name":"BBB_OAS","oas_bp":94,"chg_1m_bp":1.0}], "series": {...} }`

### `GET /api/bonds/issuance_estimate?rating=BBB&maturity_yr=5`
발행금리 간이 추정: 국채 커브 선형보간 + 등급 OAS. **응답**: `{ "treasury_base_pct": 4.23, "credit_spread_pct": 0.94, "est_coupon_pct": 5.17 }`

---

## F10 — 딜 데이터 (샘플)

모든 응답에 `"sample_data": true` 포함 — 교육용 가상 데이터.

| 엔드포인트 | 응답 요약 |
|---|---|
| `GET /api/deals/ma?sector=&country=` | M&A 목록 + `ev_ebitda_stats`(mean/median/min/max) + `sectors` 목록 |
| `GET /api/deals/ipo` | IPO 목록 + 평균 첫날 수익률 |
| `GET /api/deals/dcm` | 회사채/인수금융 발행 내역 |
| `GET /api/deals/league` | `ma_advisory`(full credit) / `underwriting`(균등배분) 리그테이블 |

---

## XLS — 엑셀 연동 (BDP/BDH/BDS/BQL)

### `GET /api/excel/bdp?ticker=&field=PX_LAST&format=json|text`
단일 값. `format=text`는 엑셀 `WEBSERVICE()`용 플레인 텍스트.
지원 필드(20): `PX_LAST PX_VOLUME CUR_MKT_CAP PE_RATIO PE_RATIO_FWD PX_TO_BOOK_RATIO EV_TO_EBITDA DVD_YLD BETA PX_HIGH_52WK PX_LOW_52WK TARGET_PRICE REC_CONSENSUS NAME SECTOR INDUSTRY TOT_REVENUE EBITDA TOT_DEBT FCF`

### `GET /api/excel/bdh?ticker=&field=PX_LAST&start=&end=&period=1y&interval=1d&format=json|csv`
시계열. `format=csv`는 파워쿼리 "웹에서 가져오기" 연동용.

### `GET /api/excel/bds?ticker=&item=`
멀티행. `item`: `FINANCIALS_ANNUAL` / `FINANCIALS_QUARTERLY` / `TOP_HOLDERS` / `DIVIDENDS`

### `POST /api/excel/bql`
Body: `{ "query": "get(px_last, pe_ratio) for('AAPL','005930.KS')" }`
**응답**: `{ "fields", "tickers", "table": [{ticker, PX_LAST, PE_RATIO}] }`

---

## 오류

| 코드 | 의미 |
|---|---|
| 400 | 이미지 디코딩 실패 / 미지원 필드·item / BQL 문법 오류 |
| 404 | 샘플 파일 없음 / 티커 조회 실패 |
| 500 | 번들 샘플 미생성 (`python samples/generate_samples.py` 실행 필요) 또는 내부 오류 |
| 502 | 외부 데이터 소스(Yahoo/FRED/Google News) 조회 실패 |
