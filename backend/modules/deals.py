"""M&A / IPO / DCM 딜 데이터 — 번들 샘플 데이터셋 기반.

무료 공개 딜 API가 없어(블룸버그/Refinitiv/CapIQ/PitchBook 모두 유료)
교육·데모용 가상 데이터셋을 제공한다. 구조는 실무 리그테이블/컴프스와 동일.
"""
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

_DATA = None


def _load(samples_dir: Path) -> dict:
    global _DATA
    if _DATA is None:
        _DATA = json.loads((samples_dir / "deals.json").read_text(encoding="utf-8"))
    return _DATA


def list_ma(samples_dir: Path, sector: str | None = None,
            country: str | None = None) -> dict:
    """M&A 딜 목록 + 섹터 멀티플 통계 (precedent transactions)."""
    deals = _load(samples_dir)["ma"]
    if sector:
        deals = [d for d in deals if d["sector"].lower() == sector.lower()]
    if country:
        deals = [d for d in deals if d["country"].upper() == country.upper()]

    multiples = [d["ev_ebitda"] for d in deals if d.get("ev_ebitda")
                 and d["status"] != "Withdrawn"]
    stats = {}
    if multiples:
        stats = {
            "n": len(multiples),
            "mean": round(float(np.mean(multiples)), 1),
            "median": round(float(np.median(multiples)), 1),
            "min": round(min(multiples), 1),
            "max": round(max(multiples), 1),
        }
    sectors = sorted({d["sector"] for d in _load(samples_dir)["ma"]})
    return {"n": len(deals), "deals": deals, "ev_ebitda_stats": stats,
            "sectors": sectors, "sample_data": True}


def list_ipo(samples_dir: Path) -> dict:
    ipos = _load(samples_dir)["ipo"]
    returns = [i["first_day_return_pct"] for i in ipos]
    return {
        "n": len(ipos), "ipos": ipos,
        "avg_first_day_return_pct": round(float(np.mean(returns)), 1),
        "sample_data": True,
    }


def list_dcm(samples_dir: Path) -> dict:
    return {"n": len(_load(samples_dir)["dcm"]),
            "issues": _load(samples_dir)["dcm"], "sample_data": True}


def league_table(samples_dir: Path) -> dict:
    """자문사별 리그테이블: M&A 자문 금액/건수 + ECM/DCM 주관."""
    data = _load(samples_dir)

    ma_credit: dict[str, dict] = defaultdict(lambda: {"value_usd_m": 0.0, "n_deals": 0})
    for d in data["ma"]:
        if d["status"] == "Withdrawn":
            continue
        advisors = set(d.get("advisors_buy", []) + d.get("advisors_sell", []))
        for a in advisors:  # full credit 방식
            ma_credit[a]["value_usd_m"] += d["ev_usd_m"]
            ma_credit[a]["n_deals"] += 1

    und_credit: dict[str, dict] = defaultdict(lambda: {"value_usd_m": 0.0, "n_deals": 0})
    for i in data["ipo"]:
        share = i["deal_size_usd_m"] / max(len(i["bookrunners"]), 1)
        for b in i["bookrunners"]:
            und_credit[b]["value_usd_m"] += share
            und_credit[b]["n_deals"] += 1
    for b_ in data["dcm"]:
        share = b_["size_usd_m"] / max(len(b_["bookrunners"]), 1)
        for b in b_["bookrunners"]:
            und_credit[b]["value_usd_m"] += share
            und_credit[b]["n_deals"] += 1

    def to_table(credit):
        rows = [{"advisor": k, "value_usd_m": round(v["value_usd_m"]),
                 "n_deals": v["n_deals"]} for k, v in credit.items()]
        rows.sort(key=lambda r: r["value_usd_m"], reverse=True)
        for i, r in enumerate(rows, 1):
            r["rank"] = i
        return rows

    return {
        "ma_advisory": to_table(ma_credit),
        "underwriting": to_table(und_credit),
        "method": "M&A: full credit(양측 자문 전액) / 인수주관: 균등 배분",
        "sample_data": True,
    }
