"""Feature B — 리포트 자동 생성용 데이터 파이프라인.

PDF/이미지 수집 → OpenCV 표 분리 → OCR 숫자 추출 → pandas 정리
→ QoQ 변화율 계산 → 컨센서스 대비 beat/miss → 요약 테이블 생성
"""
import json
import re
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from .table_extract import analyze_document

METRIC_KEYWORDS = {
    "revenue": ["revenue", "sales", "매출"],
    "ebitda": ["ebitda"],
    "capex": ["capex", "capital"],
    "guidance": ["guidance", "가이던스"],
}


def _parse_number(text: str):
    """OCR 텍스트에서 숫자 파싱. '1,234.5', '(123)' 음수 표기 지원."""
    if not text:
        return None
    cleaned = text.replace(",", "").replace(" ", "")
    neg = cleaned.startswith("(") and cleaned.endswith(")")
    m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not m:
        return None
    val = float(m.group())
    return -abs(val) if neg else val


def _match_metric(label: str):
    low = (label or "").lower()
    for key, words in METRIC_KEYWORDS.items():
        if any(w in low for w in words):
            return key
    return None


def extract_metrics_from_image(img: np.ndarray) -> dict:
    """IR 표 이미지에서 지표별 (전분기, 당분기) 숫자 추출."""
    result = analyze_document(img, do_ocr=True)
    metrics = {}
    for table in result["tables"]:
        for row in table["data"]:
            if not row:
                continue
            key = _match_metric(row[0])
            if not key:
                continue
            numbers = [n for n in (_parse_number(c) for c in row[1:]) if n is not None]
            if numbers:
                metrics[key] = {
                    "prev_q": numbers[0] if len(numbers) > 1 else None,
                    "curr_q": numbers[-1],
                }
    return {"metrics": metrics, "n_tables": result["n_tables"],
            "ocr_enabled": result["ocr_enabled"],
            "overlay_png_b64": result["overlay_png_b64"]}


def run_pipeline(images: list[tuple[str, np.ndarray]], consensus: dict | None = None) -> dict:
    """복수 기업 IR 이미지 배치 처리 → 요약 테이블 생성.

    images: (기업명, 이미지) 목록
    consensus: {기업명: {metric: 예상치}} — 없으면 beat/miss 생략
    """
    consensus = consensus or {}
    rows = []
    details = []
    for name, img in images:
        extracted = extract_metrics_from_image(img)
        details.append({"company": name,
                        "n_tables": extracted["n_tables"],
                        "metrics_found": list(extracted["metrics"].keys()),
                        "overlay_png_b64": extracted["overlay_png_b64"]})
        comp_cons = consensus.get(name, {})
        for metric, vals in extracted["metrics"].items():
            curr, prev = vals["curr_q"], vals["prev_q"]
            qoq = round((curr - prev) / abs(prev) * 100, 1) if prev else None
            cons_val = comp_cons.get(metric)
            surprise = None
            verdict = None
            if cons_val:
                surprise = round((curr - cons_val) / abs(cons_val) * 100, 1)
                verdict = "BEAT" if surprise > 1 else "MISS" if surprise < -1 else "INLINE"
            rows.append({
                "company": name, "metric": metric.upper(),
                "prev_q": prev, "curr_q": curr, "qoq_pct": qoq,
                "consensus": cons_val, "surprise_pct": surprise, "verdict": verdict,
            })

    df = pd.DataFrame(rows)
    summary_stats = {}
    if not df.empty and "verdict" in df.columns:
        vc = df["verdict"].value_counts(dropna=True).to_dict()
        summary_stats = {k: int(v) for k, v in vc.items()}

    return {
        "n_companies": len(images),
        "n_datapoints": len(rows),
        "verdict_summary": summary_stats,
        "table": rows,
        "details": details,
    }


def load_bundled_consensus(samples_dir: Path) -> dict:
    path = samples_dir / "consensus.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def load_bundled_samples(samples_dir: Path) -> list[tuple[str, np.ndarray]]:
    images = []
    for p in sorted(samples_dir.glob("ir_*.png")):
        img = cv2.imread(str(p))
        if img is not None:
            name = p.stem.replace("ir_", "").replace("_", " ").title()
            images.append((name, img))
    return images
