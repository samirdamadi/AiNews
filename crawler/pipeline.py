"""End-to-end deterministic crawl, semantic diff, scoring, dedup, RSS, and alert pipeline."""

from __future__ import annotations

import copy
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from crawler.adapters import AdapterContext, AdapterResult, get_adapter
from crawler.config_loader import load_rules, load_sources
from crawler.dedup import DeduplicationEngine
from crawler.doc_diff import SemanticDocDiffer
from crawler.http_client import ResilientHttpClient
from crawler.models import VALID_LANES, FeedItem, HealthEntry, SourceConfig
from crawler.notifier import NotifyResult, send_critical_notifications
from crawler.rss_export import build_rss_xml
from crawler.scoring import ScoringEngine
from crawler.state import StateStore
from crawler.text_utils import isoformat_utc, now_utc, parse_datetime

_LANE_MAX_ITEMS: dict[str, int] = {
    "critical": 200,
    "models_labs": 250,
    "voices": 250,
    "agents_infra": 200,
    "community": 150,
    "papers": 150,
}


def _trim_by_lane(items: list[FeedItem], multiplier: int = 1) -> list[FeedItem]:
    """Enforce per-lane retention caps so high-volume lanes never evict Voices, Papers, or Critical alerts."""
    by_lane: dict[str, list[FeedItem]] = {}
    for it in items:
        by_lane.setdefault(it.lane, []).append(it)
    kept: list[FeedItem] = []
    for lane, bucket in by_lane.items():
        bucket.sort(key=lambda it: (it.published_at, it.score), reverse=True)
        cap = _LANE_MAX_ITEMS.get(lane, 150) * multiplier
        kept.extend(bucket[:cap])
    kept.sort(key=lambda it: (it.published_at, it.score), reverse=True)
    return kept


def _is_substack_source(source: SourceConfig) -> bool:
    return bool(
        source.options.get("is_substack", False)
        or ".substack.com" in source.url.lower()
    )


def _is_source_due(
    source: SourceConfig,
    prev_state: dict[str, Any],
    now_dt: datetime,
    *,
    force_all: bool,
) -> bool:
    if force_all:
        return True
    last_checked_raw = prev_state.get("last_checked_at")
    if not last_checked_raw:
        return True
    last_dt = parse_datetime(last_checked_raw)
    if last_dt is None:
        return True
    # Allow a 2-minute tolerance for GitHub Actions cron jitter
    due_delta = timedelta(minutes=max(1, source.interval_minutes - 2))
    return (now_dt - last_dt) >= due_delta


def _retention_cutoff_for_item(item: FeedItem, now: datetime, default_days: int) -> datetime:
    # Low-cadence lanes (Voices & Papers) and individual authors retain up to 365 days so rare essays don't vanish
    days = max(default_days, 365) if (item.lane in ("voices", "papers") or item.entity_type == "person") else default_days
    return now - timedelta(days=days)


def _within_retention(
    item: FeedItem,
    now: datetime,
    default_days: int,
    *,
    is_quarantine: bool = False,
) -> bool:
    if is_quarantine:
        # Quarantine uses discovered_at so sentinel-date items (e.g. Hugo 0001-01-01) stay auditable!
        dt = parse_datetime(item.discovered_at) or parse_datetime(item.published_at)
    else:
        dt = parse_datetime(item.published_at) or parse_datetime(item.discovered_at)
    if dt is None:
        return True
    cutoff = _retention_cutoff_for_item(item, now, default_days)
    return dt >= cutoff


def _reset_clustering_state(item: FeedItem) -> None:
    """Clear Stage 4 corroboration/analysis state & bonus so re-clustering is strictly idempotent."""
    item.corroborations = []
    item.analysis_links = []
    removed_bonus = sum(h.delta for h in item.score_breakdown if h.rule.startswith("corroboration:"))
    if removed_bonus:
        item.score -= removed_bonus
        item.score_breakdown = [h for h in item.score_breakdown if not h.rule.startswith("corroboration:")]


