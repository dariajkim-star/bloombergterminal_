"""실시간 시장 데이터 — Yahoo Finance(yfinance) 기반.

무료 소스라 진짜 실시간(틱)은 아니고 15~20분 지연/일중 데이터.
트레이딩 실무용이 아닌 리서치·모니터링 용도.
"""
import time
from threading import Lock

import numpy as np
import pandas as pd
import yfinance as yf

# 기본 워치리스트: (심볼, 표시명, 자산군)
DEFAULT_WATCHLIST = [
    ("005930.KS", "삼성전자", "EQUITY"),
    ("^KS11", "KOSPI", "INDEX"),
    ("^GSPC", "S&P 500", "INDEX"),
    ("ES=F", "S&P500 선물", "FUTURES"),
    ("^N225", "Nikkei 225", "INDEX"),
    ("KRW=X", "USD/KRW", "FX"),
    ("JPY=X", "USD/JPY", "FX"),
    ("CL=F", "WTI 유가", "COMMODITY"),
    ("GC=F", "금", "COMMODITY"),
    ("^TNX", "美 10Y 금리", "RATES"),
    ("^IRX", "美 13W 금리", "RATES"),
    ("BTC-USD", "비트코인", "CRYPTO"),
]

_cache: dict = {}
_lock = Lock()


def _cached(key: str, ttl: int):
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < ttl:
        return entry[1]
    return None


def _store(key: str, value):
    with _lock:
        _cache[key] = (time.time(), value)
    return value


def get_quotes(symbols: list[str] | None = None) -> dict:
    """복수 심볼 배치 시세: 현재가, 전일대비, 5일 스파크라인."""
    watch = DEFAULT_WATCHLIST if symbols is None else [(s, s, "") for s in symbols]
    syms = [w[0] for w in watch]
    key = "quotes:" + ",".join(sorted(syms))
    if (hit := _cached(key, ttl=60)) is not None:
        return hit

    df = yf.download(syms, period="10d", interval="1d",
                     progress=False, group_by="ticker", threads=True)
    quotes = []
    for sym, label, klass in watch:
        try:
            sub = df[sym] if len(syms) > 1 else df
            closes = sub["Close"].dropna()
            vols = sub["Volume"].dropna()
            if closes.empty:
                raise ValueError("no data")
            last = float(closes.iloc[-1])
            prev = float(closes.iloc[-2]) if len(closes) > 1 else last
            chg = last - prev
            spark = [round(float(v), 4) for v in closes.tail(10)]
            vol = int(vols.iloc[-1]) if not vols.empty else None
            # 거래량 급증: 최근 거래량 / 직전 5일 평균
            vol_surge = None
            if len(vols) > 5:
                avg5 = float(vols.iloc[-6:-1].mean())
                if avg5 > 0:
                    vol_surge = round(float(vols.iloc[-1]) / avg5, 2)
            quotes.append({
                "symbol": sym, "label": label, "class": klass,
                "last": round(last, 4), "prev_close": round(prev, 4),
                "chg": round(chg, 4),
                "chg_pct": round(chg / prev * 100, 2) if prev else 0,
                "volume": vol, "vol_surge": vol_surge,
                "spark": spark,
                "asof": str(closes.index[-1].date()),
            })
        except Exception as e:
            quotes.append({"symbol": sym, "label": label, "class": klass,
                           "error": str(e)[:80]})
    return _store(key, {"quotes": quotes, "delayed": True,
                        "source": "Yahoo Finance (지연 시세)"})


def get_history(symbol: str, period: str = "1y", interval: str = "1d",
                start: str | None = None, end: str | None = None) -> dict:
    """시계열 (차트/BDH용)."""
    key = f"hist:{symbol}:{period}:{interval}:{start}:{end}"
    if (hit := _cached(key, ttl=300)) is not None:
        return hit
    t = yf.Ticker(symbol)
    if start:
        df = t.history(start=start, end=end, interval=interval)
    else:
        df = t.history(period=period, interval=interval)
    if df.empty:
        return {"symbol": symbol, "n": 0, "series": []}
    df = df.reset_index()
    date_col = "Date" if "Date" in df.columns else "Datetime"
    series = [{
        "date": str(row[date_col])[:16],
        "open": round(float(row["Open"]), 4),
        "high": round(float(row["High"]), 4),
        "low": round(float(row["Low"]), 4),
        "close": round(float(row["Close"]), 4),
        "volume": int(row["Volume"]) if not np.isnan(row["Volume"]) else 0,
    } for _, row in df.iterrows()]
    return _store(key, {"symbol": symbol, "n": len(series), "series": series})


# BDP 필드 → yfinance info 키 매핑 (엑셀 연동에서도 공용)
FIELD_MAP = {
    "PX_LAST": "lastPrice",              # fast_info
    "PX_VOLUME": "lastVolume",           # fast_info
    "CUR_MKT_CAP": "marketCap",
    "PE_RATIO": "trailingPE",
    "PE_RATIO_FWD": "forwardPE",
    "PX_TO_BOOK_RATIO": "priceToBook",
    "EV_TO_EBITDA": "enterpriseToEbitda",
    "DVD_YLD": "dividendYield",
    "BETA": "beta",
    "PX_HIGH_52WK": "fiftyTwoWeekHigh",
    "PX_LOW_52WK": "fiftyTwoWeekLow",
    "TARGET_PRICE": "targetMeanPrice",
    "REC_CONSENSUS": "recommendationMean",
    "NAME": "shortName",
    "SECTOR": "sector",
    "INDUSTRY": "industry",
    "TOT_REVENUE": "totalRevenue",
    "EBITDA": "ebitda",
    "TOT_DEBT": "totalDebt",
    "FCF": "freeCashflow",
}
FAST_FIELDS = {"PX_LAST", "PX_VOLUME"}


def get_field(symbol: str, field: str):
    """BDP: 단일 필드 조회."""
    field = field.upper().strip()
    if field not in FIELD_MAP:
        raise KeyError(f"지원하지 않는 필드: {field}. 지원: {', '.join(sorted(FIELD_MAP))}")
    key = f"bdp:{symbol}:{field}"
    if (hit := _cached(key, ttl=120)) is not None:
        return hit
    t = yf.Ticker(symbol)
    if field in FAST_FIELDS:
        fi = t.fast_info
        val = fi.last_price if field == "PX_LAST" else fi.last_volume
    else:
        val = t.info.get(FIELD_MAP[field])
    if isinstance(val, float):
        val = round(val, 4)
    return _store(key, val)


def get_fields_bulk(symbols: list[str], fields: list[str]) -> list[dict]:
    """BQL/comps: 복수 심볼 × 복수 필드."""
    rows = []
    for sym in symbols:
        row = {"ticker": sym}
        try:
            t = yf.Ticker(sym)
            info = None
            for f in fields:
                fu = f.upper().strip()
                if fu not in FIELD_MAP:
                    row[fu] = f"unknown field"
                    continue
                if fu in FAST_FIELDS:
                    fi = t.fast_info
                    v = fi.last_price if fu == "PX_LAST" else fi.last_volume
                else:
                    if info is None:
                        info = t.info
                    v = info.get(FIELD_MAP[fu])
                row[fu] = round(v, 4) if isinstance(v, float) else v
        except Exception as e:
            row["error"] = str(e)[:80]
        rows.append(row)
    return rows
