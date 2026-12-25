"""Hacker News Algolia high-score story adapter (early warning for stealth launches & regressions)."""

from __future__ import annotations

import json
import time
from typing import Any

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.models import FeedItem, SourceConfig
from crawler.text_utils import (
    canonicalize_url,
    isoformat_utc,
    make_item_id,
    parse_datetime,
)


def parse_hn_algolia_hits(
    hits: list[dict[str, Any]],
    source: SourceConfig,
    now_iso: str,
    *,
    min_points: int = 150,
) -> list[FeedItem]:
    items: list[FeedItem] = []
    seen_ids: set[str] = set()

    for hit in hits:
        if not isinstance(hit, dict):
            continue
        oid = str(hit.get("objectID") or "").strip()
        if not oid or oid in seen_ids:
            continue
        seen_ids.add(oid)

        points = int(hit.get("points") or 0)
        if points < min_points:
            continue

        title = str(hit.get("title") or "").strip()
        if not title:
            continue

        hn_discussion_url = f"https://news.ycombinator.com/item?id={oid}"
        ext_url = str(hit.get("url") or "").strip()
        primary_url = ext_url or hn_discussion_url
        dt = parse_datetime(hit.get("created_at") or hit.get("created_at_i"))
        pub_iso = isoformat_utc(dt) if dt else now_iso
        num_comments = int(hit.get("num_comments") or 0)

        items.append(
            FeedItem(
                id=make_item_id(source.id, f"hn::{oid}"),
                title=title,
                url=primary_url,
                canonical_url=canonicalize_url(primary_url),
                source_id=source.id,
                source_name=source.name,
                entity=source.entity,
                entity_type=source.entity_type,
                tier=source.tier,
                lane=source.lane,
                published_at=pub_iso,
                discovered_at=now_iso,
                summary=f"Hacker News ({points} pts, {num_comments} comments) — {hn_discussion_url}",
                body_text=str(hit.get("story_text") or ""),
                raw_metadata={
                    "hn_id": oid,
                    "hn_url": hn_discussion_url,
                    "points": points,
                    "num_comments": num_comments,
                },
            )
        )

    return items


@register_adapter("hn_algolia")
class HnAlgoliaAdapter(BaseAdapter):
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        min_points = int(source.options.get("min_points", 150))
        lookback_days = int(source.options.get("lookback_days", 7))
        hits_per_page = int(source.options.get("hits_per_page", 100))
        now_dt = parse_datetime(ctx.now_iso)
        base_epoch = int(now_dt.timestamp()) if now_dt else int(time.time())
        since_epoch = base_epoch - lookback_days * 86400

        url = (
            source.url
            or f"https://hn.algolia.com/api/v1/search_by_date?tags=story"
               f"&numericFilters=points>{min_points},created_at_i>{since_epoch}"
               f"&hitsPerPage={hits_per_page}"
        )

        resp = ctx.http.get(url, use_cache=False)
        if resp.status_code != 200 or resp.error:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=resp.error or f"HTTP {resp.status_code}",
            )

        try:
            data = json.loads(resp.text)
        except json.JSONDecodeError as exc:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=f"HN Algolia JSON error: {exc}",
            )

        hits = data.get("hits") if isinstance(data, dict) else []
        items = parse_hn_algolia_hits(hits or [], source, ctx.now_iso, min_points=min_points)
        return AdapterResult(items=items, http_status=200, latency_ms=resp.latency_ms)
