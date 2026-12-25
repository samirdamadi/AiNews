"""Structured HTML & Markdown-negotiated changelog extractor (e.g., AWS Bedrock doc history)."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.models import FeedItem, SourceConfig
from crawler.text_utils import (
    canonicalize_url,
    clean_summary,
    isoformat_utc,
    make_item_id,
    parse_datetime,
)

_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def _strip_md_links(text: str) -> tuple[str, str]:
    """Return (plain_text, first_url_or_empty) from a Markdown table cell."""
    first_url = ""
    m = _MD_LINK_RE.search(text)
    if m:
        first_url = m.group(2).strip()
    plain = _MD_LINK_RE.sub(r"\1", text)
    plain = re.sub(r"[*_`]", "", plain)
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain, first_url


def _parse_aws_doc_history_markdown(
    md_text: str,
    source: SourceConfig,
    now_iso: str,
    base_url: str,
    max_items: int = 15,
) -> list[FeedItem]:
    """Parse AWS User Guide document history Markdown table (| Change | Description | Date |)."""
    items: list[FeedItem] = []
    for raw_line in md_text.splitlines():
        line = raw_line.strip()
        if not (line.startswith("|") and line.endswith("|")):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3:
            continue
        # Skip header and separator rows
        if cells[0].lower() == "change" or all(set(c) <= {"-", ":", " "} for c in cells[:3]):
            continue
        change_title, url_1 = _strip_md_links(cells[0])
        description, url_2 = _strip_md_links(cells[1])
        date_text, _ = _strip_md_links(cells[2])
        if not change_title:
            continue

        href = url_1 or url_2
        url = urljoin(base_url, href) if href else base_url
        dt = parse_datetime(date_text)
        pub_iso = isoformat_utc(dt) if dt else now_iso

        unique_key = f"{pub_iso[:10]}::{change_title.lower()[:80]}"
        item_id = make_item_id(source.id, unique_key)
        items.append(
            FeedItem(
                id=item_id,
                title=f"{source.entity}: {change_title}",
                url=url,
                canonical_url=f"{canonicalize_url(url)}#{item_id[:8]}",
                source_id=source.id,
                source_name=source.name,
                entity=source.entity,
                entity_type=source.entity_type,
                tier=source.tier or "cloud",
                lane=source.lane,
                published_at=pub_iso,
                discovered_at=now_iso,
                summary=clean_summary(description or change_title, max_chars=360),
                body_text=f"{change_title}\n{description}",
                tags=["API_SDK"],
            )
        )
        if len(items) >= max_items:
            break
    return items


def parse_aws_doc_history_html(
    text: str,
    source: SourceConfig,
    now_iso: str,
    base_url: str,
    max_items: int = 15,
) -> list[FeedItem]:
    """Parse AWS User Guide document history (supports both HTML <table> and content-negotiated Markdown)."""
    if "<table" not in text.lower() and "| Change |" in text:
        return _parse_aws_doc_history_markdown(text, source, now_iso, base_url, max_items=max_items)

    soup = BeautifulSoup(text, "html.parser")
    table = soup.find("table")
    if not table:
        # Fallback to Markdown table parser even if header capitalization differs
        if "| ---" in text or "|---" in text:
            return _parse_aws_doc_history_markdown(text, source, now_iso, base_url, max_items=max_items)
        return []

    items: list[FeedItem] = []
    rows = table.find_all("tr")
    for row in rows[1:]:
        cells = row.find_all(["td", "th"])
        if len(cells) < 3:
            continue
        change_title = re.sub(r"\s+", " ", cells[0].get_text(" ", strip=True)).strip()
        description = re.sub(r"\s+", " ", cells[1].get_text(" ", strip=True)).strip()
        date_text = re.sub(r"\s+", " ", cells[2].get_text(" ", strip=True)).strip()
        if not change_title:
            continue

        link_el = cells[0].find("a") or cells[1].find("a")
        href = (link_el.get("href") or "").strip() if link_el else ""
        url = urljoin(base_url, href) if href else base_url

        dt = parse_datetime(date_text)
        pub_iso = isoformat_utc(dt) if dt else now_iso

        unique_key = f"{pub_iso[:10]}::{change_title.lower()[:80]}"
        item_id = make_item_id(source.id, unique_key)
        items.append(
            FeedItem(
                id=item_id,
                title=f"{source.entity}: {change_title}",
                url=url,
                canonical_url=f"{canonicalize_url(url)}#{item_id[:8]}",
                source_id=source.id,
                source_name=source.name,
                entity=source.entity,
                entity_type=source.entity_type,
                tier=source.tier or "cloud",
                lane=source.lane,
                published_at=pub_iso,
                discovered_at=now_iso,
                summary=clean_summary(description or change_title, max_chars=360),
                body_text=f"{change_title}\n{description}",
                tags=["API_SDK"],
            )
        )
        if len(items) >= max_items:
            break

    return items


@register_adapter("html_changelog")
class HtmlChangelogAdapter(BaseAdapter):
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        resp = ctx.http.get(
            source.url,
            use_cache=True,
            user_agent=source.options.get("user_agent"),
        )
        if resp.not_modified:
            return AdapterResult(http_status=304, not_modified=True, latency_ms=resp.latency_ms)
        if resp.status_code != 200 or resp.error:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=resp.error or f"HTTP {resp.status_code}",
            )

        parser_kind = str(source.options.get("parser", "aws_doc_history")).lower()
        max_items = int(source.options.get("max_items", 15))
        base_url = resp.final_url or source.url

        if parser_kind == "aws_doc_history":
            items = parse_aws_doc_history_html(resp.text, source, ctx.now_iso, base_url, max_items=max_items)
        else:
            items = []

        return AdapterResult(
            items=items,
            http_status=200,
            latency_ms=resp.latency_ms,
        )
