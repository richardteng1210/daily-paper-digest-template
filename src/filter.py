"""論文過濾、跨來源合併與跨天去重模組。"""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from src.models import Article

logger = logging.getLogger(__name__)


def _norm_issn(issn: str) -> str:
    return issn.replace("-", "").strip().lower()


def load_seen_articles(path: Path) -> dict[str, str]:
    """讀取已推播論文紀錄檔（格式為 {dedup_key: YYYY-MM-DD}）。"""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
    except Exception as exc:
        logger.warning("讀取去重紀錄檔 %s 失敗，將視為空紀錄：%s", path, exc)
    return {}


def save_seen_articles(
    path: Path,
    seen: dict[str, str],
    new_articles: list[Article],
    today: date,
    retention_days: int = 90,
) -> dict[str, str]:
    """將本次寄送的論文加入紀錄檔，並清除超過保留期限的舊紀錄。"""
    cutoff_str = (today - timedelta(days=retention_days)).isoformat()
    updated = {
        key: seen_date
        for key, seen_date in seen.items()
        if seen_date >= cutoff_str
    }
    today_str = today.isoformat()
    for article in new_articles:
        updated[article.dedup_key] = today_str

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(updated, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return updated


def _merge_articles(existing: Article, candidate: Article) -> Article:
    """合併來自不同資料庫的同一篇論文，保留資訊最完整的欄位。"""
    # 優先選擇有較長摘要的版本為主體
    primary, secondary = (
        (candidate, existing)
        if len(candidate.abstract) > len(existing.abstract)
        else (existing, candidate)
    )

    return Article(
        title=primary.title or secondary.title,
        url=primary.url or secondary.url,
        published_date=primary.published_date or secondary.published_date,
        source=primary.source,
        journal=primary.journal or secondary.journal,
        issn=primary.issn or secondary.issn,
        doi=primary.doi or secondary.doi,
        authors=primary.authors if len(primary.authors) >= len(secondary.authors) else secondary.authors,
        abstract=primary.abstract or secondary.abstract,
    )


def deduplicate_articles(articles: list[Article]) -> list[Article]:
    """依 DOI 或正規化標題進行跨來源去重與資訊合併。"""
    merged: dict[str, Article] = {}
    for article in articles:
        key = article.dedup_key
        if key in merged:
            merged[key] = _merge_articles(merged[key], article)
        else:
            merged[key] = article
    return list(merged.values())


def _is_target_journal(
    article: Article,
    target_names: set[str],
    target_issns: set[str],
) -> bool:
    if article.issn and _norm_issn(article.issn) in target_issns:
        return True
    if article.journal and article.journal.lower() in target_names:
        return True
    return False


def _matches_topics(article: Article, lower_topics: list[str]) -> bool:
    if not lower_topics:
        return False
    haystack = f"{article.title} {article.abstract}".lower()
    return any(topic in haystack for topic in lower_topics)


def _is_excluded(article: Article, lower_excludes: list[str]) -> bool:
    if not lower_excludes:
        return False
    lower_title = article.title.lower()
    return any(ex in lower_title for ex in lower_excludes)


def filter_and_rank_articles(
    raw_articles: list[Article],
    config: dict[str, Any],
    since_date: date,
    seen_articles: dict[str, str],
) -> list[Article]:
    """執行日期過濾、排除詞過濾、期刊／主題比對、跨來源與跨天去重，最後排序。"""
    target_journals = config.get("target_journals") or []
    target_names = {
        (j.get("name") or "").strip().lower()
        for j in target_journals
        if j.get("name")
    }
    target_issns = {
        _norm_issn(j["issn"])
        for j in target_journals
        if j.get("issn")
    }

    lower_topics = [t.strip().lower() for t in (config.get("topics") or []) if t.strip()]
    lower_excludes = [
        e.strip().lower() for e in (config.get("exclude_keywords") or []) if e.strip()
    ]
    filter_mode = (config.get("filter_mode") or "or").strip().lower()
    max_articles = int(config.get("general", {}).get("max_articles", 30))

    since_str = since_date.isoformat()

    # 1. 先跨來源合併，確保同一篇論文擁有最完整的摘要與期刊資訊再進行比對
    unique_articles = deduplicate_articles(raw_articles)

    matched: list[tuple[bool, Article]] = []
    for article in unique_articles:
        # 跨天去重：已寄過就略過
        if article.dedup_key in seen_articles:
            continue

        # 排除勘誤、撤稿等非正式研究文章
        if _is_excluded(article, lower_excludes):
            continue

        # 發表日期篩選（若 API 有回傳完整日期則檢查是否在區間內）
        if article.published_date and len(article.published_date) >= 10:
            if article.published_date[:10] < since_str:
                continue

        in_journal = _is_target_journal(article, target_names, target_issns)
        in_topic = _matches_topics(article, lower_topics)

        if filter_mode == "and":
            is_match = in_journal and in_topic
        else:
            # 預設 "or"：若兩者皆未設定則全部納入，否則符合任一條件即可
            if not target_names and not target_issns and not lower_topics:
                is_match = True
            else:
                is_match = in_journal or in_topic

        if is_match:
            matched.append((in_journal, article))

    # 2. 排序：日期由新到舊 -> 目標期刊優先 -> 有摘要優先
    matched.sort(
        key=lambda pair: (
            pair[1].published_date or "0000-00-00",
            1 if pair[0] else 0,
            1 if pair[1].abstract else 0,
        ),
        reverse=True,
    )

    result = [article for _, article in matched[:max_articles]]
    logger.info(
        "過濾與去重完成：原始 %d 筆 -> 合併後 %d 筆 -> 符合且未推播 %d 筆",
        len(raw_articles),
        len(unique_articles),
        len(result),
    )
    return result
