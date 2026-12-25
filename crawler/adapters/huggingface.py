"""Hugging Face adapters: Open-Weight Orgs (createdAt + quant dedup) & Daily Papers."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from typing import Any
from urllib.parse import quote

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.models import FeedItem, SourceConfig
from crawler.text_utils import (
    canonicalize_url,
    clean_summary,
    isoformat_utc,
    make_item_id,
    now_utc,
    parse_datetime,
)

# Quantization / format suffixes collapsed into canonical model release
_QUANT_SUFFIX_RE = re.compile(
    r"(?:[-_](?:fp8|fp4|nvfp4|bf16|fp16|gguf|awq|gptq|exl2|mlx|int4|int8|"
    r"w4a16|w8a8|bnb[-_]?4bit|bnb[-_]?8bit|4bit|8bit|q4[_k_m]*|q8[_0]*|"
    r"fp8[-_]?dynamic|fp8[-_]?block|quantized|onnx|tflite|coreml))+$",
    re.I,
)


def strip_quant_suffix(repo_name: str) -> tuple[str, str]:
    """Return (canonical_base_name, quant_variant_label_or_empty)."""
    m = _QUANT_SUFFIX_RE.search(repo_name)
    if not m:
        return repo_name, ""
    base = repo_name[: m.start()].rstrip("-_")
    variant = m.group(0).lstrip("-_")
    return (base or repo_name), variant


def parse_hf_org_models(
    models_data: list[dict[str, Any]],
    source: SourceConfig,
    now_iso: str,
    *,
    max_age_days: int = 14,
) -> list[FeedItem]:
    """Filter HF org repos strictly by createdAt within max_age_days & dedup quant variants."""
    now_dt = parse_datetime(now_iso) or now_utc()
    cutoff = now_dt - timedelta(days=max_age_days)

    # Group by canonical base model name (collapsing -FP8/-GGUF/-AWQ/-BF16/-MLX variants)
    groups: dict[str, dict[str, Any]] = {}

    for m in models_data:
        if not isinstance(m, dict):
            continue
        repo_id = str(m.get("id") or m.get("modelId") or "").strip()
        if not repo_id:
            continue
        if m.get("private") or m.get("gated") == "disabled":
            continue

        # CRITICAL: Always use `createdAt`, NEVER `lastModified` (avoids stale-touch trap!)
        created_raw = m.get("createdAt")
        created_dt = parse_datetime(created_raw)
        if created_dt is None or created_dt < cutoff:
            continue

        repo_name = repo_id.split("/", 1)[-1]
        base_name, variant = strip_quant_suffix(repo_name)
        group_key = base_name.lower()

        existing = groups.get(group_key)
        if existing is None:
            groups[group_key] = {
                "base_name": base_name,
                "canonical_repo": repo_id,
                "has_non_quant": variant == "",
                "variants": [variant] if variant else [],
                "created_dt": created_dt,
                "pipeline_tag": str(m.get("pipeline_tag") or ""),
                "likes": int(m.get("likes") or 0),
                "downloads": int(m.get("downloads") or 0),
                "tags": list(m.get("tags") or []),
            }
        else:
            if variant and variant not in existing["variants"]:
                existing["variants"].append(variant)
            # Prefer non-quant base repo as canonical URL when present
            if variant == "" and not existing["has_non_quant"]:
                existing["canonical_repo"] = repo_id
                existing["has_non_quant"] = True
            if created_dt > existing["created_dt"]:
                existing["created_dt"] = created_dt
            existing["likes"] = max(existing["likes"], int(m.get("likes") or 0))
            existing["downloads"] = max(existing["downloads"], int(m.get("downloads") or 0))

    items: list[FeedItem] = []
    for g in sorted(groups.values(), key=lambda x: x["created_dt"], reverse=True):
        repo_id = g["canonical_repo"]
        url = f"https://huggingface.co/{repo_id}"
        variants_str = f" (+{', '.join(sorted(g['variants']))})" if g["variants"] else ""
        ptag = f" [{g['pipeline_tag']}]" if g["pipeline_tag"] else ""
        title = f"{source.entity} open-weight release: {g['base_name']}{variants_str}"
        summary = (
            f"New Hugging Face model repo `{repo_id}`{ptag}"
            + (f" with quant variants: {', '.join(sorted(g['variants']))}." if g["variants"] else ".")
            + (f" ({g['likes']} likes)" if g["likes"] else "")
        )

        items.append(
            FeedItem(
                id=make_item_id(source.id, f"hf::{g['base_name'].lower()}"),
                title=title,
                url=url,
                canonical_url=canonicalize_url(url),
                source_id=source.id,
                source_name=source.name,
                entity=source.entity,
                entity_type=source.entity_type,
                tier=source.tier or "official_lab",
                lane=source.lane,
                published_at=isoformat_utc(g["created_dt"]),
                discovered_at=now_iso,
                summary=summary,
                body_text=summary,
                tags=["OPEN_WEIGHTS", "NEW_MODEL"],
                raw_metadata={
                    "hf_repo": repo_id,
                    "quant_variants": sorted(g["variants"]),
                    "pipeline_tag": g["pipeline_tag"],
                    "likes": g["likes"],
                },
            )
        )

    return items


@register_adapter("hf_org")
class HuggingFaceOrgAdapter(BaseAdapter):
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        org = str(source.options.get("org") or "").strip()
        limit = int(source.options.get("limit", 30))
        max_age_days = int(source.options.get("max_age_days", 14))
        url = (
            source.url
            or f"https://huggingface.co/api/models?author={quote(org)}&sort=createdAt&direction=-1&limit={limit}"
        )

        resp = ctx.http.get(url, use_cache=True)
        if resp.not_modified:
            return AdapterResult(http_status=304, not_modified=True, latency_ms=resp.latency_ms)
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
                error=f"HF API JSON error: {exc}",
            )

        if not isinstance(data, list):
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error="Unexpected HF API payload (expected list)",
            )

        items = parse_hf_org_models(data, source, ctx.now_iso, max_age_days=max_age_days)
        return AdapterResult(items=items, http_status=200, latency_ms=resp.latency_ms)


@register_adapter("hf_papers")
class HuggingFaceDailyPapersAdapter(BaseAdapter):
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        url = source.url or "https://huggingface.co/api/daily_papers"
        min_upvotes = int(source.options.get("min_upvotes", 50))
        max_per_day = int(source.options.get("max_per_day", 5))

        resp = ctx.http.get(url, use_cache=True)
        if resp.not_modified:
            return AdapterResult(http_status=304, not_modified=True, latency_ms=resp.latency_ms)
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
                error=f"HF Daily Papers JSON error: {exc}",
            )

        if not isinstance(data, list):
            return AdapterResult(http_status=200, latency_ms=resp.latency_ms, error="Expected JSON list")

        # Group by published day, keep top `max_per_day` with upvotes >= min_upvotes
        by_day: dict[str, list[dict[str, Any]]] = {}
        for entry in data:
            if not isinstance(entry, dict):
                continue
            paper = entry.get("paper") if isinstance(entry.get("paper"), dict) else entry
            upvotes = int(paper.get("upvotes") or entry.get("upvotes") or 0)
            if upvotes < min_upvotes:
                continue
            pub_raw = entry.get("publishedAt") or paper.get("publishedAt") or ctx.now_iso
            dt = parse_datetime(pub_raw)
            pub_iso = isoformat_utc(dt) if dt else ctx.now_iso
            day = pub_iso[:10]
            by_day.setdefault(day, []).append({
                "entry": entry,
                "paper": paper,
                "upvotes": upvotes,
                "pub_iso": pub_iso,
            })

        items: list[FeedItem] = []
        for day in sorted(by_day.keys(), reverse=True):
            ranked = sorted(by_day[day], key=lambda x: x["upvotes"], reverse=True)[:max_per_day]
            for row in ranked:
                paper = row["paper"]
                pid = str(paper.get("id") or "").strip()
                title = str(row["entry"].get("title") or paper.get("title") or "").strip()
                if not pid or not title:
                    continue
                paper_url = f"https://huggingface.co/papers/{pid}"
                abstract = str(row["entry"].get("summary") or paper.get("summary") or "").strip()
                items.append(
                    FeedItem(
                        id=make_item_id(source.id, f"paper::{pid}"),
                        title=title,
                        url=paper_url,
                        canonical_url=canonicalize_url(paper_url),
                        source_id=source.id,
                        source_name=source.name,
                        entity=source.entity,
                        entity_type=source.entity_type,
                        tier=source.tier,
                        lane=source.lane,
                        published_at=row["pub_iso"],
                        discovered_at=ctx.now_iso,
                        summary=clean_summary(abstract, max_chars=360),
                        body_text=abstract[:4000],
                        tags=["RESEARCH"],
                        raw_metadata={
                            "arxiv_id": pid,
                            "upvotes": row["upvotes"],
                        },
                    )
                )

        return AdapterResult(items=items, http_status=200, latency_ms=resp.latency_ms)
