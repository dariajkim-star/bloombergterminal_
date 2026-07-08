"""IBD Research Automation Lab — FastAPI 서버.

실행: uvicorn backend.main:app --reload --port 8600
"""
import io
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.modules import (altdata, bonds, company, dd_docs, deals,
                             deck_audit, excel_link, market, news, pipeline,
                             table_extract)
from backend.modules.ocr_utils import ocr_available

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
FRONTEND = ROOT / "frontend"

app = FastAPI(
    title="IBD Research Automation Lab",
    description="OpenCV 기반 IB 리서치 자동화 API — 표 추출, 데이터 파이프라인, 대체데이터, DD 문서 처리",
    version="0.1.0",
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


def _read_upload_image(data: bytes, filename: str, page: int = 0) -> np.ndarray:
    """업로드 파일(PDF 또는 이미지) → OpenCV 이미지."""
    if filename.lower().endswith(".pdf"):
        return table_extract.render_pdf_page(data, page_no=page)
    arr = np.frombuffer(data, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, f"이미지 디코딩 실패: {filename}")
    return img


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "opencv": cv2.__version__,
        "ocr_available": ocr_available(),
        "samples_ready": (SAMPLES / "sat_oil_tanks.png").exists(),
    }


@app.get("/api/samples")
def list_samples():
    """번들 샘플 파일 목록 (프론트 데모 버튼용)."""
    files = sorted(p.name for p in SAMPLES.glob("*.png"))
    return {"samples": files}


@app.get("/api/samples/{name}")
def get_sample(name: str):
    path = (SAMPLES / name).resolve()
    if not str(path).startswith(str(SAMPLES.resolve())) or not path.exists():
        raise HTTPException(404, "sample not found")
    return FileResponse(path)


# ── Feature A: 표/차트 추출 ──────────────────────────────────────────
@app.post("/api/extract/table")
async def extract_table(file: UploadFile = File(...), page: int = Form(0),
                        do_ocr: bool = Form(True)):
    data = await file.read()
    img = _read_upload_image(data, file.filename or "upload", page)
    result = table_extract.analyze_document(img, do_ocr=do_ocr)
    if (file.filename or "").lower().endswith(".pdf"):
        result["pdf_pages"] = table_extract.pdf_page_count(data)
        result["page"] = page
    return result


@app.post("/api/extract/chart")
async def extract_chart(file: UploadFile = File(...)):
    data = await file.read()
    img = _read_upload_image(data, file.filename or "upload")
    elements = table_extract.detect_chart_elements(img)
    overlay = img.copy()
    for x1, y1, x2, y2 in elements["axes"]:
        cv2.line(overlay, (x1, y1), (x2, y2), (0, 200, 255), 2)
    for x, y, w, h in elements["bars"]:
        cv2.rectangle(overlay, (x, y), (x + w, y + h), (255, 100, 0), 2)
    return {
        "n_axes": len(elements["axes"]),
        "n_bars": len(elements["bars"]),
        "bars": elements["bars"],
        "overlay_png_b64": table_extract.encode_image_b64(overlay),
    }


# ── Feature B: 데이터 파이프라인 ─────────────────────────────────────
@app.post("/api/pipeline/run")
async def pipeline_run(files: list[UploadFile] = File(default=[])):
    """업로드된 IR 이미지 배치 처리. 파일이 없으면 번들 샘플 5개사로 실행."""
    images = []
    for f in files:
        data = await f.read()
        img = _read_upload_image(data, f.filename or "upload")
        name = Path(f.filename or "company").stem
        images.append((name, img))

    if not images:
        images = pipeline.load_bundled_samples(SAMPLES)
        if not images:
            raise HTTPException(500, "번들 샘플 없음 — python samples/generate_samples.py 실행 필요")

    consensus = pipeline.load_bundled_consensus(SAMPLES)
    return pipeline.run_pipeline(images, consensus)


# ── Feature C: 대체데이터 ────────────────────────────────────────────
@app.post("/api/altdata/tanks")
async def altdata_tanks(file: UploadFile | None = File(default=None)):
    if file is not None:
        data = await file.read()
        img = _read_upload_image(data, file.filename or "upload")
    else:
        img = cv2.imread(str(SAMPLES / "sat_oil_tanks.png"))
        if img is None:
            raise HTTPException(500, "샘플 이미지 없음")
    return altdata.analyze_oil_tanks(img)


@app.post("/api/altdata/vehicles")
async def altdata_vehicles(file: UploadFile | None = File(default=None)):
    if file is not None:
        data = await file.read()
        img = _read_upload_image(data, file.filename or "upload")
    else:
        img = cv2.imread(str(SAMPLES / "sat_parking_lot.png"))
        if img is None:
            raise HTTPException(500, "샘플 이미지 없음")
    return altdata.count_vehicles(img)


# ── Feature D: DD 문서 & 덱 검수 ─────────────────────────────────────
@app.post("/api/dd/analyze")
async def dd_analyze(file: UploadFile | None = File(default=None),
                     sample: str = Form("")):
    if file is not None:
        data = await file.read()
        img = _read_upload_image(data, file.filename or "upload")
    else:
        name = sample or "dd_contract_scan.png"
        img = cv2.imread(str(SAMPLES / name))
        if img is None:
            raise HTTPException(500, "샘플 이미지 없음")
    return dd_docs.analyze_dd_document(img)


