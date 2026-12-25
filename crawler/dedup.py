"""Stage 4: 3-Tier Event Deduplication & Non-Suppressive Cross-Layer Clustering."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from crawler.models import CorroborationLink, FeedItem, RuleHit
from crawler.text_utils import jaccard_similarity, parse_datetime, tokenize_title

_LANE_PRIORITY: dict[str, int] = {
    "critical": 60,
    "models_labs": 50,
    "agents_infra": 40,
    "papers": 35,
    "voices": 30,
    "community": 20,
    "status": 10,
}

_TIER_PRIORITY: dict[str, int] = {
    "first_party_doc": 50,
    "oracle": 45,
    "official_lab": 40,
    "eval_collective": 32,
    "1A": 28,
    "1B": 24,
    "2": 20,
    "cloud": 18,
    "opt_in": 10,
    "": 15,
}

_MEANINGFUL_IMPACT_TAGS = frozenset({
    "COST_CACHE_BILLING",
    "BREAKING_DEPRECATION",
    "SECURITY",
    "NEW_MODEL",
    "API_SDK",
    "OPEN_WEIGHTS",
    "EVAL_BENCHMARK",
})


def _canonical_rank(item: FeedItem) -> tuple[int, int, int, int]:
    return (
        _LANE_PRIORITY.get(item.lane, 0),
        _TIER_PRIORITY.get(item.tier, 15),
        1 if item.diff_hunks else 0,
        item.score,
    )


def _hours_apart(dt_a: datetime | None, dt_b: datetime | None) -> float:
    if dt_a is None or dt_b is None:
        return 0.0
    return abs((dt_a - dt_b).total_seconds()) / 3600.0


class DeduplicationEngine:
    """3-Tier event deduplicator with non-suppressive Voices/Eval analysis clustering."""

    def __init__(self, rules: dict[str, Any]) -> None:
        th = rules.get("thresholds") or {}
        dd = rules.get("deduplication") or {}
        self.tier2_window_hours = float(dd.get("tier2_window_hours", 72))
        self.tier3_window_hours = float(dd.get("tier3_window_hours", 48))
        self.tier3_jaccard_threshold = float(dd.get("tier3_jaccard_threshold", 0.35))
        self.analysis_window_hours = float(dd.get("analysis_pill_window_hours", 72))
        self.non_suppressive_lanes = set(dd.get("non_suppressive_lanes") or ["voices"])
        self.non_suppressive_entity_types = set(dd.get("non_suppressive_entity_types") or ["person", "collective"])
        self.corrob_bonus = int(th.get("corroboration_bonus_per_source", 15))
        self.max_corrob_bonus = int(th.get("max_corroboration_bonus", 45))

    def _is_non_suppressive_analysis(self, item: FeedItem) -> bool:
        return (
            item.lane in self.non_suppressive_lanes
            or item.entity_type in self.non_suppressive_entity_types
        )

    def _apply_corroboration_bonus(self, primary: FeedItem, extra: FeedItem, reason: str) -> None:
        # Only award bonus for independent source_id
        existing_sources = (
            {primary.source_id}
            | {c.source_id for c in primary.corroborations}
            | {a.source_id for a in primary.analysis_links}
        )
        if extra.source_id in existing_sources:
            return
        current_bonus = sum(h.delta for h in primary.score_breakdown if h.rule.startswith("corroboration:"))
        add = min(self.corrob_bonus, max(0, self.max_corrob_bonus - current_bonus))
        if add > 0:
            primary.score += add
            primary.score_breakdown.append(
                RuleHit(
                    rule=f"corroboration:{extra.source_id}",
                    delta=add,
                    reason=f"Corroborated by {extra.source_name} ({reason})",
                )
            )

    def _merge_duplicate(self, primary: FeedItem, dup: FeedItem, tier_reason: str) -> None:
        """Fold a duplicate item into primary as a corroboration pill & merge metadata."""
        self._apply_corroboration_bonus(primary, dup, tier_reason)
        # Prefer HN discussion link when HN points to the exact same external article URL as primary
        corrob_url = str(dup.raw_metadata.get("hn_url") or dup.url).strip() or dup.url
        if corrob_url != primary.url and not any(c.url == corrob_url for c in primary.corroborations):
            primary.corroborations.append(
                CorroborationLink(
                    source_id=dup.source_id,
                    source_name=dup.source_name,
                    entity=dup.entity,
                    title=dup.title,
                    url=corrob_url,
                    lane=dup.lane,
                    kind="corroboration",
                )
            )

        # Merge tags, model IDs, and diff hunks without losing technical detail
        for tag in dup.tags:
            if tag not in primary.tags and tag != "PAYWALLED_PREVIEW":
                primary.tags.append(tag)
        for mid in dup.model_ids:
            if mid not in primary.model_ids:
                primary.model_ids.append(mid)
        if dup.diff_hunks:
            existing_sections = {h.section for h in primary.diff_hunks}
            for hunk in dup.diff_hunks:
                if hunk.section not in existing_sections:
                    primary.diff_hunks.append(hunk)
                    existing_sections.add(hunk.section)

    def deduplicate(self, items: list[FeedItem]) -> list[FeedItem]:
        """Collapse duplicates across Tiers 1-3 and attach non-suppressive analysis pills."""
        if not items:
            return []

        # Sort highest canonical priority first so first-party / Lane 1 always wins
        ordered = sorted(
            items,
            key=lambda it: (_canonical_rank(it), it.published_at),
            reverse=True,
        )

        kept: list[FeedItem] = []
        kept_dates: list[datetime | None] = []
        kept_tokens: list[set[str]] = []

        for item in ordered:
            it_dt = parse_datetime(item.published_at)
            it_tokens = tokenize_title(item.title)
            it_models = set(item.model_ids)
            it_impacts = set(item.tags) & _MEANINGFUL_IMPACT_TAGS
            is_analysis = self._is_non_suppressive_analysis(item)

            merged = False

            # Tier 1: Exact canonical URL match (same URL always collapses)
            for existing in kept:
                if item.canonical_url and item.canonical_url == existing.canonical_url:
                    # Keep Voices/Eval distinct only if URL differs; identical URL is a true duplicate
                    self._merge_duplicate(existing, item, "tier1_canonical_url")
                    merged = True
                    break
            if merged:
                continue

            # Tier 2: Shared canonical model ID + shared impact tag within 72h
            # Never suppress independent Voices/Eval analysis articles here!
            if not is_analysis and it_models and it_impacts:
                for idx, existing in enumerate(kept):
                    # Don't fold a non-suppressive voice/eval card into a community item or vice-versa
                    if self._is_non_suppressive_analysis(existing):
                        continue
                    # Don't suppress an independent Lane 1 diff from a different doc/oracle if both are Lane 1
                    # Wait: OpenAI doc diff + genai-prices delta on same model+COST_CACHE_BILLING SHOULD merge!
                    if _hours_apart(it_dt, kept_dates[idx]) > self.tier2_window_hours:
                        continue
                    shared_models = it_models & set(existing.model_ids)
                    shared_impacts = it_impacts & (set(existing.tags) & _MEANINGFUL_IMPACT_TAGS)
                    if shared_models and shared_impacts:
                        self._merge_duplicate(
                            existing,
                            item,
                            f"tier2_model_impact:{sorted(shared_models)[0]}",
                        )
                        merged = True
                        break
            if merged:
                continue

            # Tier 3: Intra-entity stopword-stripped Jaccard >= 0.35 within 48h
            for idx, existing in enumerate(kept):
                if item.entity.lower() != existing.entity.lower():
                    continue
                if is_analysis and not self._is_non_suppressive_analysis(existing):
                    continue
                # Never collapse two distinct first-party items from the SAME non-community source
                # (e.g., two different doc_diff targets, two pricing oracle models, two HF repos, or two author posts)
                if item.source_id == existing.source_id and item.entity_type != "community":
                    continue
                # Never collapse two items referencing completely disjoint model IDs (e.g. gpt-4o vs gpt-4-turbo)
                existing_models = set(existing.model_ids)
                if it_models and existing_models and not (it_models & existing_models):
                    continue
                if _hours_apart(it_dt, kept_dates[idx]) > self.tier3_window_hours:
                    continue
                sim = jaccard_similarity(it_tokens, kept_tokens[idx])
                if sim >= self.tier3_jaccard_threshold:
                    self._merge_duplicate(existing, item, f"tier3_jaccard:{sim:.2f}")
                    merged = True
                    break
            if merged:
                continue

            kept.append(item)
            kept_dates.append(it_dt)
            kept_tokens.append(it_tokens)

        # Stage 4.4 — Non-Suppressive Individual Analysis & Frontier Eval Pill Attachment
        # Attach matching Voices / Eval Collective items onto Lane 1 / Lane 2 release cards
        # WITHOUT suppressing their standalone cards!
        target_indices = [
            i for i, it in enumerate(kept)
            if it.lane in ("critical", "models_labs") and it.model_ids
        ]
        analysis_indices = [
            i for i, it in enumerate(kept)
            if self._is_non_suppressive_analysis(it) and it.model_ids
        ]

        for a_idx in analysis_indices:
            analyst = kept[a_idx]
            a_dt = kept_dates[a_idx]
            a_models = set(analyst.model_ids)

            for t_idx in target_indices:
                if t_idx == a_idx:
                    continue
                target = kept[t_idx]
                if target.canonical_url == analyst.canonical_url:
                    continue
                if _hours_apart(a_dt, kept_dates[t_idx]) > self.analysis_window_hours:
                    continue
                shared = a_models & set(target.model_ids)
                if not shared:
                    continue
                if any(al.url == analyst.url for al in target.analysis_links):
                    continue
                # Award corroboration signal BEFORE appending analysis link so source_id isn't self-blocked
                self._apply_corroboration_bonus(target, analyst, f"analysis:{sorted(shared)[0]}")
                target.analysis_links.append(
                    CorroborationLink(
                        source_id=analyst.source_id,
                        source_name=analyst.source_name,
                        entity=analyst.entity,
                        title=analyst.title,
                        url=analyst.url,
                        lane=analyst.lane,
                        kind="analysis",
                    )
                )

        return kept
