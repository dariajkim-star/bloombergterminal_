"""기업 분석 — 재무제표, 밸류에이션 멀티플, 컨센서스, 경쟁사 비교.

Yahoo Finance 기반. 한국 종목은 '005930.KS' 형식.
"""
import time

import numpy as np
import yfinance as yf

from .market import get_fields_bulk, get_history

_cache: dict = {}


def _safe(v, digits=2):
    if v is None:
        return None
    if isinstance(v, float):
        if np.isnan(v) or np.isinf(v):
            return None
        return round(v, digits)
    return v


def get_profile(ticker: str) -> dict:
    """기업 개요 + 밸류에이션 + 컨센서스."""
    key = f"profile:{ticker}"
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < 600:
        return entry[1]

    t = yf.Ticker(ticker)
    info = t.info
    if not info or info.get("regularMarketPrice") is None and info.get("currentPrice") is None:
        # 상장폐지/오타 등
        if not info.get("shortName"):
            raise ValueError(f"'{ticker}' 조회 실패 — 심볼 확인 (한국: 005930.KS)")

    price = info.get("currentPrice") or info.get("regularMarketPrice")
    target = info.get("targetMeanPrice")
    upside = None
    if price and target:
        upside = round((target - price) / price * 100, 1)

    rec_map = {1: "Strong Buy", 2: "Buy", 3: "Hold", 4: "Underperform", 5: "Sell"}
    rec_mean = info.get("recommendationMean")
    rec_label = None
    if rec_mean:
        rec_label = rec_map.get(int(round(rec_mean)), "Hold")

    result = {
        "ticker": ticker,
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "currency": info.get("currency"),
        "price": _safe(price),
        "market_cap": info.get("marketCap"),
        "valuation": {
            "per_trailing": _safe(info.get("trailingPE")),
            "per_forward": _safe(info.get("forwardPE")),
            "pbr": _safe(info.get("priceToBook")),
            "ev_ebitda": _safe(info.get("enterpriseToEbitda")),
            "ev_revenue": _safe(info.get("enterpriseToRevenue")),
            "dividend_yield_pct": _safe((info.get("dividendYield") or 0) * 1, 4),
            "beta": _safe(info.get("beta")),
        },
        "range_52w": {
            "high": _safe(info.get("fiftyTwoWeekHigh")),
            "low": _safe(info.get("fiftyTwoWeekLow")),
        },
        "consensus": {
            "target_mean": _safe(target),
            "target_high": _safe(info.get("targetHighPrice")),
            "target_low": _safe(info.get("targetLowPrice")),
            "upside_pct": upside,
            "rec_mean": _safe(rec_mean),
            "rec_label": rec_label,
            "n_analysts": info.get("numberOfAnalystOpinions"),
        },
        "ownership": {
            "insiders_pct": _safe((info.get("heldPercentInsiders") or 0) * 100),
            "institutions_pct": _safe((info.get("heldPercentInstitutions") or 0) * 100),
        },
        "summary": (info.get("longBusinessSummary") or "")[:400],
    }
    _cache[key] = (time.time(), result)
    return result


def get_financials(ticker: str) -> dict:
    """연간/분기 손익 요약 (매출/영업이익/순이익/EBITDA)."""
    key = f"fin:{ticker}"
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < 3600:
        return entry[1]

    t = yf.Ticker(ticker)
    rows_wanted = {
        "Total Revenue": "revenue",
        "Operating Income": "operating_income",
        "Net Income": "net_income",
        "EBITDA": "ebitda",
    }

    def extract(df):
        if df is None or df.empty:
            return []
        cols = list(df.columns)[:5]
        out = []
        for col in cols:
            period = {"period": str(col)[:10]}
            for src, dst in rows_wanted.items():
                try:
                    v = df.loc[src, col]
                    period[dst] = None if v is None or (isinstance(v, float) and np.isnan(v)) else int(v)
                except (KeyError, TypeError):
                    period[dst] = None
            out.append(period)
        return out

    result = {
        "ticker": ticker,
        "annual": extract(t.income_stmt),
        "quarterly": extract(t.quarterly_income_stmt),
    }
    # 성장률(연간 매출 YoY)
    ann = result["annual"]
    for i, p in enumerate(ann):
        nxt = ann[i + 1] if i + 1 < len(ann) else None
        if nxt and p.get("revenue") and nxt.get("revenue"):
            p["revenue_yoy_pct"] = round((p["revenue"] - nxt["revenue"]) / abs(nxt["revenue"]) * 100, 1)
        # 마진
        if p.get("revenue") and p.get("operating_income"):
            p["op_margin_pct"] = round(p["operating_income"] / p["revenue"] * 100, 1)
    _cache[key] = (time.time(), result)
    return result


def get_price_chart(ticker: str, period: str = "1y") -> dict:
    return get_history(ticker, period=period, interval="1d")


COMP_FIELDS = ["NAME", "PX_LAST", "CUR_MKT_CAP", "PE_RATIO", "PE_RATIO_FWD",
               "PX_TO_BOOK_RATIO", "EV_TO_EBITDA", "DVD_YLD", "BETA"]


def get_comps(tickers: list[str]) -> dict:
    """경쟁사 밸류에이션 비교 테이블 + 평균/중앙값."""
    rows = get_fields_bulk(tickers, COMP_FIELDS)
    stats = {}
    for f in ["PE_RATIO", "PE_RATIO_FWD", "PX_TO_BOOK_RATIO", "EV_TO_EBITDA"]:
        vals = [r[f] for r in rows if isinstance(r.get(f), (int, float))]
        if vals:
            stats[f] = {"mean": round(float(np.mean(vals)), 2),
                        "median": round(float(np.median(vals)), 2)}
    return {"n": len(rows), "table": rows, "stats": stats}
