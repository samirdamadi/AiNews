"""RSS 2.0 generator for personal feed.xml and Lane 1 critical.xml."""

from __future__ import annotations

import email.utils
from html import escape
from urllib.parse import urlparse
from xml.sax.saxutils import escape as xml_escape

from crawler.models import FeedItem
from crawler.text_utils import now_utc, parse_datetime, strip_xml_hazards


def _rfc2822(iso_str: str) -> str:
    dt = parse_datetime(iso_str) or now_utc()
    return email.utils.format_datetime(dt)


def _xml_text(val: str) -> str:
    return xml_escape(strip_xml_hazards(val or ""))


def _xml_attr(val: str) -> str:
    return escape(strip_xml_hazards(val or ""), quote=True)


def _safe_url(url: str, fallback: str) -> str:
    cleaned = strip_xml_hazards((url or "").strip())
    if cleaned and urlparse(cleaned).scheme.lower() in ("http", "https"):
        return cleaned
    return fallback


def build_rss_xml(
    items: list[FeedItem],
    *,
    title: str,
    description: str,
    site_url: str,
    feed_url: str,
    max_items: int = 80,
) -> str:
    """Serialize FeedItems to clean RSS 2.0 XML with diff snippets in description."""
    build_date = email.utils.format_datetime(now_utc())
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        f"    <title>{_xml_text(title)}</title>",
        f"    <link>{_xml_text(site_url)}</link>",
        f"    <description>{_xml_text(description)}</description>",
        f"    <lastBuildDate>{build_date}</lastBuildDate>",
        f'    <atom:link href="{_xml_attr(feed_url)}" rel="self" type="application/rss+xml" />',
    ]

    for item in items[:max_items]:
        desc_parts: list[str] = []
        meta_line = f"[{item.lane.upper()}] {item.entity} · Score {item.score}"
        if item.tags:
            meta_line += f" · Tags: {', '.join(item.tags)}"
        desc_parts.append(f"<p><strong>{escape(strip_xml_hazards(meta_line))}</strong></p>")
        if item.summary:
            desc_parts.append(f"<p>{escape(strip_xml_hazards(item.summary))}</p>")
        if item.diff_hunks:
            snippet = "\n\n".join(
                f"--- {h.section} ---\n{h.unified_diff[:1200]}"
                for h in item.diff_hunks[:3]
            )
            desc_parts.append(f"<pre>{escape(strip_xml_hazards(snippet))}</pre>")
        if item.corroborations:
            links_html = ", ".join(
                f'<a href="{_xml_attr(_safe_url(c.url, site_url))}">{escape(strip_xml_hazards(c.source_name))}</a>'
                for c in item.corroborations[:5]
            )
            desc_parts.append(f"<p>Corroborated by: {links_html}</p>")
        if item.analysis_links:
            links_html = ", ".join(
                f'<a href="{_xml_attr(_safe_url(a.url, site_url))}">{escape(strip_xml_hazards(a.entity))}</a>'
                for a in item.analysis_links[:5]
            )
            desc_parts.append(f"<p>Analysis: {links_html}</p>")

        html_desc = strip_xml_hazards("\n".join(desc_parts))
        safe_link = _safe_url(item.url, site_url)

        lines.append("    <item>")
        lines.append(f"      <title>{_xml_text(item.title)}</title>")
        lines.append(f"      <link>{_xml_text(safe_link)}</link>")
        lines.append(f'      <guid isPermaLink="false">{_xml_text(item.id)}</guid>')
        lines.append(f"      <pubDate>{_rfc2822(item.published_at)}</pubDate>")
        lines.append(f"      <category>{_xml_text(item.lane)}</category>")
        lines.append(f"      <category>{_xml_text(item.entity)}</category>")
        for tag in item.tags:
            lines.append(f"      <category>{_xml_text(tag)}</category>")
        lines.append(f"      <description><![CDATA[{html_desc.replace(']]>', ']]]]><![CDATA[>')}]]></description>")
        lines.append("    </item>")

    lines.append("  </channel>")
    lines.append("</rss>")
    return "\n".join(lines) + "\n"
