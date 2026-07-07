"""데모용 샘플 이미지 생성기.

실제 IR PDF/위성사진 없이도 4개 모듈을 즉시 시연할 수 있도록
합성 이미지를 생성한다. `python samples/generate_samples.py`
"""
import json
import random
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).parent
random.seed(42)
np.random.seed(42)

COMPANIES = {
    "alpha_semicon": {"revenue": (12450, 13820), "ebitda": (3210, 3890), "capex": (2100, 2450), "guidance": (14000, 14500)},
    "beta_chem": {"revenue": (8730, 8390), "ebitda": (1540, 1310), "capex": (890, 920), "guidance": (8800, 8500)},
    "gamma_shipping": {"revenue": (5620, 6480), "ebitda": (2280, 2870), "capex": (450, 510), "guidance": (6200, 6900)},
    "delta_retail": {"revenue": (21300, 22100), "ebitda": (1870, 1790), "capex": (640, 700), "guidance": (22500, 22800)},
    "epsilon_energy": {"revenue": (15900, 17250), "ebitda": (4420, 5110), "capex": (3300, 3600), "guidance": (16800, 18000)},
}


def make_ir_table(name: str, metrics: dict):
    """기업 IR 요약 표 이미지 (격자선 있는 표)."""
    W, H = 1000, 560
    img = np.full((H, W, 3), 255, np.uint8)
    title = name.replace("_", " ").upper() + "  |  Q2 2026 EARNINGS SUMMARY"
    cv2.putText(img, title, (40, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (30, 30, 30), 2)
    cv2.putText(img, "(KRW bn, consolidated)", (40, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (110, 110, 110), 1)

    x0, y0, x1 = 40, 130, 960
    rows = ["Metric", "Revenue", "EBITDA", "CAPEX", "Guidance"]
    row_h = 70
    y1 = y0 + row_h * len(rows)
    cols = [x0, 400, 680, x1]

    for i in range(len(rows) + 1):
        cv2.line(img, (x0, y0 + i * row_h), (x1, y0 + i * row_h), (60, 60, 60), 2)
    for cx in cols:
        cv2.line(img, (cx, y0), (cx, y1), (60, 60, 60), 2)

    headers = ["Metric", "Q1 2026", "Q2 2026"]
    for ci, htxt in enumerate(headers):
        cv2.putText(img, htxt, (cols[ci] + 20, y0 + 45),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)

    for ri, metric in enumerate(rows[1:], start=1):
        q1, q2 = metrics[metric.lower()]
        vals = [metric, f"{q1:,}", f"{q2:,}"]
        for ci, v in enumerate(vals):
            cv2.putText(img, v, (cols[ci] + 20, y0 + ri * row_h + 45),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)

    cv2.imwrite(str(OUT / f"ir_{name}.png"), img)


def make_consensus():
    cons = {}
    for name, m in COMPANIES.items():
        disp = name.replace("_", " ").title()
        cons[disp] = {k: round(v[1] * random.uniform(0.94, 1.06)) for k, v in m.items()}
    (OUT / "consensus.json").write_text(json.dumps(cons, indent=2), encoding="utf-8")


def make_satellite_tanks():
    """원유 저장탱크 위성사진 모사 이미지."""
    W, H = 900, 700
    img = np.full((H, W, 3), 0, np.uint8)
    img[:] = (75, 85, 90)  # 흙바닥 톤
    noise = np.random.randint(-12, 12, (H, W, 3), dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    tanks = [(160, 160, 90, 0.85), (420, 170, 95, 0.55), (690, 160, 85, 0.25),
             (170, 430, 85, 0.70), (450, 460, 100, 0.40), (720, 440, 90, 0.90)]
    for cx, cy, r, fill in tanks:
        cv2.circle(img, (cx, cy), r, (185, 185, 190), -1)   # 탱크 지붕
        cv2.circle(img, (cx, cy), r, (60, 60, 65), 4)       # 외벽 림
        # floating roof 그림자: fill 낮을수록 그림자 큼
        shadow_frac = (1 - fill) * 0.42
        if shadow_frac > 0.02:
            shadow_r = int(r * 0.9)
            axis_b = max(int(shadow_r * shadow_frac * 2.2), 3)
            cv2.ellipse(img, (cx, cy - shadow_r + axis_b), (shadow_r - 6, axis_b),
                        0, 180, 360, (35, 35, 38), -1)
    cv2.imwrite(str(OUT / "sat_oil_tanks.png"), img)


def make_parking_lot():
    """주차장 위성사진 모사 이미지."""
    W, H = 900, 620
    img = np.full((H, W, 3), (105, 105, 108), np.uint8)  # 아스팔트
    noise = np.random.randint(-8, 8, (H, W, 3), dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    # 주차 라인
    n_cars = 0
    for row_y in range(60, H - 80, 110):
        cv2.line(img, (30, row_y - 10), (W - 30, row_y - 10), (200, 200, 200), 2)
        for slot_x in range(50, W - 80, 62):
            cv2.line(img, (slot_x - 8, row_y - 10), (slot_x - 8, row_y + 80), (200, 200, 200), 1)
            if random.random() < 0.62:  # 점유율 ~62%
                color = random.choice([(40, 40, 45), (220, 220, 225), (30, 60, 160),
                                       (150, 45, 40), (90, 90, 95)])
                cv2.rectangle(img, (slot_x, row_y), (slot_x + 42, row_y + 68), color, -1)
                cv2.rectangle(img, (slot_x + 6, row_y + 12), (slot_x + 36, row_y + 30),
                              tuple(min(c + 40, 255) for c in color), -1)
                n_cars += 1
    cv2.imwrite(str(OUT / "sat_parking_lot.png"), img)
    return n_cars


def make_contract_scan():
    """서명/도장/체크박스가 있는 계약서 스캔본 (기울기 포함)."""
    W, H = 900, 1200
    img = np.full((H, W, 3), 250, np.uint8)

    cv2.putText(img, "SHARE PURCHASE AGREEMENT", (150, 90),
                cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    for i, y in enumerate(range(160, 620, 34)):
        w_line = random.randint(600, 780)
        cv2.line(img, (80, y), (80 + w_line, y), (120, 120, 120), 2)

    # 체크박스 2개 (하나 체크, 하나 미체크)
    cv2.rectangle(img, (80, 680), (110, 710), (30, 30, 30), 2)
    cv2.line(img, (85, 695), (95, 705), (30, 30, 30), 3)
    cv2.line(img, (95, 705), (108, 683), (30, 30, 30), 3)
    cv2.putText(img, "Board approval obtained", (125, 705),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (40, 40, 40), 1)
    cv2.rectangle(img, (80, 730), (110, 760), (30, 30, 30), 2)
    cv2.putText(img, "Regulatory filing completed", (125, 755),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (40, 40, 40), 1)

    # 서명: 필기체 스트로크 (베지어 곡선 모사)
    cv2.putText(img, "Seller:", (80, 980), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (30, 30, 30), 2)
    pts = []
    x = 200
    for _ in range(60):
        x += random.randint(2, 7)
        y = 965 + int(24 * np.sin(x / 9.0)) + random.randint(-6, 6)
        pts.append((x, y))
    for p1, p2 in zip(pts, pts[1:]):
        cv2.line(img, p1, p2, (25, 25, 90), 3)
    cv2.line(img, (200, 1000), (560, 1000), (100, 100, 100), 2)

    # 도장: 빨간 원형
    cv2.circle(img, (700, 970), 52, (45, 45, 200), 5)
    cv2.putText(img, "SEAL", (668, 980), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (45, 45, 200), 2)

    # 스캔 기울기 적용 (2.5도)
    m = cv2.getRotationMatrix2D((W / 2, H / 2), 2.5, 1.0)
    img = cv2.warpAffine(img, m, (W, H), borderValue=(235, 235, 235))
    cv2.imwrite(str(OUT / "dd_contract_scan.png"), img)

    # 서명 없는 버전 (누락 케이스)
    img2 = np.full((H, W, 3), 250, np.uint8)
    cv2.putText(img2, "SUPPLY AGREEMENT (UNSIGNED)", (150, 90),
                cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    for y in range(160, 900, 34):
        w_line = random.randint(600, 780)
        cv2.line(img2, (80, y), (80 + w_line, y), (120, 120, 120), 2)
    cv2.putText(img2, "Seller:", (80, 1020), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (30, 30, 30), 2)
    cv2.line(img2, (200, 1040), (560, 1040), (100, 100, 100), 2)
    cv2.imwrite(str(OUT / "dd_contract_unsigned.png"), img2)


def make_pitchbook_slide():
    """차트/표/로고가 있는 피치북 슬라이드."""
    W, H = 1600, 900
    img = np.full((H, W, 3), 255, np.uint8)
    cv2.rectangle(img, (0, 0), (W, 70), (90, 45, 20), -1)
    cv2.putText(img, "Project Neptune - Transaction Overview", (40, 48),
                cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 2)
    # 로고 (우상단, 헤더 바 아래 여백)
    cv2.rectangle(img, (1440, 90), (1560, 135), (200, 120, 30), -1)
    cv2.putText(img, "IBD", (1465, 122), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

    # 좌측: 막대 차트
    cv2.putText(img, "EBITDA Bridge (KRW bn)", (60, 130),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (40, 40, 40), 2)
    base_y = 640
    cv2.line(img, (60, base_y), (720, base_y), (60, 60, 60), 2)
    cv2.line(img, (60, 160), (60, base_y), (60, 60, 60), 2)
    heights = [180, 260, 230, 320, 410]
    for i, bh in enumerate(heights):
        x = 110 + i * 120
        cv2.rectangle(img, (x, base_y - bh), (x + 70, base_y), (160, 90, 30), -1)

    # 우측: 격자 표
    tx0, ty0, tx1 = 820, 160, 1540
    for i in range(5):
        cv2.line(img, (tx0, ty0 + i * 90), (tx1, ty0 + i * 90), (70, 70, 70), 2)
    for cx in [tx0, 1120, 1330, tx1]:
        cv2.line(img, (cx, ty0), (cx, ty0 + 360), (70, 70, 70), 2)
    labels = [["Item", "FY25", "FY26E"], ["Revenue", "8,730", "9,410"],
              ["EBITDA", "1,540", "1,820"], ["Margin", "17.6%", "19.3%"]]
    for ri, row in enumerate(labels):
        for ci, v in enumerate(row):
            cv2.putText(img, v, ([tx0, 1120, 1330][ci] + 20, ty0 + ri * 90 + 55),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.75, (30, 30, 30), 2)
    cv2.imwrite(str(OUT / "deck_slide_1.png"), img)

    # 중복본 (살짝 압축 열화)
    small = cv2.resize(img, (W // 2, H // 2))
    dup = cv2.resize(small, (W, H))
    cv2.imwrite(str(OUT / "deck_slide_1_copy.png"), dup)

    # 저해상도 슬라이드 (검수 FAIL 케이스)
    low = cv2.resize(img, (960, 540))
    cv2.imwrite(str(OUT / "deck_slide_lowres.png"), low)


if __name__ == "__main__":
    for name, metrics in COMPANIES.items():
        make_ir_table(name, metrics)
    make_consensus()
    make_satellite_tanks()
    n = make_parking_lot()
    make_contract_scan()
    make_pitchbook_slide()
    print(f"samples generated in {OUT} (parking cars: {n})")
