"""仿截圖風格的 HTML 與純文字郵件渲染模組。"""

from __future__ import annotations

import html
from datetime import date

from src.models import Article


def build_subject(
    today: date,
    article_count: int,
    lookback_days: int,
    subject_prefix: str = "Daily Paper Digest",
) -> str:
    """組合與截圖一致的郵件主旨格式。"""
    day_label = "Day" if lookback_days == 1 else "Days"
    article_label = "Article" if article_count == 1 else "Articles"
    return (
        f"[{subject_prefix} {today.isoformat()}] "
        f"{article_count} New Matching {article_label} (Last {lookback_days} {day_label})"
    )


def render_html_email(
    articles: list[Article],
    today: date,
    max_summary_chars: int = 650,
) -> str:
    """產出支援行動裝置與深色模式的卡片式 HTML 郵件。"""
    today_str = today.isoformat()
    count = len(articles)
    article_word = "article" if count == 1 else "articles"

    cards_html: list[str] = []
    for idx, article in enumerate(articles, start=1):
        pub_date = html.escape(article.published_date or "N/A")
        source = html.escape(article.source)
        title = html.escape(article.title)
        url = html.escape(article.url, quote=True)
        journal = html.escape(article.journal)
        authors = html.escape(article.formatted_authors())
        summary = html.escape(article.truncated_abstract(max_summary_chars))

        journal_suffix = (
            f' <span class="sep">|</span> <span class="journal">{journal}</span>'
            if journal
            else ""
        )
        summary_block = (
            f'<p class="summary"><strong class="label">Summary:</strong> {summary}</p>'
            if summary
            else '<p class="summary muted"><strong class="label">Summary:</strong> No abstract available from source.</p>'
        )

        card = f"""
        <div class="card">
          <div class="meta">#{idx} &middot; Published: {pub_date} &middot; Source: {source}</div>
          <h2 class="title">
            <a href="{url}" target="_blank" rel="noopener noreferrer">{title}</a>{journal_suffix}
          </h2>
          <p class="authors"><strong class="label">Authors:</strong> {authors}</p>
          {summary_block}
        </div>
        """
        cards_html.append(card.strip())

    if not cards_html:
        body_content = """
        <div class="card">
          <p class="summary muted">No new matching articles were found during this period.</p>
        </div>
        """
    else:
        body_content = "\n".join(cards_html)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="color-scheme" content="light dark" />
  <meta name="supported-color-schemes" content="light dark" />
  <title>Daily Latest Journal Articles ({today_str})</title>
  <style>
    :root {{
      color-scheme: light dark;
      supported-color-schemes: light dark;
    }}
    body {{
      margin: 0;
      padding: 0;
      background-color: #f4f5f7;
      color: #18181b;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      line-height: 1.55;
      -webkit-text-size-adjust: 100%;
    }}
    .container {{
      max-width: 680px;
      margin: 0 auto;
      padding: 24px 16px 32px;
    }}
    .header-title {{
      margin: 0 0 8px;
      font-size: 26px;
      font-weight: 700;
      line-height: 1.25;
      color: #111827;
    }}
    .header-subtitle {{
      margin: 0 0 22px;
      font-size: 15px;
      color: #6b7280;
    }}
    .card {{
      background-color: #ffffff;
      border: 1px solid #e5e7eb;
      border-radius: 12px;
      padding: 18px 20px;
      margin-bottom: 16px;
    }}
    .meta {{
      font-size: 13px;
      color: #6b7280;
      margin-bottom: 8px;
    }}
    .title {{
      margin: 0 0 12px;
      font-size: 18px;
      font-weight: 700;
      line-height: 1.38;
      color: #4f46e5;
    }}
    .title a {{
      color: #4f46e5;
      text-decoration: none;
    }}
    .title a:hover {{
      text-decoration: underline;
    }}
    .sep {{
      color: #9ca3af;
      font-weight: 400;
    }}
    .journal {{
      font-style: italic;
      font-weight: 500;
      color: #4b5563;
    }}
    .authors, .summary {{
      margin: 0 0 10px;
      font-size: 14px;
      color: #374151;
    }}
    .summary {{
      margin-bottom: 0;
    }}
    .label {{
      color: #111827;
      font-weight: 700;
    }}
    .muted {{
      color: #6b7280;
    }}
    .footer {{
      margin-top: 24px;
      font-size: 12px;
      color: #9ca3af;
      text-align: center;
    }}
    @media (prefers-color-scheme: dark) {{
      body {{
        background-color: #121212 !important;
        color: #e4e4e7 !important;
      }}
      .header-title {{
        color: #f4f4f5 !important;
      }}
      .header-subtitle {{
        color: #a1a1aa !important;
      }}
      .card {{
        background-color: #1c1c1e !important;
        border-color: #2c2c2e !important;
      }}
      .meta {{
        color: #9ca3af !important;
      }}
      .title, .title a {{
        color: #a5b4fc !important;
      }}
      .journal {{
        color: #d4d4d8 !important;
      }}
      .authors, .summary {{
        color: #d4d4d8 !important;
      }}
      .label {{
        color: #f4f4f5 !important;
      }}
      .muted {{
        color: #a1a1aa !important;
      }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <h1 class="header-title">Daily Latest Journal Articles ({today_str})</h1>
    <p class="header-subtitle">{count} matching {article_word} found across your target journals and topics.</p>
    {body_content}
    <div class="footer">
      Generated automatically by Daily Paper Digest &middot; Sources: CrossRef, PubMed, Europe PMC, OpenAlex
    </div>
  </div>
</body>
</html>
"""


def render_plain_text_email(
    articles: list[Article],
    today: date,
    max_summary_chars: int = 650,
) -> str:
    """產出純文字備援版本，提升郵件相容性。"""
    lines = [
        f"Daily Latest Journal Articles ({today.isoformat()})",
        f"{len(articles)} matching articles found across your target journals and topics.",
        "",
    ]
    for idx, article in enumerate(articles, start=1):
        journal_part = f" | {article.journal}" if article.journal else ""
        lines.extend(
            [
                f"#{idx} · Published: {article.published_date or 'N/A'} · Source: {article.source}",
                f"{article.title}{journal_part}",
                f"URL: {article.url}",
                f"Authors: {article.formatted_authors()}",
                f"Summary: {article.truncated_abstract(max_summary_chars) or 'N/A'}",
                "-" * 60,
            ]
        )
    return "\n".join(lines)
