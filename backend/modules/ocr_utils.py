"""OCR utilities — pytesseract wrapper with graceful degradation.

Tesseract 바이너리가 없으면 OCR 없이 영역 감지 결과만 반환한다.
"""
import os
import shutil

import cv2
import numpy as np

TESSERACT_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]

_tesseract_ready = False
try:
    import pytesseract

    _path = shutil.which("tesseract")
    if not _path:
        for cand in TESSERACT_CANDIDATES:
            if os.path.exists(cand):
                _path = cand
                break
    if _path:
        pytesseract.pytesseract.tesseract_cmd = _path
        _tesseract_ready = True
except ImportError:
    pytesseract = None


def ocr_available() -> bool:
    return _tesseract_ready


def preprocess_for_ocr(img: np.ndarray) -> np.ndarray:
    """OCR 정확도를 높이기 위한 전처리: 그레이스케일 → 업스케일 → 이진화."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    h, w = gray.shape
    if h < 80:
        scale = max(2, 80 // max(h, 1))
        gray = cv2.resize(gray, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # 흰 배경 + 검은 글자 형태로 통일
    if binary.mean() < 127:
        binary = 255 - binary
    binary = cv2.copyMakeBorder(binary, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
    return binary


def ocr_text(img: np.ndarray, numeric_hint: bool = False, lang: str = "eng+kor") -> str:
    """이미지 영역에서 텍스트 추출. Tesseract 미설치 시 빈 문자열."""
    if not _tesseract_ready:
        return ""
    processed = preprocess_for_ocr(img)
    config = "--psm 7"
    if numeric_hint:
        config += " -c tessedit_char_whitelist=0123456789.,%()-"
        lang = "eng"
    try:
        text = pytesseract.image_to_string(processed, lang=lang, config=config)
        return text.strip()
    except Exception:
        try:
            text = pytesseract.image_to_string(processed, lang="eng", config=config)
            return text.strip()
        except Exception:
            return ""
