"""Feature A — IR 자료/사업보고서/PDF 표 추출.

OpenCV 파이프라인:
  1. PDF 페이지 → 이미지 렌더링 (PyMuPDF)
  2. 모폴로지 연산으로 수평/수직 선 감지
  3. 선 교차점으로 표 격자 복원, 셀 단위 분리
  4. 셀별 OCR로 숫자/텍스트 추출
  5. 선이 없는 표는 텍스트 블록 정렬 기반으로 추정
"""
import base64

import cv2
import numpy as np

from .ocr_utils import ocr_available, ocr_text


def render_pdf_page(pdf_bytes: bytes, page_no: int = 0, dpi: int = 200) -> np.ndarray:
    import fitz  # PyMuPDF

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page_no = max(0, min(page_no, len(doc) - 1))
    page = doc[page_no]
    pix = page.get_pixmap(dpi=dpi)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img = cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
    else:
        img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    doc.close()
    return img


def pdf_page_count(pdf_bytes: bytes) -> int:
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    n = len(doc)
    doc.close()
    return n


def detect_grid_lines(binary: np.ndarray):
    """모폴로지 커널로 수평선/수직선 마스크 추출."""
    h, w = binary.shape
    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(w // 30, 10), 1))
    vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(h // 30, 10)))
    horiz = cv2.morphologyEx(binary, cv2.MORPH_OPEN, horiz_kernel, iterations=2)
    vert = cv2.morphologyEx(binary, cv2.MORPH_OPEN, vert_kernel, iterations=2)
    return horiz, vert


def find_table_regions(img: np.ndarray, min_area_ratio: float = 0.005):
    """표 후보 영역(격자 밀도가 높은 영역) 찾기."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    binary = cv2.adaptiveThreshold(
        ~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, -2
    )
    horiz, vert = detect_grid_lines(binary)
    grid = cv2.add(horiz, vert)
    grid = cv2.dilate(grid, np.ones((3, 3), np.uint8), iterations=2)

    contours, _ = cv2.findContours(grid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    img_area = img.shape[0] * img.shape[1]
    regions = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w * h > img_area * min_area_ratio and w > 80 and h > 40:
            regions.append((x, y, w, h))
    regions.sort(key=lambda r: (r[1], r[0]))
    return regions, horiz, vert


def extract_cells(img: np.ndarray, region, horiz: np.ndarray, vert: np.ndarray):
    """표 영역 내 선 위치로 행/열 경계를 복원해 셀 좌표 목록 생성."""
    x, y, w, h = region
    h_roi = horiz[y : y + h, x : x + w]
    v_roi = vert[y : y + w if False else y + h, x : x + w]

    row_profile = h_roi.sum(axis=1)
    col_profile = v_roi.sum(axis=0)

    def profile_to_lines(profile, min_gap):
        thresh = profile.max() * 0.3 if profile.max() > 0 else 1
        idx = np.where(profile > thresh)[0]
        lines = []
        for i in idx:
            if not lines or i - lines[-1] > min_gap:
                lines.append(int(i))
        return lines

    rows = profile_to_lines(row_profile, min_gap=8)
    cols = profile_to_lines(col_profile, min_gap=8)

    if len(rows) < 2 or len(cols) < 2:
        return []

    cells = []
    for ri in range(len(rows) - 1):
        row_cells = []
        for ci in range(len(cols) - 1):
            cx1, cy1 = x + cols[ci], y + rows[ri]
            cx2, cy2 = x + cols[ci + 1], y + rows[ri + 1]
            if cx2 - cx1 > 5 and cy2 - cy1 > 5:
                row_cells.append((cx1, cy1, cx2, cy2))
        if row_cells:
            cells.append(row_cells)
    return cells


def detect_text_blocks(img: np.ndarray, max_blocks: int = 60):
    """선 없는 문서에서 텍스트 블록 영역 감지 (캡처 이미지 대응)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(~gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 3))
    dilated = cv2.dilate(binary, kernel, iterations=2)
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    blocks = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w > 20 and 8 < h < img.shape[0] * 0.5:
            blocks.append((x, y, w, h))
    blocks.sort(key=lambda b: (b[1], b[0]))
    return blocks[:max_blocks]


def detect_chart_elements(img: np.ndarray):
    """그래프 이미지에서 축/막대/선 요소 구분."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=80,
                            minLineLength=img.shape[1] // 4, maxLineGap=10)
    axes, bars = [], []
    if lines is not None:
        for l in np.asarray(lines).reshape(-1, 4):
            x1, y1, x2, y2 = map(int, l)
            if abs(y1 - y2) < 5 or abs(x1 - x2) < 5:
                axes.append([x1, y1, x2, y2])

    # 막대: 채워진 직사각형 컨투어 (침식으로 얇은 축 선과 분리)
    _, binary = cv2.threshold(~gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    binary = cv2.erode(binary, np.ones((5, 5), np.uint8), iterations=1)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        fill = cv2.contourArea(c) / max(w * h, 1)
        if fill > 0.7 and h > w and h > img.shape[0] * 0.1 and w > 8:
            bars.append([int(x), int(y), int(w), int(h)])
    return {"axes": axes[:20], "bars": bars[:40]}


def encode_image_b64(img: np.ndarray) -> str:
    _, buf = cv2.imencode(".png", img)
    return base64.b64encode(buf).decode()


def analyze_document(img: np.ndarray, do_ocr: bool = True) -> dict:
    """문서 이미지 전체 분석: 표 감지 → 셀 분리 → OCR → 오버레이 생성."""
    overlay = img.copy()
    regions, horiz, vert = find_table_regions(img)

    tables = []
    for idx, region in enumerate(regions):
        x, y, w, h = region
        cv2.rectangle(overlay, (x, y), (x + w, y + h), (0, 165, 255), 3)
        cv2.putText(overlay, f"TABLE {idx + 1}", (x, max(y - 8, 14)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)

        cell_grid = extract_cells(img, region, horiz, vert)
        rows_data = []
        for ri, row_cells in enumerate(cell_grid):
            row_text = []
            for ci, (cx1, cy1, cx2, cy2) in enumerate(row_cells):
                cv2.rectangle(overlay, (cx1, cy1), (cx2, cy2), (80, 255, 80), 1)
                text = ""
                if do_ocr and ocr_available():
                    pad = 5  # 격자선 픽셀 제거
                    cell_img = img[max(cy1 + pad, 0):cy2 - pad, max(cx1 + pad, 0):cx2 - pad]
                    if cell_img.size > 0:
                        # 첫 열/첫 행은 라벨(문자), 나머지는 숫자 우선으로 인식
                        text = ocr_text(cell_img, numeric_hint=(ci > 0 and ri > 0))
                        if not text and ci > 0:
                            text = ocr_text(cell_img)
                row_text.append(text)
            rows_data.append(row_text)
        tables.append({
            "id": idx + 1,
            "bbox": [int(x), int(y), int(w), int(h)],
            "n_rows": len(cell_grid),
            "n_cols": max((len(r) for r in cell_grid), default=0),
            "data": rows_data,
        })

    text_blocks = detect_text_blocks(img)
    for (x, y, w, h) in text_blocks:
        inside_table = any(rx <= x and ry <= y and x + w <= rx + rw and y + h <= ry + rh
                           for rx, ry, rw, rh in regions)
        if not inside_table:
            cv2.rectangle(overlay, (x, y), (x + w, y + h), (255, 200, 0), 1)

    return {
        "ocr_enabled": bool(do_ocr and ocr_available()),
        "n_tables": len(tables),
        "n_text_blocks": len(text_blocks),
        "tables": tables,
        "overlay_png_b64": encode_image_b64(overlay),
    }
