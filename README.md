# IBD Research Automation Lab

OpenCV 기반 IB(투자은행) 리서치 자동화 웹 애플리케이션.
블룸버그 터미널 스타일 UI에서 4개 리서치 자동화 모듈을 제공하는 프로토타입입니다.

![stack](https://img.shields.io/badge/FastAPI-OpenCV%205.0-orange) ![python](https://img.shields.io/badge/Python-3.12-blue)

## 기능

| 키 | 모듈 | 설명 |
|----|------|------|
| F1 | **EXTRACT** — 표/차트 추출 | IR deck·사업보고서·PDF에서 표 영역 감지 → 격자선 기반 셀 분리 → 셀별 OCR → CSV 다운로드. 차트의 축/막대 요소 구분 |
| F2 | **PIPELINE** — 실적 데이터 파이프라인 | 복수 기업 IR 이미지 배치 처리 → 매출/EBITDA/CAPEX/가이던스 추출 → QoQ 변화율 → 컨센서스 대비 BEAT/MISS 요약 테이블 |
| F3 | **ALT-DATA** — 대체데이터 분석 | 위성사진에서 원유 저장탱크 감지(HoughCircles) + floating-roof 그림자 비율로 저장량 추정 → 유가 방향성 시그널. 주차장/야드 차량 카운팅으로 리테일 매출·출하량 프록시 |
| F4 | **DILIGENCE** — DD 문서 검증 | 스캔 계약서 기울기 자동 보정, 품질 지표, 서명·도장·체크박스 감지, pHash 중복 스캔본 탐지, VDR 체크리스트 생성 |
| F5 | **DECK QC** — 피치북/CIM 검수 | 슬라이드 해상도·선명도 검사, 표/차트/로고 위치 감지, 중복 슬라이드 탐지 |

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
│       └── ocr_utils.py        # Tesseract 래퍼 (미설치 시 graceful degradation)
├── frontend/                   # 블룸버그 터미널 스타일 SPA (vanilla JS)
├── samples/generate_samples.py # 합성 데모 데이터 생성기
├── docs/API_SPEC.md            # REST API 명세
├── docs/ARCHITECTURE.md        # 처리 파이프라인 설명
├── DEPLOYMENT.md               # 배포 가이드
└── requirements.txt
```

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
