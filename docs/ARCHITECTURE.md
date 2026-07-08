# 아키텍처 & 처리 파이프라인

```
┌─────────────────────────────────────────────────────────┐
│  frontend/ (vanilla JS SPA — 블룸버그 터미널 스타일)        │
│  F1 EXTRACT · F2 PIPELINE · F3 ALT-DATA · F4 DD · F5 QC │
└──────────────────────┬──────────────────────────────────┘
                       │ multipart POST (fetch)
┌──────────────────────▼──────────────────────────────────┐
│  backend/main.py (FastAPI, port 8600)                   │
│  · 정적 서빙(/) · REST API(/api/*) · Swagger(/docs)      │
└──────────────────────┬──────────────────────────────────┘
                       │
        ┌──────────────┼───────────────┬─────────────┐
        ▼              ▼               ▼             ▼
  table_extract   pipeline        altdata       dd_docs / deck_audit
  (OpenCV+OCR)   (pandas 집계)  (Hough/블롭)   (모폴로지/HSV/pHash)
```

## 모듈별 파이프라인

### F1 `table_extract.py`
```
PDF bytes ─PyMuPDF 200dpi─▶ BGR 이미지
  ▶ adaptiveThreshold(반전)
  ▶ morphology open — 가로 커널(w/30×1) → 수평선 마스크
                      세로 커널(1×h/30) → 수직선 마스크
  ▶ 선 마스크 합성 → 외곽 컨투어 → 표 후보 영역
  ▶ 영역 내 행/열 프로파일 → 셀 경계 복원
  ▶ 셀 crop(5px 패딩으로 격자선 제거)
  ▶ Tesseract OCR — 라벨 셀: eng+kor psm7
                    값 셀: 숫자 화이트리스트(0-9.,%()-)
  ▶ 실패 시 일반 OCR 재시도, Tesseract 미설치 시 빈 문자열
```
전처리(`ocr_utils.preprocess_for_ocr`): 높이 80px 미만 셀은 2배 이상 업스케일 → Otsu 이진화 → 극성 통일(흰 배경) → 10px 흰 여백.

### F2 `pipeline.py`
```
IR 이미지 N개 ─▶ F1 표 추출 ─▶ 라벨 키워드 매칭(revenue/ebitda/capex/guidance)
  ▶ 숫자 파싱("1,234" / "(123)" 음수 지원)
  ▶ QoQ = (curr − prev) / |prev|
  ▶ surprise = (curr − consensus) / |consensus|
  ▶ verdict: >+1% BEAT / <−1% MISS / INLINE
  ▶ pandas 집계 → 요약 테이블 JSON
```

### F3 `altdata.py`
- **탱크**: medianBlur(5) → HoughCircles(dp=1.2, param2=55) → 탱크 내부 원형 마스크에서 `pixel < median×0.6` 그림자 비율 → `fill = clip(1 − 2.5×shadow, 0, 1)`. 평균 fill로 유가 시그널 산출.
- **차량**: adaptiveThreshold(Gaussian, 31, 8) → close/open 노이즈 제거 → 컨투어 중 면적 0.02%~1%·종횡비 0.35~3.5·채움율 >0.4 블롭 카운팅.

### F4 `dd_docs.py`
- **기울기**: Canny → HoughLinesP → |각도|<20° 라인들의 중앙값 → warpAffine 보정 (>0.5°일 때만).
- **품질**: Laplacian 분산(선명도, >100 OK), 그레이 표준편차(대비, >40 OK).
- **도장**: HSV 빨강 2대역 마스크 → close → 면적>250·종횡비 0.5~2.0.
- **서명**: 하단 40% 이진화 → dilate → 종횡비 1.5~12, 스트로크 밀도 0.05~0.5 (인쇄 텍스트/직선과 구분).
- **체크박스**: 12~60px 정사각 4각형 컨투어 → 내부 중앙 50% 영역 평균 > 30이면 체크. 안/밖 이중 컨투어는 큰 것 우선 dedup.
- **pHash**: 32×32 축소 → DCT → 저주파 8×8 → 중앙값 기준 64bit 해시.

### F5 `deck_audit.py`
해상도(≥1280×720)·선명도(Laplacian>60) 검사 + F1 표 감지 + 차트 막대(침식으로 축 선 분리 후 채움율>0.7 세로 블롭) + 로고 후보(모서리 부근 고채도 블롭) + pHash 쌍별 해밍 거리로 중복 판정.

## 시장 데이터 계층 (F6~XLS)

```
frontend (Chart.js + vanilla JS)
   │
   ▼
FastAPI ──▶ market.py ──▶ Yahoo Finance (yfinance)   · 시세/시계열/기업 필드
        ──▶ news.py   ──▶ Google News RSS            · 헤드라인
        ──▶ company.py──▶ Yahoo Finance              · 재무/컨센서스/comps
        ──▶ bonds.py  ──▶ FRED fredgraph.csv (무키)  · 국채커브/OAS
        ──▶ deals.py  ──▶ samples/deals.json         · 딜 샘플
        ──▶ excel_link.py                            · BDP/BDH/BDS/BQL 파서
```

- **TTL 캐시**: 시세 60초 / BDP 필드 120초 / 시계열 5분 / 프로필 10분 / 재무·FRED 1시간. 인메모리 dict — 프로세스 재시작 시 초기화, 멀티워커 배포 시 Redis 교체 지점.
- **BDP 필드맵**: 블룸버그 니모닉(PX_LAST 등) → yfinance `info`/`fast_info` 키로 변환. `market.FIELD_MAP` 한 곳에서 관리.
- **BQL 미니 파서**: `get(<fields>) for(<tickers>)` 정규식 파싱 → `get_fields_bulk`. 실제 BQL의 where/그룹핑은 미지원 (프로토타입 범위).
- **차트 팔레트**: `#e65100/#0288d1/#d81b60` — dataviz 검증기 4개 체크(명도밴드·채도·CVD ΔE42·대비) 통과. 등락 표시는 status 색(green/red)으로 분리.
- **엑셀 연동**: 애드인 대신 `WEBSERVICE()`(단일값 text) + 파워쿼리(CSV) 두 경로. localhost 서버가 데이터 게이트웨이 역할.

## 설계 결정

- **base64 오버레이 응답**: 프로토타입 단순성을 위해 파일 저장 없이 JSON에 이미지 포함. 프로덕션에서는 오브젝트 스토리지 + URL 반환으로 교체 권장.
- **OCR graceful degradation**: Tesseract 미설치 환경(예: 일부 배포 플랫폼)에서도 영역 감지 기능은 완전 동작.
- **합성 샘플 번들**: 실데이터 없이 전체 플로우 시연 가능. `samples/generate_samples.py`가 IR 표 5개사, 위성 탱크/주차장, 계약서 스캔(서명/무서명), 피치북 슬라이드(정상/중복/저해상도)를 생성.
- **OpenCV 5.0 호환**: `HoughLinesP` 반환 shape 변경에 대응해 `reshape(-1, 4)` 사용.
