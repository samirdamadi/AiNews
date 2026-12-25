"""First-party Markdown/HTML doc watchlist adapter with semantic heading-scoped diffing."""

from __future__ import annotations

import hashlib
from typing import Any

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.doc_diff import content_hash, extract_markdown_changelog_entries
from crawler.models import FeedItem, SourceConfig
from crawler.text_utils import canonicalize_url, make_item_id, parse_datetime


def _looks_like_html_error_page(text: str, content_type: str) -> bool:
    """Guard Markdown targets against Cloudflare/WAF/soft-404 HTML interstitial pages."""
    head = text.lstrip()[:600].lower()
    if head.startswith(("<!doctype html", "<html")):
        return True
    if "text/html" in content_type and any(
        marker in head
        for marker in ("<title>just a moment", "attention required", "access denied", "cloudflare", "<html")
    ):
        return True
    return False


def _resolve_doc_format(configured_fmt: str, content_type: str, text: str) -> str:
    """Respect server Content-Type when an HTML target actually serves native Markdown."""
    ct = (content_type or "").lower()
    if configured_fmt == "html" and ("text/markdown" in ct or "text/x-markdown" in ct):
        return "markdown"
    if configured_fmt == "html" and "<html" not in text[:800].lower() and "<body" not in text[:1200].lower():
        if text.lstrip().startswith(("# ", "## ", "---\n")):
            return "markdown"
    return configured_fmt


def _infer_doc_diff_tags(target_key: str, target_label: str, hunks_text: str) -> list[str]:
    low = f"{target_key} {target_label} {hunks_text}".lower()
    tags: list[str] = []
    if any(k in low for k in ("cache", "caching", "pricing", "price", "quota", "rate-limit", "usage", "surcharge", "billing")):
        tags.append("COST_CACHE_BILLING")
    if any(k in low for k in ("deprecat", "migrat", "compatib", "retire", "sunset", "removed")):
        tags.append("BREAKING_DEPRECATION")
    if not tags:
        tags.append("API_SDK")
    return tags


