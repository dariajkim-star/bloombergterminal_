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

## 오류

| 코드 | 의미 |
|---|---|
| 400 | 이미지 디코딩 실패 (지원 형식: PDF/PNG/JPG) |
| 404 | 샘플 파일 없음 |
| 500 | 번들 샘플 미생성 (`python samples/generate_samples.py` 실행 필요) 또는 내부 오류 |
