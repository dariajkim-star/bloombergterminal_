"""채권·금리 분석 — FRED 공개 CSV (키 불필요) 기반.

- 미국 국채 수익률 곡선 (당일 / 1개월 전 / 1년 전 비교)
- 신용 스프레드: IG/BBB/HY OAS 시계열 (CDS 대용 지표)
- 한국 10년물 (OECD 월간)
"""
import io
import time

import pandas as pd
import requests

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"

# 만기(년) → FRED 시리즈
CURVE_SERIES = {
    0.083: "DGS1MO", 0.25: "DGS3MO", 0.5: "DGS6MO",
    1: "DGS1", 2: "DGS2", 3: "DGS3", 5: "DGS5",
    7: "DGS7", 10: "DGS10", 20: "DGS20", 30: "DGS30",
}
CREDIT_SERIES = {
    "IG_OAS": "BAMLC0A0CM",       # 투자등급 전체
    "BBB_OAS": "BAMLC0A4CBBB",    # BBB
    "HY_OAS": "BAMLH0A0HYM2",     # 하이일드
}
KR_10Y = "IRLTLT01KRM156N"  # 한국 장기금리 (월간, OECD)

_cache: dict = {}


def _fred(ids: list[str], ttl: int = 3600) -> pd.DataFrame:
    key = "fred:" + ",".join(ids)
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < ttl:
        return entry[1]
    r = requests.get(FRED_CSV, params={"id": ",".join(ids)}, timeout=20)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text), parse_dates=["observation_date"])
    df = df.set_index("observation_date")
    df = df.apply(pd.to_numeric, errors="coerce")
    _cache[key] = (time.time(), df)
    return df


def _row_asof(df: pd.DataFrame, when: pd.Timestamp) -> pd.Series | None:
    sub = df.loc[:when].dropna(how="all")
    return sub.iloc[-1] if not sub.empty else None


def get_yield_curve() -> dict:
    """미국 국채 커브: 최신 / 1개월 전 / 1년 전 + 2s10s 스프레드."""
    df = _fred(list(CURVE_SERIES.values()))
    latest_date = df.dropna(how="all").index[-1]
    snapshots = {
        "latest": _row_asof(df, latest_date),
        "1m_ago": _row_asof(df, latest_date - pd.DateOffset(months=1)),
        "1y_ago": _row_asof(df, latest_date - pd.DateOffset(years=1)),
    }
    curves = {}
    for name, row in snapshots.items():
        if row is None:
            continue
        curves[name] = {
            "date": str(row.name.date()),
            "points": [
                {"maturity_yr": m, "yield_pct": round(float(row[s]), 2)}
                for m, s in CURVE_SERIES.items()
                if pd.notna(row.get(s))
            ],
        }
    latest = snapshots["latest"]
    spread_2s10s = None
    if latest is not None and pd.notna(latest.get("DGS2")) and pd.notna(latest.get("DGS10")):
        spread_2s10s = round((float(latest["DGS10"]) - float(latest["DGS2"])) * 100, 1)

    # 한국 10년 (월간이라 별도)
    kr = None
    try:
        kdf = _fred([KR_10Y])
        krow = kdf.dropna().iloc[-1]
        kr = {"date": str(krow.name.date()), "yield_pct": round(float(krow[KR_10Y]), 2)}
    except Exception:
        pass

    return {
        "curves": curves,
        "spread_2s10s_bp": spread_2s10s,
        "curve_shape": (
            "역전 (침체 시그널 주의)" if spread_2s10s is not None and spread_2s10s < 0
            else "정상 (우상향)" if spread_2s10s is not None and spread_2s10s > 20
            else "평탄"
        ),
        "kr_10y": kr,
        "source": "FRED (미 재무부 CMT)",
    }


def get_credit_spreads(days: int = 365) -> dict:
    """신용 스프레드 시계열 + 최신값. CDS 스프레드의 무료 대용 지표."""
    df = _fred(list(CREDIT_SERIES.values()))
    df = df.dropna(how="all").tail(days)
    latest = df.iloc[-1]
    m1 = _row_asof(df, df.index[-1] - pd.DateOffset(months=1))

    summary = []
    for label, sid in CREDIT_SERIES.items():
        cur = latest.get(sid)
        prev = m1.get(sid) if m1 is not None else None
        summary.append({
            "name": label,
            "oas_pct": round(float(cur), 2) if pd.notna(cur) else None,
            "oas_bp": round(float(cur) * 100) if pd.notna(cur) else None,
            "chg_1m_bp": round((float(cur) - float(prev)) * 100, 1)
            if pd.notna(cur) and prev is not None and pd.notna(prev) else None,
        })

    # 주 단위로 다운샘플해 차트 payload 축소
    weekly = df.resample("W").last().dropna(how="all")
    series = {
        label: [
            {"date": str(idx.date()), "bp": round(float(v) * 100)}
            for idx, v in weekly[sid].dropna().items()
        ]
        for label, sid in CREDIT_SERIES.items()
    }
    return {
        "asof": str(df.index[-1].date()),
        "summary": summary,
        "series": series,
        "note": "OAS(옵션조정스프레드)는 CDS 스프레드의 무료 대용 지표. BBB 발행금리 ≈ 동만기 국채 + BBB OAS",
        "source": "FRED (ICE BofA)",
    }


def issuance_estimate(rating: str = "BBB", maturity_yr: int = 5) -> dict:
    """간이 발행금리 추정: 국채 커브 보간 + 등급 OAS."""
    curve = get_yield_curve()["curves"]["latest"]["points"]
    xs = [p["maturity_yr"] for p in curve]
    ys = [p["yield_pct"] for p in curve]
    # 선형 보간
    base = None
    for i in range(len(xs) - 1):
        if xs[i] <= maturity_yr <= xs[i + 1]:
            w = (maturity_yr - xs[i]) / (xs[i + 1] - xs[i])
            base = ys[i] + w * (ys[i + 1] - ys[i])
            break
    if base is None:
        base = ys[-1]

    spreads = {s["name"]: s["oas_pct"] for s in get_credit_spreads()["summary"]}
    rating_map = {"IG": "IG_OAS", "BBB": "BBB_OAS", "HY": "HY_OAS"}
    sid = rating_map.get(rating.upper(), "BBB_OAS")
    oas = spreads.get(sid) or 0
    return {
        "rating": rating.upper(),
        "maturity_yr": maturity_yr,
        "treasury_base_pct": round(base, 2),
        "credit_spread_pct": oas,
        "est_coupon_pct": round(base + oas, 2),
        "note": "미국 시장 기준 간이 추정 — 실제 발행금리는 수요·조건에 따라 상이",
    }