@register_adapter("doc_diff")
class DocDiffAdapter(BaseAdapter):
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        items: list[FeedItem] = []
        target_statuses: list[dict[str, Any]] = []
        total_latency = 0
        any_error: list[str] = []
        all_304 = True
        last_status: int | None = None

        for target in source.targets:
            resp = ctx.http.get(
                target.url,
                use_cache=True,
                user_agent=source.options.get("user_agent"),
            )
            total_latency += resp.latency_ms
            last_status = resp.status_code

            if resp.not_modified:
                target_statuses.append({
                    "key": target.key,
                    "label": target.label,
                    "url": target.url,
                    "status": "not_modified",
                    "http_status": 304,
                    "latency_ms": resp.latency_ms,
                })
                continue

            all_304 = False
            if resp.status_code != 200 or resp.error:
                err_msg = resp.error or f"HTTP {resp.status_code}"
                any_error.append(f"{target.key}: {err_msg}")
                target_statuses.append({
                    "key": target.key,
                    "label": target.label,
                    "url": target.url,
                    "status": "error",
                    "http_status": resp.status_code,
                    "latency_ms": resp.latency_ms,
                    "error": err_msg,
                })
                continue

            ctype = (resp.headers.get("Content-Type") or "").lower()
            if target.format == "markdown" and _looks_like_html_error_page(resp.text, ctype):
                err_msg = "Unexpected HTML/WAF page returned for Markdown target"
                any_error.append(f"{target.key}: {err_msg}")
                target_statuses.append({
                    "key": target.key,
                    "label": target.label,
                    "url": target.url,
                    "status": "error",
                    "http_status": resp.status_code,
                    "latency_ms": resp.latency_ms,
                    "error": err_msg,
                })
                continue

            effective_fmt = _resolve_doc_format(target.format, ctype, resp.text)
            normalized = ctx.doc_differ.normalize(resp.text, fmt=effective_fmt)
            prev_snapshot = ctx.state.load_doc_snapshot(source.id, target.key)

            diff_count = 0
            if prev_snapshot is None:
                # First-time baseline seed: save snapshot cleanly without false diff spam
                if not ctx.dry_run:
                    ctx.state.save_doc_snapshot(source.id, target.key, normalized)
            else:
                if content_hash(prev_snapshot) != content_hash(normalized):
                    hunks = ctx.doc_differ.diff_documents(prev_snapshot, normalized)
                    if not ctx.dry_run:
                        ctx.state.save_doc_snapshot(source.id, target.key, normalized)
                    if hunks:
                        diff_count = len(hunks)
                        primary_hunk = hunks[0]
                        section_url = (
                            f"{target.url}#{primary_hunk.anchor}"
                            if primary_hunk.anchor
                            else target.url
                        )
                        all_diff_txt = "\n".join(h.unified_diff for h in hunks)
                        hunk_sig = hashlib.sha256(all_diff_txt.encode("utf-8")).hexdigest()[:12]
                        sections_preview = ", ".join(h.section for h in hunks[:3])
                        triggers_all = sorted({t for h in hunks for t in h.triggers})
                        inferred_tags = _infer_doc_diff_tags(target.key, target.label, all_diff_txt)

                        items.append(
                            FeedItem(
                                id=make_item_id(source.id, f"diff::{target.key}::{hunk_sig}"),
                                title=f"{source.entity} {target.label} changed: {sections_preview}",
                                url=section_url,
                                # Distinct per diff revision so sequential edits to the same doc page
                                # never collapse in Tier 1 (cross-layer merges still happen via Tier 2!)
                                canonical_url=f"{canonicalize_url(target.url)}#diff-{hunk_sig}",
                                source_id=source.id,
                                source_name=f"{source.entity} Docs ({target.label})",
                                entity=source.entity,
                                entity_type=source.entity_type,
                                tier=source.tier or "first_party_doc",
                                lane="critical",
                                published_at=ctx.now_iso,
                                discovered_at=ctx.now_iso,
                                summary=(
                                    f"Semantic doc diff detected in {len(hunks)} section(s) of {target.label} "
                                    f"[{', '.join(triggers_all)}]. Inspect before/after diff hunk below."
                                ),
                                body_text=all_diff_txt[:8000],
                                tags=inferred_tags,
                                diff_hunks=hunks,
                                raw_metadata={
                                    "doc_target_key": target.key,
                                    "doc_target_label": target.label,
                                    "triggers": triggers_all,
                                    "diff_kind": "semantic_doc_diff",
                                },
                            )
                        )

            # Optionally extract recent dated changelog entries for Day-1 feed richness
            if target.extract_changelog_entries and effective_fmt == "markdown":
                entries = extract_markdown_changelog_entries(
                    normalized,
                    base_url=target.url,
                    max_entries=target.max_changelog_entries,
                    year_aware=target.year_aware_headings,
                    now_dt=parse_datetime(ctx.now_iso),
                )
                for ent in entries:
                    cl_id = make_item_id(source.id, f"cl::{target.key}::{ent['key']}")
                    anchor_part = ent["url"].split("#", 1)[1] if "#" in ent["url"] else cl_id[:8]
                    items.append(
                        FeedItem(
                            id=cl_id,
                            title=f"{source.entity}: {ent['title']}",
                            url=ent["url"],
                            canonical_url=f"{canonicalize_url(ent['url'])}#{anchor_part}",
                            source_id=source.id,
                            source_name=f"{source.entity} {target.label}",
                            entity=source.entity,
                            entity_type=source.entity_type,
                            tier=source.tier or "first_party_doc",
                            lane=target.changelog_lane,
                            published_at=ent["published_at"],
                            discovered_at=ctx.now_iso,
                            summary=ent["summary"],
                            body_text=ent["body_text"][:6000],
                            tags=["API_SDK"],
                            raw_metadata={
                                "doc_target_key": target.key,
                                "from_changelog": True,
                            },
                        )
                    )

            target_statuses.append({
                "key": target.key,
                "label": target.label,
                "url": target.url,
                "status": "ok",
                "http_status": 200,
                "latency_ms": resp.latency_ms,
                "semantic_diffs": diff_count,
            })

        return AdapterResult(
            items=items,
            http_status=304 if (all_304 and source.targets) else (200 if not any_error else last_status),
            not_modified=all_304 and bool(source.targets),
            latency_ms=total_latency,
            error="; ".join(any_error),
            target_statuses=target_statuses,
            is_diff_source=True,
        )
