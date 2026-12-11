"""CrossRef API 文獻抓取器。"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

import requests

from src.models import Article

logger = logging.getLogger(__name__)

CROSSREF_API_URL = "https://api.crossref.org/works"
REQUEST_TIMEOUT = 25


def _extract_date(item: dict[str, Any]) -> str:
    """依序嘗試從 CrossRef 記錄擷取 YYYY-MM-DD 發表日期。"""
    for field_name in ("published-online", "published-print", "published", "issued", "created"):
        date_obj = item.get(field_name) or {}
        parts = date_obj.get("date-parts")
        if parts and isinstance(parts, list) and parts[0]:
            ymd = parts[0]
            try:
                year = int(ymd[0])
                month = int(ymd[1]) if len(ymd) > 1 else 1
                day = int(ymd[2]) if len(ymd) > 2 else 1
                return f"{year:04d}-{month:02d}-{day:02d}"
            except (TypeError, ValueError):
                continue
    return ""


def _parse_crossref_item(item: dict[str, Any]) -> Article | None:
    """將單筆 CrossRef JSON 轉換為 Article。"""
    titles = item.get("title") or []
    title = titles[0] if titles else ""
    if not title:
        return None

    doi = item.get("DOI", "")
    url = item.get("URL") or (f"https://doi.org/{doi}" if doi else "")

    journals = item.get("container-title") or []
    journal = journals[0] if journals else ""

    issns = item.get("ISSN") or []
    issn = issns[0] if issns else ""

    authors: list[str] = []
    for author in item.get("author") or []:
        given = (author.get("given") or "").strip()
        family = (author.get("family") or "").strip()
        full_name = f"{given} {family}".strip() or (author.get("name") or "").strip()
        if full_name:
            authors.append(full_name)

    return Article(
        title=title,
        url=url,
        published_date=_extract_date(item),
        source="CrossRef",
        journal=journal,
        issn=issn,
        doi=doi,
        authors=authors,
        abstract=item.get("abstract", ""),
    )


def fetch_crossref(
    target_journals: list[dict[str, str]],
    topics: list[str],
    since_date: date,
    rows_per_query: int = 25,
    contact_email: str = "",
) -> list[Article]:
    """從 CrossRef API 抓取目標期刊（ISSN）與主題關鍵字的最新論文。"""
    headers = {
        "User-Agent": (
            f"DailyPaperDigest/1.0 (mailto:{contact_email})"
            if contact_email
            else "DailyPaperDigest/1.0"
        )
    }
    since_str = since_date.isoformat()
    articles: list[Article] = []

    # 1. 依目標期刊 ISSN 查詢
    for journal in target_journals:
        issn = (journal.get("issn") or "").strip()
        if not issn:
            continue
        params = {
            "filter": f"issn:{issn},from-pub-date:{since_str},type:journal-article",
            "rows": rows_per_query,
            "sort": "published",
            "order": "desc",
        }
        try:
            resp = requests.get(
                CROSSREF_API_URL, params=params, headers=headers, timeout=REQUEST_TIMEOUT
            )
            resp.raise_for_status()
            items = resp.json().get("message", {}).get("items", [])
            for item in items:
                article = _parse_crossref_item(item)
                if article:
                    articles.append(article)
        except Exception as exc:
            logger.warning("CrossRef 查詢期刊 %s (%s) 失敗：%s", journal.get("name"), issn, exc)

    # 2. 依主題關鍵字查詢（合併部分查詢避免過多請求）
    for topic in topics:
        params = {
            "query.bibliographic": topic,
            "filter": f"from-pub-date:{since_str},type:journal-article",
            "rows": rows_per_query,
            "sort": "published",
            "order": "desc",
        }
        try:
            resp = requests.get(
                CROSSREF_API_URL, params=params, headers=headers, timeout=REQUEST_TIMEOUT
            )
            resp.raise_for_status()
            items = resp.json().get("message", {}).get("items", [])
            for item in items:
                article = _parse_crossref_item(item)
                if article:
                    articles.append(article)
        except Exception as exc:
            logger.warning("CrossRef 查詢主題 '%s' 失敗：%s", topic, exc)

    logger.info("CrossRef 共抓取 %d 筆原始結果", len(articles))
    return articles
