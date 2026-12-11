"""Daily Paper Digest 主程式進入點。"""

from __future__ import annotations

import argparse
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from src.fetchers import (
    fetch_crossref,
    fetch_europe_pmc,
    fetch_openalex,
    fetch_pubmed,
)
from src.filter import (
    filter_and_rank_articles,
    load_seen_articles,
    save_seen_articles,
)
from src.mailer import send_gmail
from src.models import Article
from src.renderer import build_subject, render_html_email, render_plain_text_email

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("daily_digest")


def load_dotenv_file(env_path: Path) -> None:
    """輕量級載入本機 .env 檔（不覆蓋系統既有環境變數）。"""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_config(config_path: Path) -> dict[str, Any]:
    """讀取 YAML 設定檔。"""
    with config_path.open("r", encoding="utf-8") as fp:
        return yaml.safe_load(fp) or {}


def collect_articles(config: dict[str, Any], since_date: datetime.date) -> list[Article]:
    """依設定檔開關，依序從各個學術資料庫抓取近期論文。"""
    sources_cfg = config.get("sources") or {}
    target_journals = config.get("target_journals") or []
    topics = config.get("topics") or []
    contact_email = os.environ.get("CONTACT_EMAIL", "").strip()
    ncbi_api_key = os.environ.get("NCBI_API_KEY", "").strip()

    all_articles: list[Article] = []

    if sources_cfg.get("crossref", {}).get("enabled", True):
        rows = int(sources_cfg["crossref"].get("rows_per_query", 25))
        all_articles.extend(
            fetch_crossref(
                target_journals=target_journals,
                topics=topics,
                since_date=since_date,
                rows_per_query=rows,
                contact_email=contact_email,
            )
        )

    if sources_cfg.get("pubmed", {}).get("enabled", True):
        max_results = int(sources_cfg["pubmed"].get("max_results", 50))
        all_articles.extend(
            fetch_pubmed(
                target_journals=target_journals,
                topics=topics,
                since_date=since_date,
                max_results=max_results,
                contact_email=contact_email,
                api_key=ncbi_api_key,
            )
        )

    if sources_cfg.get("europe_pmc", {}).get("enabled", True):
        page_size = int(sources_cfg["europe_pmc"].get("page_size", 50))
        all_articles.extend(
            fetch_europe_pmc(
                target_journals=target_journals,
                topics=topics,
                since_date=since_date,
                page_size=page_size,
            )
        )

    if sources_cfg.get("openalex", {}).get("enabled", True):
        per_page = int(sources_cfg["openalex"].get("per_page", 50))
        all_articles.extend(
            fetch_openalex(
                target_journals=target_journals,
                topics=topics,
                since_date=since_date,
                per_page=per_page,
                contact_email=contact_email,
            )
        )

    return all_articles


def run(args: argparse.Namespace) -> int:
    project_root = Path(__file__).resolve().parent.parent
    load_dotenv_file(project_root / ".env")

    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = project_root / config_path
    config = load_config(config_path)

    general = config.get("general") or {}
    tz_name = general.get("timezone", "Asia/Taipei")
    today = datetime.now(ZoneInfo(tz_name)).date()
    lookback_days = args.days if args.days is not None else int(general.get("lookback_days", 2))
    since_date = today - timedelta(days=lookback_days)

    logger.info("開始執行 Daily Paper Digest：日期 %s（回溯 %d 天，自 %s 起）", today, lookback_days, since_date)

    seen_path = project_root / "data" / "seen_articles.json"
    seen_articles = load_seen_articles(seen_path)

    raw_articles = collect_articles(config, since_date)
    matched_articles = filter_and_rank_articles(
        raw_articles=raw_articles,
        config=config,
        since_date=since_date,
        seen_articles=seen_articles,
    )

    send_when_empty = bool(general.get("send_when_empty", False))
    if not matched_articles and not send_when_empty:
        logger.info("今日沒有符合條件的新論文，且 send_when_empty=false，略過寄信。")
        return 0

    max_summary_chars = int(general.get("max_summary_chars", 650))
    subject_prefix = str(general.get("subject_prefix", "Daily Paper Digest"))
    subject = build_subject(
        today=today,
        article_count=len(matched_articles),
        lookback_days=lookback_days,
        subject_prefix=subject_prefix,
    )
    html_body = render_html_email(
        articles=matched_articles,
        today=today,
        max_summary_chars=max_summary_chars,
    )
    plain_body = render_plain_text_email(
        articles=matched_articles,
        today=today,
        max_summary_chars=max_summary_chars,
    )

    if args.dry_run:
        output_dir = project_root / "output"
        output_dir.mkdir(parents=True, exist_ok=True)
        preview_path = output_dir / f"digest_{today.isoformat()}.html"
        preview_path.write_text(html_body, encoding="utf-8")
        logger.info("[Dry-Run] 主旨：%s", subject)
        logger.info("[Dry-Run] HTML 預覽已輸出至：%s", preview_path)
    else:
        sender = os.environ.get("GMAIL_ADDRESS", "").strip()
        password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
        recipients_raw = os.environ.get("RECIPIENT_EMAIL", "").strip()
        recipients = [r.strip() for r in recipients_raw.split(",") if r.strip()] if recipients_raw else [sender]

        send_gmail(
            sender_email=sender,
            app_password=password,
            recipients=recipients,
            subject=subject,
            html_body=html_body,
            plain_body=plain_body,
        )

    if not args.no_save and matched_articles:
        retention_days = int(general.get("seen_retention_days", 90))
        save_seen_articles(
            path=seen_path,
            seen=seen_articles,
            new_articles=matched_articles,
            today=today,
            retention_days=retention_days,
        )
        logger.info("已更新去重紀錄檔：%s（新增 %d 筆）", seen_path, len(matched_articles))

    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Daily Paper Digest 每日學術論文追蹤與推播工具")
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="YAML 設定檔路徑（預設：config.yaml）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="僅產出 HTML 預覽檔於 output/，不實際寄出郵件",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="不寫入 data/seen_articles.json（適合重複測試）",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="臨時覆寫回溯天數（預設依 config.yaml）",
    )
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(run(parse_args()))