def _merge_source_items(
    previous: list[FeedItem],
    fresh: list[FeedItem],
    *,
    now: datetime,
    default_days: int,
    is_diff_source: bool,
    is_quarantine: bool = False,
    exclude_ids: set[str] | None = None,
    exclude_urls: set[str] | None = None,
) -> list[FeedItem]:
    """Merge fresh items with retained previous items from the same source cleanly."""
    by_id: dict[str, FeedItem] = {}
    ex_ids = exclude_ids or set()
    ex_urls = exclude_urls or set()

    for old in previous:
        if old.id in ex_ids or (old.canonical_url and old.canonical_url in ex_urls):
            continue
        if _within_retention(old, now, default_days, is_quarantine=is_quarantine):
            _reset_clustering_state(old)
            by_id[old.id] = old

    retained_fresh = [
        it for it in fresh if _within_retention(it, now, default_days, is_quarantine=is_quarantine)
    ]

    if is_diff_source:
        for it in retained_fresh:
            by_id[it.id] = it
    else:
        # Replace matching IDs/canonical URLs with fresh version while retaining recent history
        fresh_urls = {it.canonical_url for it in retained_fresh if it.canonical_url}
        for old_id in list(by_id.keys()):
            if by_id[old_id].canonical_url in fresh_urls:
                del by_id[old_id]
        for it in retained_fresh:
            by_id[it.id] = it

    return list(by_id.values())


