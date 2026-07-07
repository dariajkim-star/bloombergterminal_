"""Feature D — Due Diligence 문서 처리 & 서명/도장 검증.

- 기울기(deskew) 감지·보정
- 스캔 품질 지표 (선명도/대비/노이즈)
- 서명(잉크 스트로크) / 도장(빨간 원형) 감지
- 체크박스 상태 판별
- perceptual hash로 중복 문서 감지
"""
import cv2
import numpy as np

from .table_extract import encode_image_b64


def detect_skew_angle(gray: np.ndarray) -> float:
    """Hough 변환으로 텍스트 라인 기울기 추정 (도 단위)."""
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 360, threshold=120,
                            minLineLength=gray.shape[1] // 3, maxLineGap=20)
    if lines is None:
        return 0.0
    angles = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
        angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if abs(angle) < 20:  # 수평 텍스트 라인만
            angles.append(angle)
    return float(np.median(angles)) if angles else 0.0


def deskew(img: np.ndarray, angle: float) -> np.ndarray:
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_REPLICATE)


def quality_metrics(gray: np.ndarray) -> dict:
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast = float(gray.std())
    return {
        "sharpness": round(sharpness, 1),
        "sharpness_ok": sharpness > 100,
        "contrast": round(contrast, 1),
        "contrast_ok": contrast > 40,
    }


def detect_stamps(img: np.ndarray, overlay: np.ndarray) -> list:
    """도장 감지: 빨간색 계열 + 원형/타원형 블롭."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    red1 = cv2.inRange(hsv, (0, 60, 60), (10, 255, 255))
    red2 = cv2.inRange(hsv, (165, 60, 60), (180, 255, 255))
    red = cv2.morphologyEx(red1 | red2, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))

    contours, _ = cv2.findContours(red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    stamps = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < 250:
            continue
        x, y, w, h = cv2.boundingRect(c)
        aspect = w / max(h, 1)
        if 0.5 < aspect < 2.0:
            stamps.append({"bbox": [int(x), int(y), int(w), int(h)],
                           "area": int(area)})
            cv2.rectangle(overlay, (x, y), (x + w, y + h), (0, 0, 255), 3)
            cv2.putText(overlay, "STAMP", (x, max(y - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    return stamps


def detect_signatures(img: np.ndarray, overlay: np.ndarray) -> list:
    """서명 감지: 문서 하단부의 불규칙한 잉크 스트로크 블롭.

    인쇄 텍스트 대비 획이 이어져 있고(큰 connected component),
    경계 상자 대비 픽셀 밀도가 낮은(성긴) 특징을 이용한다.
    """
    h_img = img.shape[0]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(~gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # 하단 40%만 검사 (서명은 통상 문서 말미)
    region_top = int(h_img * 0.6)
    lower = binary[region_top:, :]
    lower = cv2.dilate(lower, np.ones((3, 5), np.uint8), iterations=1)

    contours, _ = cv2.findContours(lower, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    sigs = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        area = cv2.contourArea(c)
        if w < 60 or h < 18 or h > h_img * 0.25:
            continue
        density = area / max(w * h, 1)
        aspect = w / max(h, 1)
        # 서명: 가로로 길고 밀도가 낮은 필기체 스트로크
        if 1.5 < aspect < 12 and 0.05 < density < 0.5:
            gy = y + region_top
            sigs.append({"bbox": [int(x), int(gy), int(w), int(h)],
                         "stroke_density": round(float(density), 3)})
            cv2.rectangle(overlay, (x, gy), (x + w, gy + h), (255, 0, 200), 3)
            cv2.putText(overlay, "SIGNATURE", (x, max(gy - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 200), 2)
    return sigs


def detect_checkboxes(img: np.ndarray, overlay: np.ndarray) -> list:
    """체크박스 감지 및 체크 여부 판별."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    binary = cv2.adaptiveThreshold(~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                   cv2.THRESH_BINARY, 15, -2)
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if not (12 < w < 60 and 12 < h < 60 and 0.75 < w / max(h, 1) < 1.33):
            continue
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.04 * peri, True)
        if len(approx) != 4:
            continue
        inner = binary[y + h // 4: y + 3 * h // 4, x + w // 4: x + 3 * w // 4]
        checked = bool(inner.size > 0 and inner.mean() > 30)
        boxes.append({"bbox": [int(x), int(y), int(w), int(h)], "checked": checked})
    # 중복 제거: 같은 박스의 안/밖 이중 컨투어 중 바깥(큰) 것을 채택
    boxes.sort(key=lambda b: b["bbox"][2] * b["bbox"][3], reverse=True)
    dedup = []
    for b in boxes:
        if not any(abs(b["bbox"][0] - d["bbox"][0]) < 8 and abs(b["bbox"][1] - d["bbox"][1]) < 8
                   for d in dedup):
            dedup.append(b)
    for b in dedup:
        x, y, w, h = b["bbox"]
        color = (0, 220, 0) if b["checked"] else (0, 140, 255)
        cv2.rectangle(overlay, (x, y), (x + w, y + h), color, 2)
        cv2.putText(overlay, "V" if b["checked"] else "X", (x + w + 4, y + h),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    return dedup


def perceptual_hash(img: np.ndarray) -> str:
    """32x32 DCT 기반 pHash — 중복 스캔본 감지용."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)
    dct = cv2.dct(np.float32(small))
    low = dct[:8, :8].flatten()
    median = np.median(low[1:])
    bits = (low > median).astype(int)
    return "".join(map(str, bits))


def hamming_distance(h1: str, h2: str) -> int:
    return sum(a != b for a, b in zip(h1, h2))


def analyze_dd_document(img: np.ndarray) -> dict:
    """DD 문서 종합 분석."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    angle = detect_skew_angle(gray)
    corrected = deskew(img, angle) if abs(angle) > 0.5 else img.copy()

    overlay = corrected.copy()
    stamps = detect_stamps(corrected, overlay)
    signatures = detect_signatures(corrected, overlay)
    checkboxes = detect_checkboxes(corrected, overlay)
    quality = quality_metrics(cv2.cvtColor(corrected, cv2.COLOR_BGR2GRAY))

    issues = []
    if not signatures:
        issues.append("서명 미감지 — 서명 누락 여부 수동 확인 필요")
    if not stamps:
        issues.append("도장 미감지 — 날인 누락 여부 수동 확인 필요")
    unchecked = [b for b in checkboxes if not b["checked"]]
    if unchecked:
        issues.append(f"미체크 체크박스 {len(unchecked)}개 발견")
    if not quality["sharpness_ok"]:
        issues.append("스캔 선명도 부족 — 재스캔 권장")
    if abs(angle) > 0.5:
        issues.append(f"문서 기울기 {angle:.1f}° 감지 → 자동 보정 적용됨")

    return {
        "skew_angle_deg": round(angle, 2),
        "deskew_applied": abs(angle) > 0.5,
        "quality": quality,
        "n_stamps": len(stamps),
        "stamps": stamps,
        "n_signatures": len(signatures),
        "signatures": signatures,
        "n_checkboxes": len(checkboxes),
        "checkboxes": checkboxes,
        "phash": perceptual_hash(img),
        "issues": issues,
        "status": "PASS" if not issues else "REVIEW",
        "overlay_png_b64": encode_image_b64(overlay),
    }
