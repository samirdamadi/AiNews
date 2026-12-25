"""Layer A Pricing & Deprecation Oracle Adapters (genai-prices v3, OpenRouter, LiteLLM)."""

from __future__ import annotations

import json
from typing import Any

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.models import FeedItem, SourceConfig
from crawler.pricing_diff import (
    diff_genai_prices,
    diff_litellm_prices,
    diff_openrouter_models,
    extract_genai_prices_snapshot,
    extract_litellm_snapshot,
    extract_openrouter_snapshot,
)
from crawler.text_utils import canonicalize_url, make_item_id


def _events_to_items(
    events: list[dict[str, Any]],
    source: SourceConfig,
    now_iso: str,
) -> list[FeedItem]:
    items: list[FeedItem] = []
    for ev in events:
        url = ev["url"]
        mid = ev.get("model_id", "")
        item_id = make_item_id(source.id, ev["key"])
        items.append(
            FeedItem(
                id=item_id,
                title=ev["title"],
                url=url,
                # Unique per model/event so multiple models sharing the same vendor pricing page
                # never collapse in Tier 1 (cross-layer merges on same model+tag still happen via Tier 2!)
                canonical_url=f"{canonicalize_url(url)}#oracle-{item_id}",
                source_id=source.id,
                source_name=source.name,
                entity=ev["entity"],
                entity_type="organization",
                tier="oracle",
                lane="critical",
                published_at=now_iso,
                discovered_at=now_iso,
                summary=ev["summary"],
                body_text="\n".join(h.unified_diff for h in ev["hunks"]),
                tags=list(ev.get("tags") or ["COST_CACHE_BILLING"]),
                model_ids=[mid.lower()] if mid else [],
                diff_hunks=ev["hunks"],
                raw_metadata={
                    "oracle": source.adapter,
                    "diff_kind": "pricing_oracle_diff",
                },
            )
        )
    return items


class _BasePricingOracleAdapter(BaseAdapter):
    max_bytes: int = 15 * 1024 * 1024

    def extract(self, raw_data: Any, rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
        raise NotImplementedError

    def diff(
        self,
        old_snap: dict[str, dict[str, Any]],
        new_snap: dict[str, dict[str, Any]],
        rules: dict[str, Any],
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        resp = ctx.http.get(
            source.url,
            use_cache=True,
            max_bytes=int(source.options.get("max_bytes", self.max_bytes)),
            timeout=int(source.options.get("timeout", 30)),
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

        try:
            raw_json = json.loads(resp.text)
        except json.JSONDecodeError as exc:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=f"JSON decode error: {exc}",
                is_diff_source=True,
            )

        new_snap = self.extract(raw_json, ctx.rules)
        prev_snap = ctx.state.load_json_snapshot("pricing", source.id)
        if not ctx.dry_run:
            ctx.state.save_json_snapshot("pricing", source.id, new_snap)

        if prev_snap is None:
            # First-run bootstrap seed: save baseline cleanly without spamming existing models
            return AdapterResult(
                items=[],
                http_status=200,
                latency_ms=resp.latency_ms,
                is_diff_source=True,
            )

        events = self.diff(prev_snap, new_snap, ctx.rules)
        items = _events_to_items(events, source, ctx.now_iso)
        return AdapterResult(
            items=items,
            http_status=200,
            latency_ms=resp.latency_ms,
            is_diff_source=True,
        )


@register_adapter("genai_prices")
class GenaiPricesAdapter(_BasePricingOracleAdapter):
    max_bytes = 12 * 1024 * 1024

    def extract(self, raw_data: Any, rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return extract_genai_prices_snapshot(raw_data, rules)

    def diff(
        self,
        old_snap: dict[str, dict[str, Any]],
        new_snap: dict[str, dict[str, Any]],
        rules: dict[str, Any],
    ) -> list[dict[str, Any]]:
        return diff_genai_prices(old_snap, new_snap, rules)


@register_adapter("openrouter_models")
class OpenRouterModelsAdapter(_BasePricingOracleAdapter):
    max_bytes = 12 * 1024 * 1024

    def extract(self, raw_data: Any, rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return extract_openrouter_snapshot(raw_data, rules)

    def diff(
        self,
        old_snap: dict[str, dict[str, Any]],
        new_snap: dict[str, dict[str, Any]],
        rules: dict[str, Any],
    ) -> list[dict[str, Any]]:
        return diff_openrouter_models(old_snap, new_snap, rules)


@register_adapter("litellm_prices")
class LiteLLMPricesAdapter(_BasePricingOracleAdapter):
    max_bytes = 25 * 1024 * 1024  # LiteLLM JSON is ~6.5 MB+

    def extract(self, raw_data: Any, rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return extract_litellm_snapshot(raw_data, rules)

    def diff(
        self,
        old_snap: dict[str, dict[str, Any]],
        new_snap: dict[str, dict[str, Any]],
        rules: dict[str, Any],
    ) -> list[dict[str, Any]]:
        return diff_litellm_prices(old_snap, new_snap, rules)
