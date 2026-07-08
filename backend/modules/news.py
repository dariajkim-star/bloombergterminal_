"""뉴스 헤드라인 — Google News RSS (무료, 키 불필요).

트레이딩 데스크식 '헤드라인 한 줄' 피드. 카테고리 프리셋 + 자유 검색.
"""
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import requests

CATEGORY_QUERIES = {
    "macro": "연준 OR 금리인상 OR 금리인하 OR CPI OR 고용지표 OR FOMC",
    "korea": "코스피 OR 삼성전자 OR 한국은행 OR 원달러",
    "oil": "유가 OR WTI OR OPEC OR 원유",
    "ma": "인수합병 OR M&A OR 상장 OR IPO",
    "geo": "지정학 OR 전쟁 OR 제재 OR 무역분쟁",
    "credit": "신용등급 OR 회사채 OR 국채금리 OR 스프레드",
}

_cache: dict = {}


def fetch_headlines(query: str, limit: int = 30, lang: str = "ko") -> dict:
    key = f"news:{query}:{lang}"
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < 120:
        return entry[1]

    if lang == "ko":
        url = "https://news.google.com/rss/search"
        params = {"q": query, "hl": "ko", "gl": "KR", "ceid": "KR:ko"}
    else:
        url = "https://news.google.com/rss/search"
        params = {"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"}

    r = requests.get(url, params=params, timeout=15,
                     headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    root = ET.fromstring(r.content)

    items = []
    for item in root.findall(".//item")[:limit]:
        title = item.findtext("title") or ""
        # "헤드라인 - 언론사" 형식 분리
        source = item.findtext("source") or ""
        if source and title.endswith(" - " + source):
            title = title[: -(len(source) + 3)]
        pub = item.findtext("pubDate") or ""
        age_min = None
        try:
            dt = parsedate_to_datetime(pub)
            age_min = int((time.time() - dt.timestamp()) / 60)
        except Exception:
            pass
        items.append({
            "title": title.strip(),
            "source": source,
            "link": item.findtext("link") or "",
            "published": pub,
            "age_min": age_min,
        })
    items.sort(key=lambda x: x["age_min"] if x["age_min"] is not None else 1e9)
    result = {"query": query, "n": len(items), "items": items,
              "source": "Google News RSS"}
    _cache[key] = (time.time(), result)
    return result


def category_headlines(category: str, limit: int = 30) -> dict:
    q = CATEGORY_QUERIES.get(category)
    if not q:
        raise KeyError(f"지원 카테고리: {', '.join(CATEGORY_QUERIES)}")
    out = fetch_headlines(q, limit)
    out["category"] = category
    return out