def run_pipeline(
    *,
    config_dir: Path,
    data_dir: Path,
    force_all: bool = False,
    only_source_ids: list[str] | None = None,
    dry_run: bool = False,
    site_url: str = "",
    feed_base_url: str = "",
    max_workers: int = 8,
    http_client: ResilientHttpClient | None = None,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Execute one full deterministic crawl run and write JSON/RSS outputs to data_dir."""
    now = now_dt or now_utc()
    now_iso = isoformat_utc(now)

    sources = load_sources(config_dir / "sources.yaml")
    rules = load_rules(config_dir / "rules.yaml")

    store = StateStore(data_dir)
    http_cache = store.load_http_cache()
    crawl_state = store.load_crawl_state()
    notified_ids = store.load_notified_ids()
    prev_health_map = store.load_previous_health()

    only_set = set(only_source_ids or [])
    src_state_map: dict[str, dict[str, Any]] = dict(crawl_state.get("sources") or {})
    prev_bootstrap_completed = bool(crawl_state.get("bootstrap_completed", False))
    if only_set:
        # Targeted run is bootstrap if none of the targeted sources have ever been crawled
        is_bootstrap = not prev_bootstrap_completed and not any(
            sid in src_state_map for sid in only_set
        )
    else:
        is_bootstrap = not prev_bootstrap_completed
    run_count = int(crawl_state.get("run_count", 0)) + 1

    github_token = os.environ.get("GITHUB_TOKEN", "").strip()
    http = http_client or ResilientHttpClient(cache=http_cache, github_token=github_token)

    doc_differ = SemanticDocDiffer(rules)
    scorer = ScoringEngine(rules)
    deduper = DeduplicationEngine(rules)

    max_age_days = int((rules.get("thresholds") or {}).get("max_item_age_days", 90))

    def _retain(items_list: list[FeedItem], *, is_quarantine: bool = False) -> list[FeedItem]:
        out: list[FeedItem] = []
        for it in items_list:
            if _within_retention(it, now, max_age_days, is_quarantine=is_quarantine):
                _reset_clustering_state(it)
                out.append(it)
        return out

    # Load previous pre-dedup accepted, quarantined, and status items grouped by source_id
    prev_accepted_by_src: dict[str, list[FeedItem]] = {}
    for it in store.load_accepted_pool():
        prev_accepted_by_src.setdefault(it.source_id, []).append(it)

    prev_quarantined_by_src: dict[str, list[FeedItem]] = {}
    for it in store.load_previous_quarantine_items():
        prev_quarantined_by_src.setdefault(it.source_id, []).append(it)

    prev_status_by_src: dict[str, list[FeedItem]] = {}
    for it in store.load_previous_status_items():
        prev_status_by_src.setdefault(it.source_id, []).append(it)

    ctx = AdapterContext(
        http=http,
        state=store,
        rules=rules,
        doc_differ=doc_differ,
        now_iso=now_iso,
        is_bootstrap=is_bootstrap,
        dry_run=dry_run,
    )

    due_parallel: list[SourceConfig] = []
    due_substack: list[SourceConfig] = []
    skipped_sources: list[SourceConfig] = []
    disabled_sources: list[SourceConfig] = []
    newly_bootstrapping_sources: set[str] = set()

    for src in sources:
        if only_set and src.id not in only_set:
            skipped_sources.append(src)
            continue
        if not src.enabled and src.id not in only_set:
            disabled_sources.append(src)
            continue
        prev_s = src_state_map.get(src.id, {})
        if not prev_s.get("last_success_at"):
            newly_bootstrapping_sources.add(src.id)
        if _is_source_due(src, prev_s, now, force_all=force_all or bool(only_set) or is_bootstrap):
            if _is_substack_source(src):
                due_substack.append(src)
            else:
                due_parallel.append(src)
        else:
            skipped_sources.append(src)

    results_by_id: dict[str, AdapterResult] = {}

    def _run_one(src: SourceConfig) -> tuple[str, AdapterResult]:
        try:
            adapter = get_adapter(src.adapter)
            res = adapter.fetch(src, ctx)
            return src.id, res
        except Exception as exc:
            return src.id, AdapterResult(error=f"Adapter crash ({src.adapter}): {exc}")

    # Run non-Substack sources concurrently for fast (~25-35s) crawls
    if due_parallel:
        workers = max(1, min(max_workers, len(due_parallel)))
        if workers == 1:
            for src in due_parallel:
                sid, res = _run_one(src)
                results_by_id[sid] = res
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = [pool.submit(_run_one, src) for src in due_parallel]
                for fut in as_completed(futs):
                    sid, res = fut.result()
                    results_by_id[sid] = res

    # Run Substack sources strictly sequentially with polite pacing to avoid Azure-IP 429s
    for src in due_substack:
        sid, res = _run_one(src)
        results_by_id[sid] = res

    all_accepted: list[FeedItem] = []
    all_quarantined: list[FeedItem] = []
    all_status: list[FeedItem] = []
    health_entries: list[HealthEntry] = []

    for src in sources:
        prev_s = dict(src_state_map.get(src.id) or {})
        prev_h = prev_health_map.get(src.id) or {}

        if src in disabled_sources:
            health_entries.append(
                HealthEntry(
                    source_id=src.id,
                    source_name=src.name,
                    entity=src.entity,
                    entity_type=src.entity_type,
                    lane=src.lane,
                    adapter=src.adapter,
                    enabled=False,
                    status="disabled",
                    sla_hours=src.sla_hours,
                )
            )
            continue

        if src.id not in results_by_id:
            # Skipped due to tiered cadence (or --only-source): retain previous items & health info
            retained_acc = _retain(prev_accepted_by_src.get(src.id, []))
            retained_q = _retain(prev_quarantined_by_src.get(src.id, []), is_quarantine=True)
            retained_st = _retain(prev_status_by_src.get(src.id, []))
            all_accepted.extend(retained_acc)
            all_quarantined.extend(retained_q)
            all_status.extend(retained_st)

            last_item_at = prev_s.get("last_item_at") or prev_h.get("last_item_at", "")
            sla_breached = _check_sla_breach(src.sla_hours, last_item_at, now)
            health_entries.append(
                HealthEntry(
                    source_id=src.id,
                    source_name=src.name,
                    entity=src.entity,
                    entity_type=src.entity_type,
                    lane=src.lane,
                    adapter=src.adapter,
                    enabled=src.enabled,
                    status="warn" if sla_breached else "skipped",
                    http_status=prev_h.get("http_status"),
                    items_fetched=0,
                    items_accepted=len(retained_acc) + len(retained_st),
                    items_quarantined=len(retained_q),
                    latency_ms=int(prev_h.get("latency_ms", 0)),
                    last_checked_at=prev_s.get("last_checked_at", ""),
                    last_success_at=prev_s.get("last_success_at", ""),
                    last_item_at=last_item_at,
                    sla_hours=src.sla_hours,
                    sla_breached=sla_breached,
                    error=prev_h.get("error", ""),
                    target_statuses=prev_h.get("target_statuses") or [],
                )
            )
            continue

        res = results_by_id[src.id]
        prev_s["last_checked_at"] = now_iso

        if res.not_modified:
            prev_s["last_success_at"] = now_iso
            retained_acc = _retain(prev_accepted_by_src.get(src.id, []))
            retained_q = _retain(prev_quarantined_by_src.get(src.id, []), is_quarantine=True)
            retained_st = _retain(prev_status_by_src.get(src.id, []))
            all_accepted.extend(retained_acc)
            all_quarantined.extend(retained_q)
            all_status.extend(retained_st)

            last_item_at = prev_s.get("last_item_at") or _newest_item_iso(retained_acc + retained_st)
            sla_breached = _check_sla_breach(src.sla_hours, last_item_at, now)
            health_entries.append(
                HealthEntry(
                    source_id=src.id,
                    source_name=src.name,
                    entity=src.entity,
                    entity_type=src.entity_type,
                    lane=src.lane,
                    adapter=src.adapter,
                    enabled=src.enabled,
                    status="warn" if sla_breached else "not_modified",
                    http_status=304,
                    items_fetched=0,
                    items_accepted=len(retained_acc) + len(retained_st),
                    items_quarantined=len(retained_q),
                    latency_ms=res.latency_ms,
                    last_checked_at=now_iso,
                    last_success_at=now_iso,
                    last_item_at=last_item_at,
                    sla_hours=src.sla_hours,
                    sla_breached=sla_breached,
                    target_statuses=res.target_statuses,
                )
            )
            src_state_map[src.id] = prev_s
            continue

        if res.error and not res.items:
            # Retain previous items on transient error so UI doesn't blank out
            retained_acc = _retain(prev_accepted_by_src.get(src.id, []))
            retained_q = _retain(prev_quarantined_by_src.get(src.id, []), is_quarantine=True)
            retained_st = _retain(prev_status_by_src.get(src.id, []))
            all_accepted.extend(retained_acc)
            all_quarantined.extend(retained_q)
            all_status.extend(retained_st)

            last_item_at = prev_s.get("last_item_at", "")
            health_entries.append(
                HealthEntry(
                    source_id=src.id,
                    source_name=src.name,
                    entity=src.entity,
                    entity_type=src.entity_type,
                    lane=src.lane,
                    adapter=src.adapter,
                    enabled=src.enabled,
                    status="error",
                    http_status=res.http_status,
                    items_fetched=0,
                    items_accepted=len(retained_acc) + len(retained_st),
                    items_quarantined=len(retained_q),
                    latency_ms=res.latency_ms,
                    last_checked_at=now_iso,
                    last_success_at=prev_s.get("last_success_at", ""),
                    last_item_at=last_item_at,
                    sla_hours=src.sla_hours,
                    sla_breached=_check_sla_breach(src.sla_hours, last_item_at, now),
                    error=res.error,
                    target_statuses=res.target_statuses,
                )
            )
            src_state_map[src.id] = prev_s
            continue

        # Score freshly fetched items
        fresh_accepted: list[FeedItem] = []
        fresh_quarantined: list[FeedItem] = []
        fresh_status: list[FeedItem] = []

        for raw_item in res.items:
            scored = scorer.score_item(raw_item, src)
            if scored.quarantined:
                fresh_quarantined.append(scored)
            elif scored.lane == "status":
                fresh_status.append(scored)
            else:
                fresh_accepted.append(scored)

        fresh_acc_ids = {it.id for it in fresh_accepted}
        fresh_acc_urls = {it.canonical_url for it in fresh_accepted if it.canonical_url}
        fresh_q_ids = {it.id for it in fresh_quarantined}
        fresh_q_urls = {it.canonical_url for it in fresh_quarantined if it.canonical_url}

        merged_acc = _merge_source_items(
            prev_accepted_by_src.get(src.id, []),
            fresh_accepted,
            now=now,
            default_days=max_age_days,
            is_diff_source=res.is_diff_source,
            exclude_ids=fresh_q_ids,
            exclude_urls=fresh_q_urls,
        )
        merged_q = _merge_source_items(
            prev_quarantined_by_src.get(src.id, []),
            fresh_quarantined,
            now=now,
            default_days=max_age_days,
            is_diff_source=res.is_diff_source,
            is_quarantine=True,
            exclude_ids=fresh_acc_ids,
            exclude_urls=fresh_acc_urls,
        )
        merged_st = _merge_source_items(
            prev_status_by_src.get(src.id, []),
            fresh_status,
            now=now,
            default_days=max_age_days,
            is_diff_source=res.is_diff_source,
        )

        all_accepted.extend(merged_acc)
        all_quarantined.extend(merged_q)
        all_status.extend(merged_st)

        prev_s["last_success_at"] = now_iso
        newest_iso = _newest_item_iso(merged_acc + merged_st) or prev_s.get("last_item_at", "")
        if newest_iso:
            prev_s["last_item_at"] = newest_iso

        sla_breached = _check_sla_breach(src.sla_hours, newest_iso, now)
        # Warn on 0-item parses for non-diff feeds OR partial target errors OR SLA breach
        zero_item_warn = (
            not res.is_diff_source
            and src.adapter not in ("hf_org",)
            and len(res.items) == 0
        )
        entry_status = "warn" if (res.error or sla_breached or zero_item_warn) else "ok"

        health_entries.append(
            HealthEntry(
                source_id=src.id,
                source_name=src.name,
                entity=src.entity,
                entity_type=src.entity_type,
                lane=src.lane,
                adapter=src.adapter,
                enabled=src.enabled,
                status=entry_status,
                http_status=res.http_status,
                items_fetched=len(res.items),
                items_accepted=len(merged_acc) + len(merged_st),
                items_quarantined=len(merged_q),
                latency_ms=res.latency_ms,
                last_checked_at=now_iso,
                last_success_at=now_iso,
                last_item_at=newest_iso,
                sla_hours=src.sla_hours,
                sla_breached=sla_breached,
                error=res.error or ("0 items parsed" if zero_item_warn else ""),
                target_statuses=res.target_statuses,
            )
        )
        src_state_map[src.id] = prev_s

    # Keep a clean pre-dedup pool (trimmed generously per lane) so corroborating sources
    # survive 304/tiered skips without flickering corroboration pills or scores!
    retained_pool = _trim_by_lane(all_accepted, multiplier=2)

    # Stage 4: 3-Tier Deduplication & Non-Suppressive Analysis Pill Attachment (on deep copies)
    deduped_items = deduper.deduplicate([copy.deepcopy(it) for it in retained_pool])

    # Sort & enforce per-lane caps so Voices / Papers / Critical are never evicted by high-volume lanes
    deduped_items = _trim_by_lane(deduped_items, multiplier=1)
    all_quarantined.sort(key=lambda it: (it.discovered_at, it.published_at), reverse=True)
    all_status.sort(key=lambda it: it.published_at, reverse=True)

    all_quarantined = all_quarantined[:500]
    all_status = all_status[:30]

    # Build lane counts & dynamic entity index (so UI automatically supports new people/orgs!)
    counts_by_lane = {lane: 0 for lane in VALID_LANES if lane != "status"}
    entity_counts: dict[tuple[str, str], int] = {}
    for it in deduped_items:
        counts_by_lane[it.lane] = counts_by_lane.get(it.lane, 0) + 1
        ek = (it.entity, it.entity_type)
        entity_counts[ek] = entity_counts.get(ek, 0) + 1

    entities_summary = [
        {"name": name, "entity_type": etype, "count": cnt}
        for (name, etype), cnt in sorted(entity_counts.items(), key=lambda kv: (-kv[1], kv[0][0].lower()))
    ]

    critical_items = [it for it in deduped_items if it.lane == "critical"]
    diff_items = [it for it in deduped_items if it.diff_hunks]

    # Send Lane 1 Critical-only notifications (bootstrap-guarded & strictly idempotent)
    notify_res: NotifyResult = send_critical_notifications(
        critical_items,
        notified_ids,
        is_bootstrap=is_bootstrap,
        bootstrap_source_ids=newly_bootstrapping_sources,
        dry_run=dry_run,
    )

    health_summary = Counter(h.status for h in health_entries)

    feed_payload = {
        "schema_version": 1,
        "generated_at": now_iso,
        "run_count": run_count,
        "counts_by_lane": counts_by_lane,
        "total_items": len(deduped_items),
        "quarantined_count": len(all_quarantined),
        "entities": entities_summary,
        "sources_meta": [s.to_summary_dict() for s in sources if s.enabled],
        "items": [it.to_public_dict() for it in deduped_items],
    }

    diffs_payload = {
        "schema_version": 1,
        "generated_at": now_iso,
        "total_diffs": len(diff_items),
        "items": [it.to_public_dict() for it in diff_items],
    }

    quarantine_payload = {
        "schema_version": 1,
        "generated_at": now_iso,
        "total_quarantined": len(all_quarantined),
        "items": [it.to_public_dict() for it in all_quarantined],
    }

    health_payload = {
        "schema_version": 1,
        "generated_at": now_iso,
        "summary": dict(health_summary),
        "total_sources": len(health_entries),
        "sources": [h.to_dict() for h in health_entries],
    }

    status_payload = {
        "schema_version": 1,
        "generated_at": now_iso,
        "items": [it.to_public_dict() for it in all_status],
    }

    resolved_site_url = site_url or "https://example.github.io/AiResearcher/"
    resolved_feed_base = (feed_base_url or resolved_site_url).rstrip("/")
    full_rss = build_rss_xml(
        deduped_items,
        title="AI Signal Tracker — All Lanes",
        description="Deterministic AI news, frontier model launches, API/pricing diffs & high-signal voices.",
        site_url=resolved_site_url,
        feed_url=f"{resolved_feed_base}/feed.xml",
    )
    crit_rss = build_rss_xml(
        critical_items,
        title="AI Signal Tracker — Critical & API Alerts (Lane 1)",
        description="Zero-beta silent pricing, prompt caching, deprecation, SDK breaking & security alerts.",
        site_url=resolved_site_url,
        feed_url=f"{resolved_feed_base}/critical.xml",
    )

    if not dry_run:
        store.save_http_cache(http.cache)
        store.save_crawl_state({
            "bootstrap_completed": prev_bootstrap_completed or (not only_set),
            "run_count": run_count,
            "last_run_at": now_iso,
            "sources": src_state_map,
        })
        store.save_notified_ids(notified_ids, now_iso)
        store.save_accepted_pool(retained_pool, now_iso)
        store.save_feed(feed_payload)
        store.save_diffs(diffs_payload)
        store.save_quarantine(quarantine_payload)
        store.save_health(health_payload)
        store.save_status(status_payload)
        store.save_text_artifact("feed.xml", full_rss)
        store.save_text_artifact("critical.xml", crit_rss)

    return {
        "generated_at": now_iso,
        "is_bootstrap": is_bootstrap,
        "run_count": run_count,
        "counts_by_lane": counts_by_lane,
        "total_items": len(deduped_items),
        "total_diffs": len(diff_items),
        "total_quarantined": len(all_quarantined),
        "health_summary": dict(health_summary),
        "notifications_sent": len(notify_res.sent_ids),
        "notifications_skipped_bootstrap": notify_res.skipped_bootstrap,
        "notification_errors": notify_res.errors,
    }


def _newest_item_iso(items: list[FeedItem]) -> str:
    best = ""
    for it in items:
        if it.published_at and it.published_at > best:
            best = it.published_at
    return best


def _check_sla_breach(sla_hours: int | None, last_item_iso: str, now: datetime) -> bool:
    if sla_hours is None or not last_item_iso:
        return False
    dt = parse_datetime(last_item_iso)
    if dt is None:
        return False
    return (now - dt) > timedelta(hours=sla_hours)
