"""PubMed (NCBI E-utilities) 文獻抓取器。"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from datetime import date

import requests

from src.models import Article

logger = logging.getLogger(__name__)

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
REQUEST_TIMEOUT = 25

_MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _parse_month(raw: str | None) -> int:
    if not raw:
        return 1
    raw_clean = raw.strip().lower()
    if raw_clean.isdigit():
        return max(1, min(12, int(raw_clean)))
    return _MONTH_MAP.get(raw_clean[:3], 1)


def _extract_pubmed_date(article_el: ET.Element) -> str:
    """從 PubMed XML 節點擷取發表日期。"""
    # 優先取 ArticleDate (Electronic publication date)
    for path in (
        ".//Article/ArticleDate",
        ".//Journal/JournalIssue/PubDate",
        ".//PubmedData/History/PubMedPubDate[@PubStatus='pubmed']",
    ):
        node = article_el.find(path)
        if node is not None:
            year_text = (node.findtext("Year") or "").strip()
            if year_text.isdigit():
                month = _parse_month(node.findtext("Month"))
                day_text = (node.findtext("Day") or "1").strip()
                day = int(day_text) if day_text.isdigit() else 1
                return f"{int(year_text):04d}-{month:02d}-{day:02d}"
    return ""


def _parse_pubmed_xml(xml_text: str) -> list[Article]:
    """解析 PubMed efetch XML 為 Article 清單。"""
    articles: list[Article] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.warning("解析 PubMed XML 失敗：%s", exc)
        return articles

    for pubmed_article in root.findall(".//PubmedArticle"):
        pmid = (pubmed_article.findtext(".//MedlineCitation/PMID") or "").strip()
        article_node = pubmed_article.find(".//MedlineCitation/Article")
        if article_node is None:
            continue

        title_el = article_node.find("ArticleTitle")
        title = "".join(title_el.itertext()).strip() if title_el is not None else ""
        if not title:
            continue

        journal = (article_node.findtext(".//Journal/Title") or "").strip()
        issn = (article_node.findtext(".//Journal/ISSN") or "").strip()

        # 擷取結構化或一般摘要
        abstract_parts: list[str] = []
        for ab in article_node.findall(".//Abstract/AbstractText"):
            label = (ab.attrib.get("Label") or "").strip()
            text = "".join(ab.itertext()).strip()
            if text:
                abstract_parts.append(f"{label}: {text}" if label else text)
        abstract = " ".join(abstract_parts)

        # 擷取作者
        authors: list[str] = []
        for author in article_node.findall(".//AuthorList/Author"):
            fore = (author.findtext("ForeName") or "").strip()
            last = (author.findtext("LastName") or "").strip()
            collective = (author.findtext("CollectiveName") or "").strip()
            name = f"{fore} {last}".strip() or collective
            if name:
                authors.append(name)

        # 擷取 DOI
        doi = ""
        for aid in pubmed_article.findall(".//PubmedData/ArticleIdList/ArticleId"):
            if aid.attrib.get("IdType") == "doi" and aid.text:
                doi = aid.text.strip()
                break

        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else (f"https://doi.org/{doi}" if doi else "")
        published_date = _extract_pubmed_date(pubmed_article)

        articles.append(
            Article(
                title=title,
                url=url,
                published_date=published_date,
                source="PubMed",
                journal=journal,
                issn=issn,
                doi=doi,
                authors=authors,
                abstract=abstract,
            )
        )

    return articles


def fetch_pubmed(
    target_journals: list[dict[str, str]],
    topics: list[str],
    since_date: date,
    max_results: int = 50,
    contact_email: str = "",
    api_key: str = "",
) -> list[Article]:
    """從 PubMed E-utilities 查詢目標期刊與關鍵字之近期論文。"""
    journal_terms = [
        f'"{j["name"]}"[Journal]' for j in target_journals if j.get("name")
    ]
    topic_terms = [f'"{t}"[Title/Abstract]' for t in topics if t]

    query_parts = journal_terms + topic_terms
    if not query_parts:
        return []

    term = "(" + " OR ".join(query_parts) + ")"
    today_str = date.today().strftime("%Y/%m/%d")
    since_str = since_date.strftime("%Y/%m/%d")

    search_params: dict[str, str | int] = {
        "db": "pubmed",
        "term": term,
        "retmode": "json",
        "retmax": max_results,
        "sort": "pub_date",
        "datetype": "pdat",
        "mindate": since_str,
        "maxdate": today_str,
    }
    if contact_email:
        search_params["email"] = contact_email
    if api_key:
        search_params["api_key"] = api_key

    try:
        resp = requests.get(ESEARCH_URL, params=search_params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        id_list = resp.json().get("esearchresult", {}).get("idlist", [])
    except Exception as exc:
        logger.warning("PubMed esearch 失敗：%s", exc)
        return []

    if not id_list:
        logger.info("PubMed 查無近期文章")
        return []

    fetch_params: dict[str, str] = {
        "db": "pubmed",
        "id": ",".join(id_list),
        "retmode": "xml",
    }
    if contact_email:
        fetch_params["email"] = contact_email
    if api_key:
        fetch_params["api_key"] = api_key

    try:
        fetch_resp = requests.get(EFETCH_URL, params=fetch_params, timeout=REQUEST_TIMEOUT)
        fetch_resp.raise_for_status()
        articles = _parse_pubmed_xml(fetch_resp.text)
    except Exception as exc:
        logger.warning("PubMed efetch 失敗：%s", exc)
        return []

    logger.info("PubMed 共抓取 %d 筆原始結果", len(articles))
    return articles
