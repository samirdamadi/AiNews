"""Resilient RSS 2.0 / Atom / RDF feed adapter with Substack audio & paywall hygiene."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import urljoin, urlparse

from lxml import etree as lxml_etree

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.models import FeedItem, SourceConfig
from crawler.text_utils import (
    canonicalize_url,
    clean_summary,
    html_to_text,
    isoformat_utc,
    make_item_id,
    parse_datetime,
    strip_xml_hazards,
)

_CONTENT_NS = "http://purl.org/rss/1.0/modules/content/"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1].lower()
    return tag.lower()


def _parse_xml_root(xml_text: str) -> Any:
    """Parse XML with stdlib ElementTree first, falling back to lxml recover=True."""
    cleaned = xml_text.strip()
    try:
        return ET.fromstring(cleaned)
    except ET.ParseError:
        parser = lxml_etree.XMLParser(recover=True, huge_tree=False, resolve_entities=False)
        root = lxml_etree.fromstring(cleaned.encode("utf-8"), parser=parser)
        if root is None:
            raise ValueError("Unable to parse XML feed")
        return root


def _child_text(el: Any, names: tuple[str, ...]) -> str:
    for child in el:
        if not isinstance(child.tag, str):
            continue
        lname = _local_name(child.tag)
        if lname in names:
            txt = "".join(child.itertext()).strip()
            if txt:
                return txt
    return ""


def _extract_content_encoded(el: Any) -> str:
    for child in el:
        if not isinstance(child.tag, str):
            continue
        tag = child.tag
        if tag == f"{{{_CONTENT_NS}}}encoded" or _local_name(tag) == "encoded":
            txt = "".join(child.itertext()).strip()
            if txt:
                return txt
    return ""


def _extract_atom_link(entry: Any, base_url: str) -> str:
    fallback = ""
    for child in entry:
        if not isinstance(child.tag, str) or _local_name(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        rel = (child.attrib.get("rel") or "alternate").strip().lower()
        if not href:
            href = (child.text or "").strip()
        if not href:
            continue
        resolved = urljoin(base_url, href)
        if rel == "alternate":
            return resolved
        if not fallback and rel != "enclosure":
            fallback = resolved
    return fallback


def _extract_categories(el: Any) -> list[str]:
    cats: list[str] = []
    seen: set[str] = set()
    for child in el:
        if not isinstance(child.tag, str) or _local_name(child.tag) != "category":
            continue
        val = (
            child.attrib.get("term")
            or child.attrib.get("label")
            or "".join(child.itertext())
            or ""
        ).strip()
        if val and val.lower() not in seen:
            seen.add(val.lower())
            cats.append(val)
    return cats


def _has_audio_enclosure(el: Any) -> bool:
    for child in el:
        if not isinstance(child.tag, str):
            continue
        lname = _local_name(child.tag)
        if lname == "enclosure":
            mime = (child.attrib.get("type") or "").lower()
            href = (child.attrib.get("url") or "").lower()
            if mime.startswith("audio/") or href.endswith((".mp3", ".m4a", ".wav", ".ogg")):
                return True
        elif lname == "link" and (child.attrib.get("rel") or "").lower() == "enclosure":
            mime = (child.attrib.get("type") or "").lower()
            if mime.startswith("audio/"):
                return True
    return False


def _detect_paywall(raw_html: str, markers: list[str]) -> bool:
    if not raw_html or not markers:
        return False
    # Check trailing 4000 chars of <content:encoded> where Substack injects paywall CTA
    tail = raw_html[-4000:].lower()
    return any(m.lower() in tail for m in markers)


def _normalize_title_for_audio_match(title: str, audio_suffixes: list[str]) -> str:
    low = title.lower().strip()
    for suf in audio_suffixes:
        low = low.replace(suf.lower(), "")
    low = re.sub(r"[^a-z0-9]+", " ", low).strip()
    return low


def parse_feed_xml(
    xml_bytes: bytes | str,
    source: SourceConfig,
    rules: dict[str, Any],
    now_iso: str,
    base_url: str = "",
) -> list[FeedItem]:
    """Parse RSS 2.0, Atom 1.0, or RDF XML into normalized FeedItems."""
    hygiene = rules.get("hygiene") or {}
    paywall_markers = list(hygiene.get("paywall_markers") or [])
    audio_suffixes = list(hygiene.get("audio_title_suffixes") or [])
    drop_all_audio = bool(source.options.get("drop_audio_enclosures", False))
    max_items = int(source.options.get("max_items", 40))

    cleaned_xml = strip_xml_hazards(xml_bytes)
    root = _parse_xml_root(cleaned_xml)
    root_name = _local_name(root.tag)

    raw_entries: list[dict[str, Any]] = []
    effective_base = base_url or source.url

    if root_name == "feed":
        # Atom feed
        for child in root:
            if not isinstance(child.tag, str) or _local_name(child.tag) != "entry":
                continue
            title = html_to_text(_child_text(child, ("title",)))
            link = _extract_atom_link(child, effective_base)
            guid = _child_text(child, ("id",)) or link
            pub_raw = _child_text(child, ("published", "updated", "issued", "date"))
            content_html = _child_text(child, ("content",))
            summary_html = _child_text(child, ("summary",))
            categories = _extract_categories(child)
            has_audio = _has_audio_enclosure(child)
            raw_entries.append({
                "title": title,
                "url": link,
                "guid": guid,
                "pub_raw": pub_raw,
                "content_html": content_html or summary_html,
                "summary_html": summary_html or content_html,
                "categories": categories,
                "has_audio": has_audio,
            })
    else:
        # RSS 2.0 / RDF
        items_els: list[Any] = []
        channel = None
        for child in root:
            if isinstance(child.tag, str) and _local_name(child.tag) == "channel":
                channel = child
                break
        if channel is not None:
            for child in channel:
                if isinstance(child.tag, str) and _local_name(child.tag) == "item":
                    items_els.append(child)
        # RDF puts <item> as direct children of root
        if not items_els:
            for child in root:
                if isinstance(child.tag, str) and _local_name(child.tag) == "item":
                    items_els.append(child)

        for item_el in items_els:
            title = html_to_text(_child_text(item_el, ("title",)))
            link = _child_text(item_el, ("link",))
            if link:
                link = urljoin(effective_base, link)
            guid = _child_text(item_el, ("guid",)) or link
            pub_raw = _child_text(item_el, ("pubdate", "date", "published", "updated"))
            content_html = _extract_content_encoded(item_el)
            desc_html = _child_text(item_el, ("description", "summary"))
            categories = _extract_categories(item_el)
            has_audio = _has_audio_enclosure(item_el)
            raw_entries.append({
                "title": title,
                "url": link,
                "guid": guid,
                "pub_raw": pub_raw,
                "content_html": content_html or desc_html,
                "summary_html": desc_html or content_html,
                "categories": categories,
                "has_audio": has_audio,
            })

    # Identify non-audio written titles so Substack companion audio episodes are suppressed
    written_norm_titles: set[str] = set()
    for ent in raw_entries:
        if not ent["has_audio"]:
            nt = _normalize_title_for_audio_match(ent["title"], audio_suffixes)
            if nt:
                written_norm_titles.add(nt)

    # Detect feeds whose entries share a base URL (e.g., anchor-based release notes like
    # GCP Gemini `.../release-notes#November_26_2026` or blogs pointing multiple posts at `/en`)
    sliced_entries = raw_entries[:max_items]
    base_canon_counts: dict[str, int] = {}
    for ent in sliced_entries:
        raw_u = ent["url"].strip()
        if raw_u:
            bc = canonicalize_url(raw_u, effective_base)
            base_canon_counts[bc] = base_canon_counts.get(bc, 0) + 1

    items: list[FeedItem] = []
    for ent in sliced_entries:
        title = ent["title"].strip()
        raw_url = ent["url"].strip()
        # Reject unsafe URL schemes (e.g. javascript:, data:)
        if raw_url and urlparse(raw_url).scheme.lower() not in ("http", "https", ""):
            raw_url = ""
        url = raw_url
        base_canon = canonicalize_url(url, effective_base) if url else ""
        frag = urlparse(url).fragment.strip() if url else ""
        shares_base = bool(base_canon and base_canon_counts.get(base_canon, 0) > 1)

        if frag and shares_base:
            canon = f"{base_canon}#{frag}"
            unique_key = canon
        elif shares_base:
            # Distinct posts sharing a landing URL without fragments: differentiate via guid/title
            diff_token = ent["guid"].strip() or f"{ent['pub_raw']}::{title}"
            unique_key = f"{base_canon}::{diff_token}"
            canon = f"{base_canon}#entry-{make_item_id(source.id, unique_key)[:8]}"
        else:
            canon = base_canon
            unique_key = canon or ent["guid"] or title

        dt = parse_datetime(ent["pub_raw"])
        # Preserve invalid/sentinel raw date string so Stage 3 hygiene flags Hugo 0001-01-01 explicitly!
        if dt is not None:
            published_at = isoformat_utc(dt)
        elif ent["pub_raw"]:
            published_at = ent["pub_raw"].strip()
        else:
            published_at = ""

        body_text = html_to_text(ent["content_html"])
        summary = clean_summary(ent["summary_html"] or body_text, max_chars=360)
        is_paywalled = _detect_paywall(ent["content_html"], paywall_markers)

        # Substack audio companion dupe detection
        norm_t = _normalize_title_for_audio_match(title, audio_suffixes)
        title_lower = title.lower()
        looks_like_audio_title = any(s.lower() in title_lower for s in audio_suffixes)
        is_audio_stub = False
        if ent["has_audio"]:
            if drop_all_audio:
                is_audio_stub = True
            elif norm_t and norm_t in written_norm_titles:
                is_audio_stub = True
            elif looks_like_audio_title:
                is_audio_stub = True
            elif not source.options.get("exempt_podcast_penalty", False) and len(body_text) < 400:
                # Short companion audio stub (not a full text essay and not an explicit interview feed)
                is_audio_stub = True

        items.append(
            FeedItem(
                id=make_item_id(source.id, unique_key),
                title=title,
                url=url or source.url,
                canonical_url=canon or canonicalize_url(source.url),
                source_id=source.id,
                source_name=source.name,
                entity=source.entity,
                entity_type=source.entity_type,
                tier=source.tier,
                lane=source.lane,
                published_at=published_at,
                discovered_at=now_iso,
                summary=summary,
                body_text=body_text[:12000],
                categories=ent["categories"],
                is_paywalled=is_paywalled,
                is_audio_stub=is_audio_stub,
                raw_metadata={
                    "has_audio_enclosure": ent["has_audio"],
                    "body_chars": len(body_text),
                },
            )
        )

    return items


@register_adapter("rss")
class RssAdapter(BaseAdapter):
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        is_substack = bool(
            source.options.get("is_substack", False)
            or ".substack.com" in source.url.lower()
        )
        resp = ctx.http.get(
            source.url,
            use_cache=True,
            user_agent=source.options.get("user_agent"),
            is_substack=is_substack,
        )
        if resp.not_modified:
            return AdapterResult(
                http_status=304,
                not_modified=True,
                latency_ms=resp.latency_ms,
            )
        if resp.status_code != 200 or resp.error:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=resp.error or f"HTTP {resp.status_code}",
            )

        try:
            items = parse_feed_xml(
                resp.content,
                source=source,
                rules=ctx.rules,
                now_iso=ctx.now_iso,
                base_url=resp.final_url or source.url,
            )
        except Exception as exc:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=f"XML parse error: {exc}",
            )

        return AdapterResult(
            items=items,
            http_status=resp.status_code,
            latency_ms=resp.latency_ms,
        )
