"""Daily Paper Digest 核心管線單元測試。"""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.fetchers.crossref import _parse_crossref_item
from src.fetchers.europe_pmc import _parse_epmc_item
from src.fetchers.openalex import _parse_openalex_item, reconstruct_abstract
from src.fetchers.pubmed import _parse_pubmed_xml
from src.filter import (
    deduplicate_articles,
    filter_and_rank_articles,
    load_seen_articles,
    save_seen_articles,
)
from src.models import Article, clean_text, normalize_doi
from src.renderer import build_subject, render_html_email, render_plain_text_email


class TestModelsAndParsers(unittest.TestCase):
    def test_clean_text_and_normalize_doi(self) -> None:
        raw = "<jats:p>Excessive &amp; problematic <i>social media</i> use.</jats:p>"
        self.assertEqual(clean_text(raw), "Excessive & problematic social media use.")
        self.assertEqual(normalize_doi("https://doi.org/10.2196/12345 "), "10.2196/12345")
        self.assertEqual(normalize_doi("DOI:10.1000/XYZ"), "10.1000/xyz")

    def test_openalex_reconstruct_abstract(self) -> None:
        inverted = {
            "Public": [0],
            "health": [1, 4],
            "improves": [2],
            "community": [3],
            "outcomes.": [5],
        }
        self.assertEqual(
            reconstruct_abstract(inverted),
            "Public health improves community health outcomes.",
        )

    def test_parse_crossref_item(self) -> None:
        item = {
            "title": ["Social Media Use and Mental Health"],
            "DOI": "10.2196/55555",
            "container-title": ["JMIR Mental Health"],
            "ISSN": ["2368-7959"],
            "published-online": {"date-parts": [[2026, 12, 9]]},
            "author": [
                {"given": "Rafael", "family": "Pérez-Araluce"},
                {"given": "Javier", "family": "Quintero"},
            ],
            "abstract": "<jats:p>A growing public health concern.</jats:p>",
        }
        article = _parse_crossref_item(item)
        self.assertIsNotNone(article)
        assert article is not None
        self.assertEqual(article.published_date, "2026-12-09")
        self.assertEqual(article.journal, "JMIR Mental Health")
        self.assertEqual(article.doi, "10.2196/55555")
        self.assertEqual(article.abstract, "A growing public health concern.")

    def test_parse_pubmed_xml(self) -> None:
        xml_sample = """<?xml version="1.0" ?>
        <PubmedArticleSet>
          <PubmedArticle>
            <MedlineCitation>
              <PMID>39999999</PMID>
              <Article>
                <Journal>
                  <ISSN>2468-2667</ISSN>
                  <JournalIssue>
                    <PubDate><Year>2026</Year><Month>Dec</Month><Day>10</Day></PubDate>
                  </JournalIssue>
                  <Title>The Lancet Public Health</Title>
                </Journal>
                <ArticleTitle>Vaccine Hesitancy Trends in Urban Adults.</ArticleTitle>
                <Abstract>
                  <AbstractText Label="BACKGROUND">Public health surveillance data.</AbstractText>
                  <AbstractText Label="METHODS">Cohort study.</AbstractText>
                </Abstract>
                <AuthorList>
                  <Author><LastName>Chen</LastName><ForeName>Wei-Ting</ForeName></Author>
                </AuthorList>
              </Article>
            </MedlineCitation>
            <PubmedData>
              <ArticleIdList>
                <ArticleId IdType="doi">10.1016/S2468-2667(26)00001-X</ArticleId>
              </ArticleIdList>
            </PubmedData>
          </PubmedArticle>
        </PubmedArticleSet>
        """
        articles = _parse_pubmed_xml(xml_sample)
        self.assertEqual(len(articles), 1)
        art = articles[0]
        self.assertEqual(art.source, "PubMed")
        self.assertEqual(art.published_date, "2026-12-10")
        self.assertIn("BACKGROUND: Public health surveillance data.", art.abstract)
        self.assertEqual(art.authors, ["Wei-Ting Chen"])

    def test_parse_epmc_and_openalex_items(self) -> None:
        epmc_article = _parse_epmc_item(
            {
                "title": "Environmental Health Preprint",
                "doi": "10.1101/2026.12.09.123456",
                "firstPublicationDate": "2026-12-09",
                "source": "PPR",
                "authorString": "Lin A, Wang B.",
                "abstractText": "Air quality and epidemiology analysis.",
            }
        )
        self.assertIsNotNone(epmc_article)
        assert epmc_article is not None
        self.assertEqual(epmc_article.source, "Europe PMC")
        self.assertEqual(epmc_article.authors, ["Lin A", "Wang B"])

        oa_article = _parse_openalex_item(
            {
                "display_name": "Health Policy Reform",
                "doi": "https://doi.org/10.1000/oa1",
                "publication_date": "2026-12-10",
                "primary_location": {
                    "landing_page_url": "https://example.org/oa1",
                    "source": {"display_name": "BMJ Global Health", "issn_l": "2059-7908"},
                },
                "authorships": [{"author": {"display_name": "Alex Rivera"}}],
                "abstract_inverted_index": {"Policy": [0], "matters.": [1]},
            }
        )
        self.assertIsNotNone(oa_article)
        assert oa_article is not None
        self.assertEqual(oa_article.abstract, "Policy matters.")
        self.assertEqual(oa_article.journal, "BMJ Global Health")


