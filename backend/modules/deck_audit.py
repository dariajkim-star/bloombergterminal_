"""Feature D-C — Pitchbook / CIM / Teaser 슬라이드 자동 검수.

- 이미지 해상도/선명도 검사
- 페이지 내 표/차트/로고 영역 감지
- 동일 이미지(요소) 중복 감지 (pHash)
"""
import cv2
import numpy as np

from .dd_docs import hamming_distance, perceptual_hash
from .table_extract import detect_chart_elements, encode_image_b64, find_table_regions


def audit_slide(img: np.ndarray) -> dict:
    """슬라이드 1장 검수: 해상도, 요소 감지, 품질 플래그."""
    overlay = img.copy()
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    resolution_ok = w >= 1280 and h >= 720
    sharpness_ok = sharpness > 60

    # 표 영역
    table_regions, _, _ = find_table_regions(img)
    for (x, y, tw, th) in table_regions:
        cv2.rectangle(overlay, (x, y), (x + tw, y + th), (0, 165, 255), 3)
        cv2.putText(overlay, "TABLE", (x, max(y - 6, 14)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)

    # 차트 요소
    chart = detect_chart_elements(img)
    for (x, y, bw, bh) in chart["bars"]:
        cv2.rectangle(overlay, (x, y), (x + bw, y + bh), (255, 100, 0), 2)

    # 로고 후보: 슬라이드 모서리 부근의 작은 채도 높은 블롭
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    saturated = cv2.inRange(hsv[:, :, 1], 80, 255)
    contours, _ = cv2.findContours(saturated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    logos = []
    corner_margin_x, corner_margin_y = int(w * 0.25), int(h * 0.2)
    for c in contours:
        x, y, cw, ch = cv2.boundingRect(c)
        area = cw * ch
        in_corner = ((x < corner_margin_x or x + cw > w - corner_margin_x)
                     and (y < corner_margin_y or y + ch > h - corner_margin_y))
        if in_corner and 400 < area < w * h * 0.03:
            logos.append([int(x), int(y), int(cw), int(ch)])
            cv2.rectangle(overlay, (x, y), (x + cw, y + ch), (0, 255, 0), 2)
            cv2.putText(overlay, "LOGO?", (x, max(y - 6, 14)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

    issues = []
    if not resolution_ok:
        issues.append(f"해상도 미달 ({w}x{h} < 1280x720) — 인쇄/프로젝터 화질 저하 우려")
    if not sharpness_ok:
        issues.append("이미지 선명도 부족 — 원본 차트 재삽입 권장")

    return {
        "resolution": [int(w), int(h)],
        "resolution_ok": resolution_ok,
        "sharpness": round(sharpness, 1),
        "sharpness_ok": sharpness_ok,
        "n_tables": len(table_regions),
        "n_chart_bars": len(chart["bars"]),
        "n_logo_candidates": len(logos),
        "phash": perceptual_hash(img),
        "issues": issues,
        "status": "PASS" if not issues else "REVIEW",
        "overlay_png_b64": encode_image_b64(overlay),
    }


def find_duplicates(hashes: list[dict], threshold: int = 6) -> list:
    """pHash 해밍 거리 기반 중복 슬라이드/이미지 쌍 찾기."""
    dups = []
    for i in range(len(hashes)):
        for j in range(i + 1, len(hashes)):
            dist = hamming_distance(hashes[i]["phash"], hashes[j]["phash"])
            if dist <= threshold:
                dups.append({
                    "a": hashes[i]["name"], "b": hashes[j]["name"],
                    "hamming": dist,
                    "verdict": "동일본" if dist <= 2 else "유사본(확인 필요)",
                })
    return dups
