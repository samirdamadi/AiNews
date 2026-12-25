"""XML Sitemap watcher with optional SSR HTML title/datePublished metadata extraction.

Supports Dario Amodei (/(post|essay)/.+ with HTML datePublished), Anthropic (/news|/engineering|/research),
Thinking Machines Lab, Mistral, xAI, and DeepSeek sitemaps.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from lxml import etree as lxml_etree

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.models import FeedItem, SourceConfig
from crawler.text_utils import (
    canonicalize_url,
    clean_summary,
    isoformat_utc,
    make_item_id,
    parse_datetime,
    strip_xml_hazards,
)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def parse_sitemap_xml(xml_bytes: bytes | str) -> tuple[list[dict[str, str]], list[str]]:
    """Parse sitemap.xml into (url_entries, child_sitemap_urls)."""
    text = strip_xml_hazards(xml_bytes).strip()
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        parser = lxml_etree.XMLParser(recover=True, huge_tree=False, resolve_entities=False)
        root = lxml_etree.fromstring(text.encode("utf-8"), parser=parser)
        if root is None:
            raise ValueError("Invalid sitemap XML")

    urls: list[dict[str, str]] = []
    child_sitemaps: list[str] = []

    root_name = _local(root.tag)
    if root_name == "sitemapindex":
        for sm in root:
            if not isinstance(sm.tag, str) or _local(sm.tag) != "sitemap":
                continue
            for ch in sm:
                if isinstance(ch.tag, str) and _local(ch.tag) == "loc" and (ch.text or "").strip():
                    child_sitemaps.append(ch.text.strip())
    else:
        for url_el in root:
            if not isinstance(url_el.tag, str) or _local(url_el.tag) != "url":
                continue
            loc = ""
            lastmod = ""
            for ch in url_el:
                if not isinstance(ch.tag, str):
                    continue
                ln = _local(ch.tag)
                if ln == "loc":
                    loc = (ch.text or "").strip()
                elif ln == "lastmod":
                    lastmod = (ch.text or "").strip()
            if loc:
                urls.append({"loc": loc, "lastmod": lastmod})

    return urls, child_sitemaps


def _extract_date_from_jsonld(obj: Any) -> str:
    if isinstance(obj, dict):
        for k in ("datePublished", "dateCreated", "dateModified", "uploadDate"):
            val = obj.get(k)
            if isinstance(val, str) and val.strip():
                return val.strip()
        for v in obj.values():
            found = _extract_date_from_jsonld(v)
            if found:
                return found
    elif isinstance(obj, list):
        for el in obj:
            found = _extract_date_from_jsonld(el)
            if found:
                return found
    return ""


def extract_html_article_metadata(html_text: str, url: str) -> dict[str, str]:
    """Extract title, datePublished, description, and body preview from an SSR HTML page."""
    soup = BeautifulSoup(html_text, "html.parser")

    # 1. Title
    title = ""
    og_title = soup.find("meta", attrs={"property": "og:title"})
    if og_title and og_title.get("content"):
        title = str(og_title["content"]).strip()
    if not title:
        h1 = soup.find("h1")
        if h1:
            title = re.sub(r"\s+", " ", h1.get_text(" ", strip=True)).strip()
    if not title and soup.title and soup.title.string:
        title = soup.title.string.strip()
    if not title:
        slug = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
        title = slug.replace("-", " ").replace("_", " ").title()

    # 2. Published Date (JSON-LD datePublished -> meta article:published_time -> <time> -> regex)
    pub_raw = ""
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_js = (script.string or script.get_text() or "").strip()
        if not raw_js:
            continue
        try:
            data = json.loads(raw_js)
            pub_raw = _extract_date_from_jsonld(data)
            if pub_raw:
                break
        except json.JSONDecodeError:
            # Handle inline "datePublished":"2026-..." inside malformed/Next.js scripts
            m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', raw_js)
            if m:
                pub_raw = m.group(1).strip()
                break

    if not pub_raw:
        # Also inspect Next.js/inline payload scripts for datePublished
        m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', html_text)
        if m:
            pub_raw = m.group(1).strip()

    if not pub_raw:
        for attr_key, attr_val in (
            ("property", "article:published_time"),
            ("name", "publish-date"),
            ("name", "date"),
            ("name", "DC.date.issued"),
            ("itemprop", "datePublished"),
        ):
            meta = soup.find("meta", attrs={attr_key: attr_val})
            if meta and meta.get("content"):
                pub_raw = str(meta["content"]).strip()
                break

    if not pub_raw:
        time_el = soup.find("time")
        if time_el:
            pub_raw = (time_el.get("datetime") or time_el.get_text(" ", strip=True) or "").strip()

    # 3. Description / Body
    desc = ""
    for attr_key, attr_val in (("property", "og:description"), ("name", "description")):
        meta = soup.find("meta", attrs={attr_key: attr_val})
        if meta and meta.get("content"):
            desc = str(meta["content"]).strip()
            break

    for tag in soup(["script", "style", "noscript", "nav", "footer", "header"]):
        tag.decompose()
    main = soup.find("article") or soup.find("main") or soup.body or soup
    body_text = re.sub(r"\s+", " ", main.get_text(" ", strip=True)).strip()
    summary = clean_summary(desc or body_text, max_chars=360)

    return {
        "title": title,
        "published_raw": pub_raw,
        "summary": summary,
        "body_text": body_text[:8000],
    }


def _slug_to_title(url: str) -> str:
    slug = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    slug = re.sub(r"\.(html|md|htm)$", "", slug, flags=re.I)
    return slug.replace("-", " ").replace("_", " ").strip().title() or url


@register_adapter("sitemap")
class SitemapAdapter(BaseAdapter):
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

        total_latency = resp.latency_ms
        try:
            entries, child_sitemaps = parse_sitemap_xml(resp.content)
        except Exception as exc:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=total_latency,
                error=f"Sitemap XML error: {exc}",
            )

        # Follow up to 5 relevant child sitemaps if sitemapindex (filter BEFORE slicing!)
        child_pat_raw = source.options.get("child_sitemap_regex")
        child_pat = re.compile(child_pat_raw, re.I) if child_pat_raw else None
        matching_children = [u for u in child_sitemaps if not child_pat or child_pat.search(u)]
        for child_url in matching_children[:5]:
            c_resp = ctx.http.get(child_url, use_cache=True, user_agent=source.options.get("user_agent"))
            total_latency += c_resp.latency_ms
            if c_resp.status_code == 200 and not c_resp.error:
                try:
                    c_entries, _ = parse_sitemap_xml(c_resp.content)
                    entries.extend(c_entries)
                except Exception:
                    continue

        path_regex = source.options.get("path_regex")
        excl_regex = source.options.get("exclude_path_regex")
        path_pat = re.compile(path_regex, re.I) if path_regex else None
        excl_pat = re.compile(excl_regex, re.I) if excl_regex else None

        matched: list[dict[str, str]] = []
        seen_locs: set[str] = set()
        for ent in entries:
            loc = ent["loc"]
            if loc in seen_locs:
                continue
            if path_pat and not path_pat.search(loc):
                continue
            if excl_pat and excl_pat.search(loc):
                continue
            seen_locs.add(loc)
            matched.append(ent)

        # Load metadata cache so we only fetch HTML for newly discovered URLs
        snap = ctx.state.load_json_snapshot("sitemap", source.id) or {}
        meta_cache: dict[str, dict[str, Any]] = dict(snap.get("pages") or {})
        is_first_run = not bool(snap)

        # Sort by lastmod descending if available, preserving sitemap order otherwise
        matched.sort(key=lambda e: e.get("lastmod") or "", reverse=True)

        fetch_html = bool(source.options.get("fetch_html_metadata", True))
        max_items = int(source.options.get("max_items", 20))
        max_html_fetches = int(source.options.get("max_html_fetches_per_run", 10))
        only_emit_new = bool(source.options.get("only_emit_new_after_bootstrap", False))

        html_fetches = 0
        items: list[FeedItem] = []

        # Prioritize brand-new URLs first, then recent cached URLs
        new_entries = [e for e in matched if e["loc"] not in meta_cache]
        known_entries = [e for e in matched if e["loc"] in meta_cache]

        candidates = new_entries[:max_items]
        if not only_emit_new or is_first_run:
            candidates.extend(known_entries[: max(0, max_items - len(candidates))])

        for ent in candidates:
            loc = ent["loc"]
            lastmod = ent.get("lastmod", "")
            cached = meta_cache.get(loc)

            if cached is None:
                # If fetch_html is enabled and this sitemap lacks <lastmod>, avoid stamping
                # un-fetched historical URLs with ctx.now_iso as fake "just published" items!
                if fetch_html and not lastmod and html_fetches >= max_html_fetches:
                    continue
                meta: dict[str, str] = {
                    "title": _slug_to_title(loc),
                    "published_raw": lastmod,
                    "summary": f"{source.entity} update: {loc}",
                    "body_text": "",
                }
                if fetch_html and html_fetches < max_html_fetches:
                    h_resp = ctx.http.get(
                        loc,
                        use_cache=False,
                        user_agent=source.options.get("user_agent"),
                        timeout=15,
                    )
                    total_latency += h_resp.latency_ms
                    html_fetches += 1
                    if h_resp.status_code == 200 and not h_resp.error:
                        extracted = extract_html_article_metadata(h_resp.text, loc)
                        meta["title"] = extracted["title"] or meta["title"]
                        meta["published_raw"] = extracted["published_raw"] or lastmod
                        meta["summary"] = extracted["summary"] or meta["summary"]
                        meta["body_text"] = extracted["body_text"]
                meta["discovered_at"] = ctx.now_iso
                meta_cache[loc] = meta
                cached = meta

            dt = parse_datetime(cached.get("published_raw")) or parse_datetime(lastmod)
            pub_iso = isoformat_utc(dt) if dt else (cached.get("discovered_at") or ctx.now_iso)

            # Skip emitting very old items during non-bootstrap when only_emit_new is enabled
            if only_emit_new and not is_first_run and ent not in new_entries:
                continue

            canon = canonicalize_url(loc)
            items.append(
                FeedItem(
                    id=make_item_id(source.id, canon),
                    title=cached.get("title") or _slug_to_title(loc),
                    url=loc,
                    canonical_url=canon,
                    source_id=source.id,
                    source_name=source.name,
                    entity=source.entity,
                    entity_type=source.entity_type,
                    tier=source.tier,
                    lane=source.lane,
                    published_at=pub_iso,
                    discovered_at=cached.get("discovered_at") or ctx.now_iso,
                    summary=cached.get("summary") or "",
                    body_text=cached.get("body_text") or "",
                    raw_metadata={"sitemap_lastmod": lastmod},
                )
            )

        # Record all remaining seen URLs without fetching HTML on bootstrap so future runs only see truly new URLs
        for ent in matched:
            if ent["loc"] not in meta_cache:
                meta_cache[ent["loc"]] = {
                    "title": _slug_to_title(ent["loc"]),
                    "published_raw": ent.get("lastmod", ""),
                    "summary": "",
                    "body_text": "",
                    "discovered_at": ctx.now_iso,
                }

        if not ctx.dry_run:
            ctx.state.save_json_snapshot("sitemap", source.id, {"pages": meta_cache})

        return AdapterResult(
            items=items,
            http_status=200,
            latency_ms=total_latency,
            is_diff_source=only_emit_new,
        )