class TestFilterDedupAndRenderer(unittest.TestCase):
    def test_cross_source_dedup_prefers_richer_abstract(self) -> None:
        a1 = Article(
            title="Social Media Use and Mental Health",
            url="https://doi.org/10.2196/55555",
            published_date="2026-12-09",
            source="CrossRef",
            journal="JMIR Mental Health",
            doi="10.2196/55555",
            authors=["Alice"],
            abstract="",
        )
        a2 = Article(
            title="Social Media Use and Mental Health",
            url="https://pubmed.ncbi.nlm.nih.gov/123/",
            published_date="2026-12-09",
            source="PubMed",
            journal="JMIR Mental Health",
            doi="10.2196/55555",
            authors=["Alice", "Bob"],
            abstract="Detailed abstract about social media and mental health.",
        )
        merged = deduplicate_articles([a1, a2])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].source, "PubMed")
        self.assertEqual(len(merged[0].authors), 2)
        self.assertIn("Detailed abstract", merged[0].abstract)

    def test_filter_and_seen_persistence(self) -> None:
        config = {
            "general": {"max_articles": 10},
            "target_journals": [{"name": "JMIR Mental Health", "issn": "2368-7959"}],
            "topics": ["public health", "mental health"],
            "filter_mode": "or",
            "exclude_keywords": ["erratum"],
        }
        since = date(2026, 12, 8)
        today = date(2026, 12, 10)

        articles = [
            Article(
                title="Social Media and Mental Health",
                url="https://doi.org/10.1/a",
                published_date="2026-12-09",
                source="CrossRef",
                journal="JMIR Mental Health",
                doi="10.1/a",
                abstract="Important mental health study.",
            ),
            Article(
                title="Erratum: Social Media and Mental Health",
                url="https://doi.org/10.1/b",
                published_date="2026-12-09",
                source="CrossRef",
                journal="JMIR Mental Health",
                doi="10.1/b",
            ),
            Article(
                title="Old Public Health Paper",
                url="https://doi.org/10.1/c",
                published_date="2026-11-01",
                source="PubMed",
                doi="10.1/c",
            ),
            Article(
                title="Already Seen Article",
                url="https://doi.org/10.1/seen",
                published_date="2026-12-10",
                source="OpenAlex",
                doi="10.1/seen",
                abstract="Public health topic.",
            ),
        ]

        seen = {"doi:10.1/seen": "2026-12-09", "doi:10.1/ancient": "2025-01-01"}
        result = filter_and_rank_articles(articles, config, since, seen)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].doi, "10.1/a")

        with tempfile.TemporaryDirectory() as tmpdir:
            seen_file = Path(tmpdir) / "seen.json"
            updated = save_seen_articles(seen_file, seen, result, today, retention_days=90)
            self.assertIn("doi:10.1/a", updated)
            self.assertIn("doi:10.1/seen", updated)
            self.assertNotIn("doi:10.1/ancient", updated)
            reloaded = load_seen_articles(seen_file)
            self.assertEqual(reloaded, updated)

    def test_renderer_subject_and_html(self) -> None:
        today = date(2026, 12, 10)
        subject = build_subject(today, 6, 2)
        self.assertEqual(
            subject,
            "[Daily Paper Digest 2026-12-10] 6 New Matching Articles (Last 2 Days)",
        )

        article = Article(
            title="Social Media Use & Mental Health",
            url="https://doi.org/10.2196/12345",
            published_date="2026-12-09",
            source="CrossRef",
            journal="JMIR Mental Health",
            doi="10.2196/12345",
            authors=["Rafael Pérez-Araluce", "Javier Quintero"],
            abstract="Excessive social media use is a public health concern.",
        )
        html_out = render_html_email([article], today)
        plain_out = render_plain_text_email([article], today)

        self.assertIn("Daily Latest Journal Articles (2026-12-10)", html_out)
        self.assertIn("#1 &middot; Published: 2026-12-09 &middot; Source: CrossRef", html_out)
        self.assertIn("Social Media Use &amp; Mental Health", html_out)
        self.assertIn("JMIR Mental Health", html_out)
        self.assertIn("Rafael Pérez-Araluce, Javier Quintero", html_out)
        self.assertIn("Excessive social media use is a public health concern.", plain_out)


if __name__ == "__main__":
    unittest.main()
