"""llms.txt index watcher: detects newly added docs, models & release notes on Day 1."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any
from urllib.parse import urljoin

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.models import FeedItem, SourceConfig
from crawler.text_utils import canonicalize_url, isoformat_utc, make_item_id, now_utc, parse_datetime

_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)(?:\s*[:\-–—]\s*(.+))?")
_BARE_URL_RE = re.compile(r"(https?://\S+)")
_URL_DATE_RE = re.compile(r"(20\d{2}[-/]\d{2}[-/]\d{2})")


def parse_llms_txt(text: str, base_url: str) -> dict[str, dict[str, str]]:
    """Parse Markdown links and bare URLs from an llms.txt index."""
    entries: dict[str, dict[str, str]] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m = _MD_LINK_RE.search(line)
        if m:
            title = m.group(1).strip()
            href = m.group(2).strip()
            desc = (m.group(3) or "").strip()
            resolved = urljoin(base_url, href)
            if resolved.startswith(("http://", "https://")):
                entries[resolved] = {"title": title, "url": resolved, "description": desc}
            continue
        bm = _BARE_URL_RE.search(line)
        if bm:
            resolved = bm.group(1).rstrip(".,;)")
            slug = resolved.rstrip("/").rsplit("/", 1)[-1].replace("-", " ").replace(".md", "")
            entries[resolved] = {"title": slug or resolved, "url": resolved, "description": ""}
    return entries


@register_adapter("llms_index")
class LlmsIndexAdapter(BaseAdapter):
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        resp = ctx.http.get(
            source.url,
            use_cache=True,
            user_agent=source.options.get("user_agent"),
        )
        if resp.not_modified:
            return AdapterResult(
                http_status=304,
                not_modified=True,
                latency_ms=resp.latency_ms,
                is_diff_source=True,
            )
        if resp.status_code != 200 or resp.error:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=resp.error or f"HTTP {resp.status_code}",
                is_diff_source=True,
            )

        base_url = resp.final_url or source.url
        parsed = parse_llms_txt(resp.text, base_url)

        path_regex = source.options.get("path_regex")
        excl_regex = source.options.get("exclude_path_regex")
        path_pat = re.compile(path_regex, re.I) if path_regex else None
        excl_pat = re.compile(excl_regex, re.I) if excl_regex else None

        filtered: dict[str, dict[str, str]] = {}
        for url, meta in parsed.items():
            if path_pat and not path_pat.search(url):
                continue
            if excl_pat and excl_pat.search(url):
                continue
            filtered[url] = meta

        prev_snap = ctx.state.load_json_snapshot("llms_index", source.id)
        if not ctx.dry_run:
            ctx.state.save_json_snapshot("llms_index", source.id, {"urls": filtered})

        ref_now = parse_datetime(ctx.now_iso) or now_utc()
        max_allowed_dt = ref_now + timedelta(days=2)

        def _safe_pub_iso(dt_val: Any) -> str:
            if dt_val is None:
                return ctx.now_iso
            # Clamp future-dated URL typos (e.g. "2027-02-02" published in 2026) so they never pin #1 forever
            if dt_val > max_allowed_dt:
                return ctx.now_iso
            return isoformat_utc(dt_val)

        items: list[FeedItem] = []

        if prev_snap is None:
            # Bootstrap: optionally emit the N most recent dated release notes (e.g., Mistral)
            bootstrap_limit = int(source.options.get("bootstrap_dated_limit", 0))
            if bootstrap_limit > 0:
                dated: list[tuple[str, dict[str, str]]] = []
                for url, meta in filtered.items():
                    dm = _URL_DATE_RE.search(url) or _URL_DATE_RE.search(meta.get("title", ""))
                    if dm:
                        dt = parse_datetime(dm.group(1))
                        if dt:
                            dated.append((_safe_pub_iso(dt), meta))
                dated.sort(key=lambda pair: pair[0], reverse=True)
                for pub_iso, meta in dated[:bootstrap_limit]:
                    url = meta["url"]
                    items.append(
                        FeedItem(
                            id=make_item_id(source.id, canonicalize_url(url)),
                            title=f"{source.entity}: {meta['title']}",
                            url=url,
                            canonical_url=canonicalize_url(url),
                            source_id=source.id,
                            source_name=source.name,
                            entity=source.entity,
                            entity_type=source.entity_type,
                            tier=source.tier or "first_party_doc",
                            lane=source.options.get("bootstrap_lane", "models_labs"),
                            published_at=pub_iso,
                            discovered_at=ctx.now_iso,
                            summary=meta.get("description") or f"Release note indexed in {source.entity} llms.txt",
                            tags=["API_SDK"],
                        )
                    )
            return AdapterResult(
                items=items,
                http_status=200,
                latency_ms=resp.latency_ms,
                is_diff_source=True,
            )

        prev_urls = set((prev_snap.get("urls") or {}).keys())
        new_urls = [u for u in filtered if u not in prev_urls]

        # Guard against sudden bulk URL restructures (>25 new URLs at once -> collapse into 1 summary alert)
        max_individual = int(source.options.get("max_new_alerts_per_run", 15))
        if len(new_urls) > max_individual:
            preview_list = "\n".join(f"+ {filtered[u]['title']}: {u}" for u in new_urls[:12])
            items.append(
                FeedItem(
                    id=make_item_id(source.id, f"bulk::{ctx.now_iso[:13]}::{len(new_urls)}"),
                    title=f"{source.entity} docs index updated (+{len(new_urls)} pages in llms.txt)",
                    url=source.url,
                    canonical_url=canonicalize_url(source.url),
                    source_id=source.id,
                    source_name=source.name,
                    entity=source.entity,
                    entity_type=source.entity_type,
                    tier=source.tier or "first_party_doc",
                    lane="models_labs",
                    published_at=ctx.now_iso,
                    discovered_at=ctx.now_iso,
                    summary=f"{len(new_urls)} new pages detected in {source.entity} llms.txt: "
                            + ", ".join(filtered[u]["title"] for u in new_urls[:5]),
                    body_text=preview_list,
                    tags=["API_SDK"],
                )
            )
        else:
            for url in new_urls:
                meta = filtered[url]
                dm = _URL_DATE_RE.search(url) or _URL_DATE_RE.search(meta.get("title", ""))
                dt = parse_datetime(dm.group(1)) if dm else None
                pub_iso = _safe_pub_iso(dt)
                low = f"{url} {meta['title']} {meta.get('description', '')}".lower()
                is_critical_doc = any(
                    k in low for k in ("pricing", "price", "cache", "deprecat", "migrat", "usage-revision", "rate-limit", "quota")
                )
                lane = "critical" if is_critical_doc else source.lane
                items.append(
                    FeedItem(
                        id=make_item_id(source.id, f"llms::{canonicalize_url(url)}"),
                        title=f"{source.entity} new doc published: {meta['title']}",
                        url=url,
                        canonical_url=canonicalize_url(url),
                        source_id=source.id,
                        source_name=source.name,
                        entity=source.entity,
                        entity_type=source.entity_type,
                        tier=source.tier or "first_party_doc",
                        lane=lane,
                        published_at=pub_iso,
                        discovered_at=ctx.now_iso,
                        summary=meta.get("description") or f"New page added to {source.entity} llms.txt: {url}",
                        tags=["COST_CACHE_BILLING"] if is_critical_doc else ["API_SDK"],
                    )
                )

        return AdapterResult(
            items=items,
            http_status=200,
            latency_ms=resp.latency_ms,
            is_diff_source=True,
        )
