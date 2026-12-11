"""OpenAlex API 文獻抓取器（涵蓋開放學術圖譜與預印本）。"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

import requests

from src.models import Article

logger = logging.getLogger(__name__)

OPENALEX_WORKS_URL = "https://api.openalex.org/works"
REQUEST_TIMEOUT = 25


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    """將 OpenAlex 的 abstract_inverted_index 還原為完整摘要字串。"""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    position_word_pairs: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            position_word_pairs.append((pos, word))
    if not position_word_pairs:
        return ""
    position_word_pairs.sort(key=lambda pair: pair[0])
    return " ".join(word for _, word in position_word_pairs)


def _parse_openalex_item(item: dict[str, Any]) -> Article | None:
    """將單筆 OpenAlex Work JSON 轉換為 Article。"""
    title = (item.get("display_name") or item.get("title") or "").strip()
    if not title:
        return None

    doi = (item.get("doi") or "").strip()
    primary_loc = item.get("primary_location") or {}
    source_obj = primary_loc.get("source") or {}

    url = (
        primary_loc.get("landing_page_url")
        or doi
        or item.get("id")
        or ""
    )
    journal = (source_obj.get("display_name") or "").strip()
    issn = (source_obj.get("issn_l") or "").strip()

    authors: list[str] = []
    for authorship in item.get("authorships") or []:
        author_obj = authorship.get("author") or {}
        name = (author_obj.get("display_name") or "").strip()
        if name:
            authors.append(name)

    abstract = reconstruct_abstract(item.get("abstract_inverted_index"))
    published_date = (item.get("publication_date") or "").strip()

    return Article(
        title=title,
        url=url,
        published_date=published_date,
        source="OpenAlex",
        journal=journal,
        issn=issn,
        doi=doi,
        authors=authors,
        abstract=abstract,
    )


def fetch_openalex(
    target_journals: list[dict[str, str]],
    topics: list[str],
    since_date: date,
    per_page: int = 50,
    contact_email: str = "",
) -> list[Article]:
    """從 OpenAlex API 查詢目標期刊（ISSN）與主題關鍵字之近期論文。"""
    since_str = since_date.isoformat()
    base_params: dict[str, str | int] = {
        "per-page": per_page,
        "sort": "publication_date:desc",
    }
    if contact_email:
        base_params["mailto"] = contact_email

    articles: list[Article] = []

    # 1. 依目標期刊 ISSN 批次查詢（用 | 連接多組 ISSN）
    issns = [(j.get("issn") or "").strip() for j in target_journals if j.get("issn")]
    if issns:
        params = {
            **base_params,
            "filter": f"primary_location.source.issn:{'|'.join(issns)},from_publication_date:{since_str}",
        }
        try:
            resp = requests.get(OPENALEX_WORKS_URL, params=params, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            for item in resp.json().get("results", []):
                article = _parse_openalex_item(item)
                if article:
                    articles.append(article)
        except Exception as exc:
            logger.warning("OpenAlex 期刊 ISSN 查詢失敗：%s", exc)

    # 2. 依主題關鍵字查詢
    if topics:
        search_expr = " OR ".join(f'"{t}"' for t in topics[:10])
        params = {
            **base_params,
            "search": search_expr,
            "filter": f"from_publication_date:{since_str}",
        }
        try:
            resp = requests.get(OPENALEX_WORKS_URL, params=params, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            for item in resp.json().get("results", []):
                article = _parse_openalex_item(item)
                if article:
                    articles.append(article)
        except Exception as exc:
            logger.warning("OpenAlex 主題關鍵字查詢失敗：%s", exc)

    logger.info("OpenAlex 共抓取 %d 筆原始結果", len(articles))
    return articles
