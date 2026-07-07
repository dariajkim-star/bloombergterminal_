"""Feature C — 대체데이터(위성/현장 이미지) 분석.

- 원유 저장탱크: HoughCircles로 탱크 감지 + floating-roof 그림자 비율로 저장량 추정
- 주차장/공장: 차량 후보 블롭 카운팅으로 물동량·출하량 프록시 산출
"""
import cv2
import numpy as np

from .table_extract import encode_image_b64


def analyze_oil_tanks(img: np.ndarray) -> dict:
    """위성 이미지에서 원유 탱크 감지 및 저장량 추정.

    Floating-roof 탱크는 지붕이 유면 높이로 내려가므로, 탱크 내부에 생기는
    초승달 모양 그림자의 면적 비율이 클수록 저장량이 적다.
    """
    overlay = img.copy()
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.medianBlur(gray, 5)

    min_r = max(img.shape[0] // 40, 10)
    max_r = img.shape[0] // 4
    circles = cv2.HoughCircles(
        blurred, cv2.HOUGH_GRADIENT, dp=1.2,
        minDist=min_r * 2, param1=100, param2=55,
        minRadius=min_r, maxRadius=max_r,
    )

    tanks = []
    if circles is not None:
        for (cx, cy, r) in np.round(circles[0]).astype(int):
            mask = np.zeros(gray.shape, np.uint8)
            cv2.circle(mask, (cx, cy), int(r * 0.92), 255, -1)
            tank_pixels = gray[mask == 255]
            if tank_pixels.size == 0:
                continue
            # 탱크 내부에서 어두운(그림자) 픽셀 비율
            shadow_thresh = max(np.median(tank_pixels) * 0.6, 40)
            shadow_ratio = float((tank_pixels < shadow_thresh).mean())
            fill_est = float(np.clip(1.0 - shadow_ratio * 2.5, 0.0, 1.0))

            color = (0, 220, 0) if fill_est > 0.6 else (0, 180, 255) if fill_est > 0.3 else (0, 0, 255)
            cv2.circle(overlay, (cx, cy), r, color, 3)
            cv2.putText(overlay, f"{fill_est * 100:.0f}%", (cx - r // 2, cy),
                        cv2.FONT_HERSHEY_SIMPLEX, max(r / 60, 0.5), color, 2)
            tanks.append({
                "center": [int(cx), int(cy)], "radius": int(r),
                "shadow_ratio": round(shadow_ratio, 3),
                "fill_estimate": round(fill_est, 3),
            })

    avg_fill = float(np.mean([t["fill_estimate"] for t in tanks])) if tanks else 0.0
    return {
        "n_tanks": len(tanks),
        "tanks": tanks,
        "avg_fill_estimate": round(avg_fill, 3),
        "signal": (
            "재고 증가 추세 → 유가 하방 압력 시사" if avg_fill > 0.65
            else "재고 감소 추세 → 유가 상방 압력 시사" if tanks and avg_fill < 0.4
            else "중립 (EIA 주간 재고와 교차 검증 필요)"
        ),
        "overlay_png_b64": encode_image_b64(overlay),
    }


def count_vehicles(img: np.ndarray) -> dict:
    """주차장/공장 야드 이미지에서 차량 후보 카운팅 (리테일 매출·출하량 프록시)."""
    overlay = img.copy()
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # 배경(아스팔트)과 구분되는 블롭 추출
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY_INV, 31, 8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    img_area = img.shape[0] * img.shape[1]
    vehicles = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        area = w * h
        aspect = w / max(h, 1)
        # 차량 후보: 적당한 크기의 가로/세로 직사각형 블롭
        if img_area * 0.0002 < area < img_area * 0.01 and 0.35 < aspect < 3.5:
            fill = cv2.contourArea(c) / max(area, 1)
            if fill > 0.4:
                vehicles.append([int(x), int(y), int(w), int(h)])
                cv2.rectangle(overlay, (x, y), (x + w, y + h), (0, 255, 255), 2)

    n = len(vehicles)
    cv2.putText(overlay, f"VEHICLES: {n}", (12, 34),
                cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)
    return {
        "n_vehicles": n,
        "boxes": vehicles[:200],
        "occupancy_note": "시계열로 축적하면 매장 트래픽/공장 출하량 추정 지표로 활용",
        "overlay_png_b64": encode_image_b64(overlay),
    }
