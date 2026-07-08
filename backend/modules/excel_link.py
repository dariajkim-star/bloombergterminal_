"""엑셀 연동 — 블룸버그 BDP/BDH/BDS/BQL 스타일 함수를 REST로 재현.

엑셀에서 애드인 없이 WEBSERVICE() 함수로 바로 사용:
  =WEBSERVICE("http://localhost:8600/api/excel/bdp?ticker=AAPL&field=PX_LAST&format=text")
  =NUMBERVALUE(위 수식)

BQL 미니 문법:
  get(px_last, pe_ratio) for('AAPL', 'MSFT', '005930.KS')
"""
import re

import yfinance as yf

from .market import FIELD_MAP, get_field, get_fields_bulk, get_history


def bdp(ticker: str, field: str):
    """단일 값 조회 (Bloomberg Data Point)."""
    return {"ticker": ticker, "field": field.upper(), "value": get_field(ticker, field)}


def bdh(ticker: str, field: str = "PX_LAST", start: str | None = None,
        end: str | None = None, period: str = "1y", interval: str = "1d") -> dict:
    """시계열 조회 (Bloomberg Data History). field는 OHLCV 중 매핑."""
    col = {"PX_LAST": "close", "PX_OPEN": "open", "PX_HIGH": "high",
           "PX_LOW": "low", "PX_VOLUME": "volume"}.get(field.upper(), "close")
    hist = get_history(ticker, period=period, interval=interval, start=start, end=end)
    return {
        "ticker": ticker, "field": field.upper(), "n": hist["n"],
        "rows": [{"date": s["date"], "value": s[col]} for s in hist["series"]],
    }


def bds(ticker: str, item: str) -> dict:
    """멀티행 데이터 조회 (Bloomberg Data Set)."""
    item = item.upper()
    t = yf.Ticker(ticker)
    if item == "FINANCIALS_ANNUAL":
        from .company import get_financials
        return {"ticker": ticker, "item": item, "rows": get_financials(ticker)["annual"]}
    if item == "FINANCIALS_QUARTERLY":
        from .company import get_financials
        return {"ticker": ticker, "item": item, "rows": get_financials(ticker)["quarterly"]}
    if item == "TOP_HOLDERS":
        df = t.institutional_holders
        rows = [] if df is None or df.empty else df.head(10).astype(str).to_dict("records")
        return {"ticker": ticker, "item": item, "rows": rows}
    if item == "DIVIDENDS":
        div = t.dividends.tail(20)
        rows = [{"date": str(d.date()), "dividend": float(v)} for d, v in div.items()]
        return {"ticker": ticker, "item": item, "rows": rows}
    raise KeyError("지원 item: FINANCIALS_ANNUAL, FINANCIALS_QUARTERLY, TOP_HOLDERS, DIVIDENDS")


_BQL_RE = re.compile(
    r"get\s*\(\s*(?P<fields>[^)]+?)\s*\)\s*for\s*\(\s*(?P<tickers>[^)]+?)\s*\)",
    re.IGNORECASE,
)


def bql(query: str) -> dict:
    """BQL 미니 파서: get(<fields>) for(<tickers>)."""
    m = _BQL_RE.search(query)
    if not m:
        raise ValueError(
            "문법: get(px_last, pe_ratio) for('AAPL', 'MSFT') — "
            f"지원 필드: {', '.join(sorted(FIELD_MAP))}"
        )
    fields = [f.strip().strip("'\"").upper() for f in m.group("fields").split(",")]
    tickers = [t.strip().strip("'\"") for t in m.group("tickers").split(",")]
    unknown = [f for f in fields if f not in FIELD_MAP]
    if unknown:
        raise ValueError(f"미지원 필드: {', '.join(unknown)}. "
                         f"지원: {', '.join(sorted(FIELD_MAP))}")
    return {
        "query": query.strip(),
        "fields": fields,
        "tickers": tickers,
        "table": get_fields_bulk(tickers, fields),
    }
