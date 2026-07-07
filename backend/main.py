"""IBD Research Automation Lab — FastAPI 서버.

실행: uvicorn backend.main:app --reload --port 8600
"""
import io
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.modules import altdata, dd_docs, deck_audit, pipeline, table_extract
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


# 프론트엔드 정적 서빙 (마지막에 마운트)
app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")