@app.post("/api/deck/audit")
async def deck_audit_api(files: list[UploadFile] = File(default=[])):
    """슬라이드 이미지 배치 검수 + 중복 감지. 파일 없으면 번들 샘플."""
    slides = []
    for f in files:
        data = await f.read()
        img = _read_upload_image(data, f.filename or "upload")
        slides.append((f.filename or "slide", img))

    if not slides:
        for p in sorted(SAMPLES.glob("deck_slide_*.png")):
            img = cv2.imread(str(p))
            if img is not None:
                slides.append((p.name, img))
        if not slides:
            raise HTTPException(500, "번들 샘플 없음")

    results = []
    hashes = []
    for name, img in slides:
        audit = deck_audit.audit_slide(img)
        audit["name"] = name
        hashes.append({"name": name, "phash": audit["phash"]})
        results.append(audit)

    duplicates = deck_audit.find_duplicates(hashes)
    return {"n_slides": len(results), "slides": results, "duplicates": duplicates}


# ── F6: 실시간 시장 데이터 ───────────────────────────────────────────
@app.get("/api/market/quotes")
def market_quotes(symbols: str = Query("")):
    """워치리스트 시세. symbols 미지정 시 기본 워치리스트."""
    syms = [s.strip() for s in symbols.split(",") if s.strip()] or None
    try:
        return market.get_quotes(syms)
    except Exception as e:
        raise HTTPException(502, f"시세 조회 실패: {e}")


@app.get("/api/market/history")
def market_history(symbol: str, period: str = "1y", interval: str = "1d"):
    try:
        return market.get_history(symbol, period=period, interval=interval)
    except Exception as e:
        raise HTTPException(502, f"시계열 조회 실패: {e}")


# ── F7: 뉴스 속보 ────────────────────────────────────────────────────
@app.get("/api/news/headlines")
def news_headlines(category: str = "", q: str = "", limit: int = 30):
    """카테고리 프리셋(macro/korea/oil/ma/geo/credit) 또는 자유 검색(q)."""
    try:
        if q:
            return news.fetch_headlines(q, limit)
        return news.category_headlines(category or "macro", limit)
    except KeyError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"뉴스 조회 실패: {e}")


# ── F8: 기업 분석 ────────────────────────────────────────────────────
@app.get("/api/company/profile")
def company_profile(ticker: str):
    try:
        return company.get_profile(ticker)
    except ValueError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(502, f"기업 조회 실패: {e}")


@app.get("/api/company/financials")
def company_financials(ticker: str):
    try:
        return company.get_financials(ticker)
    except Exception as e:
        raise HTTPException(502, f"재무 조회 실패: {e}")


@app.get("/api/company/chart")
def company_chart(ticker: str, period: str = "1y"):
    try:
        return company.get_price_chart(ticker, period)
    except Exception as e:
        raise HTTPException(502, f"차트 조회 실패: {e}")


@app.get("/api/company/comps")
def company_comps(tickers: str):
    """쉼표 구분 티커 목록의 밸류에이션 비교."""
    syms = [s.strip() for s in tickers.split(",") if s.strip()]
    if not syms:
        raise HTTPException(400, "tickers 필요 (예: AAPL,MSFT,GOOGL)")
    return company.get_comps(syms)


# ── F9: 채권·금리 ────────────────────────────────────────────────────
@app.get("/api/bonds/yield_curve")
def bonds_yield_curve():
    try:
        return bonds.get_yield_curve()
    except Exception as e:
        raise HTTPException(502, f"금리 커브 조회 실패: {e}")


@app.get("/api/bonds/credit_spreads")
def bonds_credit_spreads(days: int = 365):
    try:
        return bonds.get_credit_spreads(days)
    except Exception as e:
        raise HTTPException(502, f"스프레드 조회 실패: {e}")


@app.get("/api/bonds/issuance_estimate")
def bonds_issuance(rating: str = "BBB", maturity_yr: int = 5):
    try:
        return bonds.issuance_estimate(rating, maturity_yr)
    except Exception as e:
        raise HTTPException(502, f"발행금리 추정 실패: {e}")


# ── F10: 딜 데이터 (샘플) ────────────────────────────────────────────
@app.get("/api/deals/ma")
def deals_ma(sector: str = "", country: str = ""):
    return deals.list_ma(SAMPLES, sector or None, country or None)


@app.get("/api/deals/ipo")
def deals_ipo():
    return deals.list_ipo(SAMPLES)


@app.get("/api/deals/dcm")
def deals_dcm():
    return deals.list_dcm(SAMPLES)


@app.get("/api/deals/league")
def deals_league():
    return deals.league_table(SAMPLES)


# ── F11: 엑셀 연동 (BDP/BDH/BDS/BQL) ─────────────────────────────────
@app.get("/api/excel/bdp")
def excel_bdp(ticker: str, field: str = "PX_LAST", format: str = "json"):
    try:
        result = excel_link.bdp(ticker, field)
    except KeyError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"조회 실패: {e}")
    if format == "text":  # 엑셀 WEBSERVICE()용 플레인 텍스트
        return PlainTextResponse(str(result["value"]))
    return result


@app.get("/api/excel/bdh")
def excel_bdh(ticker: str, field: str = "PX_LAST", start: str = "",
              end: str = "", period: str = "1y", interval: str = "1d",
              format: str = "json"):
    try:
        result = excel_link.bdh(ticker, field, start or None, end or None,
                                period, interval)
    except Exception as e:
        raise HTTPException(502, f"조회 실패: {e}")
    if format == "csv":
        csv = "date,value\n" + "\n".join(f"{r['date']},{r['value']}" for r in result["rows"])
        return PlainTextResponse(csv, media_type="text/csv")
    return result


@app.get("/api/excel/bds")
def excel_bds(ticker: str, item: str):
    try:
        return excel_link.bds(ticker, item)
    except KeyError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"조회 실패: {e}")


class BqlBody(BaseModel):
    query: str


@app.post("/api/excel/bql")
def excel_bql(body: BqlBody):
    try:
        return excel_link.bql(body.query)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"조회 실패: {e}")


# 프론트엔드 정적 서빙 (마지막에 마운트)
app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")
