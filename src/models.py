"""論文資料模型與文字清理工具。"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field


_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def clean_text(raw: str | None) -> str:
    """移除 HTML/JATS 標籤、解碼 HTML entity 並壓縮多餘空白。"""
    if not raw:
        return ""
    text = html.unescape(raw)
    text = _TAG_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text


def normalize_doi(doi: str | None) -> str:
    """將 DOI 正規化為小寫純識別碼（移除 https://doi.org/ 等前綴）。"""
    if not doi:
        return ""
    cleaned = doi.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
    return cleaned.strip()


def normalize_title(title: str | None) -> str:
    """將論文標題正規化為僅含小寫英數的比對鍵值。"""
    if not title:
        return ""
    return _NON_ALNUM_RE.sub("", clean_text(title).lower())


@dataclass
class Article:
    """標準化後的學術論文資料結構。"""

    title: str
    url: str
    published_date: str  # YYYY-MM-DD
    source: str  # CrossRef / PubMed / Europe PMC / OpenAlex
    journal: str = ""
    issn: str = ""
    doi: str = ""
    authors: list[str] = field(default_factory=list)
    abstract: str = ""

    def __post_init__(self) -> None:
        self.title = clean_text(self.title)
        self.journal = clean_text(self.journal)
        self.abstract = clean_text(self.abstract)
        self.doi = normalize_doi(self.doi)
        self.authors = [clean_text(a) for a in self.authors if clean_text(a)]
        if not self.url and self.doi:
            self.url = f"https://doi.org/{self.doi}"

    @property
    def dedup_key(self) -> str:
        """回傳用於跨來源與跨天去重的唯一鍵值。"""
        if self.doi:
            return f"doi:{self.doi}"
        norm_title = normalize_title(self.title)
        if norm_title:
            return f"title:{norm_title}"
        return f"url:{self.url.strip().lower()}"

    def formatted_authors(self, max_authors: int = 8) -> str:
        """格式化作者字串，超過上限時加上 et al.。"""
        if not self.authors:
            return "Unknown"
        if len(self.authors) <= max_authors:
            return ", ".join(self.authors)
        return ", ".join(self.authors[:max_authors]) + ", et al."

    def truncated_abstract(self, max_chars: int = 650) -> str:
        """依設定長度截斷摘要，保留完整單字。"""
        if not self.abstract:
            return ""
        if max_chars <= 0 or len(self.abstract) <= max_chars:
            return self.abstract
        clipped = self.abstract[:max_chars].rsplit(" ", 1)[0].rstrip(",;:")
        return f"{clipped}..."
