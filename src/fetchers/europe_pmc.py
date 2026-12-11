"""Europe PMC REST API 文獻抓取器（涵蓋期刊與開放取用預印本）。"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

import requests

from src.models import Article

logger = logging.getLogger(__name__)

EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
REQUEST_TIMEOUT = 25


def _parse_epmc_item(item: dict[str, Any]) -> Article | None:
    """將單筆 Europe PMC 記錄轉換為 Article。"""
    title = (item.get("title") or "").strip()
    if not title:
        return None

    doi = (item.get("doi") or "").strip()
    pmid = (item.get("pmid") or "").strip()
    pmcid = (item.get("pmcid") or "").strip()
    source_code = (item.get("source") or "MED").strip()
    item_id = (item.get("id") or "").strip()

    if doi:
        url = f"https://doi.org/{doi}"
    elif pmcid:
        url = f"https://europepmc.org/article/PMC/{pmcid}"
    elif pmid:
        url = f"https://europepmc.org/article/MED/{pmid}"
    elif item_id:
        url = f"https://europepmc.org/article/{source_code}/{item_id}"
    else:
        url = ""

    published_date = (
        item.get("firstPublicationDate")
        or item.get("electronicPublicationDate")
        or ""
    ).strip()

    journal_info = item.get("journalInfo") or {}
    journal_obj = journal_info.get("journal") or {}
    journal = (
        journal_obj.get("title")
        or item.get("journalTitle")
        or item.get("bookOrReportDetails", {}).get("publisher", "")
        or ("Preprint" if source_code == "PPR" else "")
    )
    issn = (journal_obj.get("issn") or journal_obj.get("essn") or "").strip()

    author_str = (item.get("authorString") or "").strip().rstrip(".")
    authors = [a.strip() for a in author_str.split(",") if a.strip()] if author_str else []

    return Article(
        title=title,
        url=url,
        published_date=published_date,
        source="Europe PMC",
        journal=journal,
        issn=issn,
        doi=doi,
        authors=authors,
        abstract=item.get("abstractText", ""),
    )


def fetch_europe_pmc(
    target_journals: list[dict[str, str]],
    topics: list[str],
    since_date: date,
    page_size: int = 50,
) -> list[Article]:
    """從 Europe PMC 查詢目標期刊與主題關鍵字之近期文獻。"""
    journal_clauses = [
        f'JOURNAL:"{j["name"]}"' for j in target_journals if j.get("name")
    ]
    topic_clauses = [f'("{t}")' for t in topics if t]

    all_clauses = journal_clauses + topic_clauses
    if not all_clauses:
        return []

    today_str = date.today().isoformat()
    since_str = since_date.isoformat()
    query = f"({' OR '.join(all_clauses)}) AND FIRST_PDATE:[{since_str} TO {today_str}]"

    params = {
        "query": query,
        "format": "json",
        "resultType": "core",
        "pageSize": page_size,
        "sort": "P_PDATE_D desc",
    }

    try:
        resp = requests.get(EUROPE_PMC_URL, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        results = resp.json().get("resultList", {}).get("result", [])
    except Exception as exc:
        logger.warning("Europe PMC 查詢失敗：%s", exc)
        return []

    articles: list[Article] = []
    for item in results:
        article = _parse_epmc_item(item)
        if article:
            articles.append(article)

    logger.info("Europe PMC 共抓取 %d 筆原始結果", len(articles))
    return articles
