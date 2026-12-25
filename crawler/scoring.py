"""Stage 3: Deterministic Structural Filters, BODY_AI_GATE, Hygiene & Transparent Scoring."""

from __future__ import annotations

import re
from typing import Any

from crawler.models import FeedItem, RuleHit, SourceConfig
from crawler.text_utils import (
    extract_model_ids,
    is_bare_index_url,
    is_valid_published_date,
    parse_datetime,
)


class ScoringEngine:
    """Deterministic zero-LLM classifier, filter, and transparent additive scorer."""

    def __init__(self, rules: dict[str, Any]) -> None:
        self.rules = rules
        th = rules.get("thresholds") or {}
        self.min_score_by_lane: dict[str, int] = {
            k: int(v) for k, v in (th.get("min_score_by_lane") or {}).items()
        }
        self.base_score_by_lane: dict[str, int] = {
            k: int(v) for k, v in (th.get("base_score_by_lane") or {}).items()
        }
        self.tier_boost: dict[str, int] = {
            str(k): int(v) for k, v in (th.get("tier_boost") or {}).items()
        }
        self.min_valid_year = int(th.get("min_valid_year", 2000))
        self.protected_tags = set(rules.get("protected_impact_tags") or [])

        # Compile impact rules
        self.impact_rules: list[tuple[str, int, list[re.Pattern[str]]]] = []
        for tag, cfg in (rules.get("impact_rules") or {}).items():
            boost = int(cfg.get("boost", 0))
            pats = [re.compile(p) for p in (cfg.get("patterns") or [])]
            self.impact_rules.append((tag, boost, pats))

        # Compile noise penalties
        self.noise_penalties: list[dict[str, Any]] = []
        for np in rules.get("noise_penalties") or []:
            self.noise_penalties.append({
                "name": str(np["name"]),
                "penalty": int(np["penalty"]),
                "respect_exempt_podcast": bool(np.get("respect_exempt_podcast", False)),
                "pattern": re.compile(str(np["pattern"])),
            })

        # Compile BODY_AI_GATE
        gate = rules.get("body_ai_gate") or {}
        self.boilerplate_pats = [re.compile(p) for p in (gate.get("boilerplate_strip_patterns") or [])]
        self.strong_ai_pats = [re.compile(p, re.I) for p in (gate.get("strong_terms") or [])]
        self.medium_ai_pats = [re.compile(p, re.I) for p in (gate.get("medium_terms") or [])]

        # Compile community rules
        comm = rules.get("community_rules") or {}
        self.megacorp_pats = [re.compile(p, re.I) for p in (comm.get("megacorp_names") or [])]
        self.ai_concept_pats = [re.compile(p) for p in (comm.get("ai_concept_patterns") or [])]
        self.dedicated_ai_pats = [re.compile(p) for p in (comm.get("dedicated_ai_entities") or [])]
        ulb = comm.get("unknown_lab_breakout") or {}
        self.ulb_param_pat = re.compile(ulb["param_count_pattern"]) if ulb.get("param_count_pattern") else None
        self.ulb_tech_pat = re.compile(ulb["technical_cooccurrence_pattern"]) if ulb.get("technical_cooccurrence_pattern") else None
        self.ulb_standalone_pat = re.compile(ulb["standalone_breakout_pattern"]) if ulb.get("standalone_breakout_pattern") else None

        # Compile security escalation
        sec = rules.get("security_escalation") or {}
        self.sec_trigger_pats = [re.compile(p) for p in (sec.get("trigger_patterns") or [])]
        self.sec_stack_pats = [re.compile(p) for p in (sec.get("production_stack_patterns") or [])]

        # Compile model ID extraction patterns
        dedup = rules.get("deduplication") or {}
        self.model_id_pats = [re.compile(p) for p in (dedup.get("model_id_patterns") or [])]

    def strip_boilerplate(self, text: str) -> str:
        cleaned = text or ""
        for pat in self.boilerplate_pats:
            cleaned = pat.sub(" ", cleaned)
        return cleaned

    def evaluate_body_ai_gate(self, text: str) -> tuple[bool, str]:
        """Two-tier weighted AI gate: >=1 strong AI term OR >=2 distinct medium AI terms."""
        cleaned = self.strip_boilerplate(text)
        strong_hits: list[str] = []
        for pat in self.strong_ai_pats:
            m = pat.search(cleaned)
            if m:
                strong_hits.append(m.group(0).lower())
                return True, f"strong AI match ({strong_hits[0]})"

        medium_hits: set[str] = set()
        for pat in self.medium_ai_pats:
            m = pat.search(cleaned)
            if m:
                medium_hits.add(m.group(0).lower())
                if len(medium_hits) >= 2:
                    return True, f"2+ medium AI matches ({', '.join(sorted(medium_hits)[:3])})"

        return False, f"0 strong, {len(medium_hits)} medium AI matches"

    def evaluate_community_gate(self, title: str, summary: str = "") -> tuple[bool, str]:
        """Megacorp disambiguation + dedicated AI entities + unknown-lab breakout detection."""
        combined = f"{title}\n{summary}".strip()

        # 1. Dedicated AI lab/product passes immediately
        for pat in self.dedicated_ai_pats:
            m = pat.search(combined)
            if m:
                return True, f"dedicated_ai_entity:{m.group(0).lower()}"

        # 2. Unknown-lab breakout rule (e.g., "Neutrino-2 70B open-weights reasoning model")
        if self.ulb_standalone_pat:
            m = self.ulb_standalone_pat.search(combined)
            if m:
                return True, f"unknown_lab_breakout:{m.group(0).lower()}"
        if self.ulb_param_pat and self.ulb_tech_pat:
            pm = self.ulb_param_pat.search(title)
            tm = self.ulb_tech_pat.search(combined)
            if pm and tm:
                return True, f"unknown_lab_breakout:{pm.group(0)}+{tm.group(0).lower()}"

        # 3. Megacorp disambiguation: requires AI concept co-occurrence
        megacorp_hit = None
        for pat in self.megacorp_pats:
            m = pat.search(title)
            if m:
                megacorp_hit = m.group(0).lower()
                break

        ai_concept_hit = None
        for pat in self.ai_concept_pats:
            m = pat.search(combined)
            if m:
                ai_concept_hit = m.group(0).lower()
                break

        if megacorp_hit:
            if ai_concept_hit:
                return True, f"megacorp_ai_cooccurrence:{megacorp_hit}+{ai_concept_hit}"
            return False, f"megacorp_non_ai:{megacorp_hit}_without_ai_concept"

        # 4. General AI concept check (must pass BODY_AI_GATE on title+summary to block vague noise)
        passed_gate, reason = self.evaluate_body_ai_gate(combined)
        if passed_gate:
            return True, f"community_ai_gate:{reason}"

        return False, "community_non_ai"

    def _quarantine(self, item: FeedItem, reason: str, rule_name: str) -> FeedItem:
        item.quarantined = True
        item.quarantine_reason = reason
        item.score_breakdown.append(RuleHit(rule=rule_name, delta=0, reason=f"Quarantined: {reason}"))
        return item

    def score_item(self, item: FeedItem, source: SourceConfig) -> FeedItem:
        """Run hygiene, impact tagging, CVE escalation, structural filters, and additive scoring."""
        item.score_breakdown = []
        item.quarantined = False
        item.quarantine_reason = ""

        # Record any pre-existing protected tags from adapters (e.g., pricing/doc diffs),
        # BEFORE attaching blanket source.tags so source-level tags never rescue off-topic posts!
        adapter_protected_tags = {t for t in item.tags if t in self.protected_tags}

        # Attach source default tags
        for tag in source.tags:
            if tag not in item.tags:
                item.tags.append(tag)

        # Paywall badge (never suppresses)
        if item.is_paywalled and "PAYWALLED_PREVIEW" not in item.tags:
            item.tags.append("PAYWALLED_PREVIEW")

        # 1. Hygiene checks (Lane 1 diff/oracle alerts still require non-empty title)
        if not (item.title or "").strip():
            return self._quarantine(item, "empty_title", "hygiene:empty_title")

        if item.lane != "critical":
            if is_bare_index_url(item.url):
                return self._quarantine(item, f"bare_index_url:{item.url}", "hygiene:bare_index_url")
            pub_dt = parse_datetime(item.published_at)
            if not is_valid_published_date(pub_dt, min_year=self.min_valid_year):
                return self._quarantine(
                    item,
                    f"invalid_or_sentinel_date:{item.published_at}",
                    "hygiene:sentinel_date",
                )
            if item.is_audio_stub:
                return self._quarantine(item, "substack_audio_stub", "hygiene:audio_stub")

        # Build analysis text
        diff_text = "\n".join(h.unified_diff for h in item.diff_hunks)
        title_summary = f"{item.title}\n{item.summary}".strip()
        full_text = f"{title_summary}\n{item.body_text}\n{diff_text}".strip()

        # Extract canonical model IDs
        extracted_ids = extract_model_ids(f"{title_summary}\n{diff_text}", self.model_id_pats)
        for mid in extracted_ids:
            if mid not in item.model_ids:
                item.model_ids.append(mid)

        # 2. Match Impact Rules (title + summary + diff text to avoid buried footnote false boosts)
        impact_search_text = f"{title_summary}\n{diff_text}"
        matched_impacts: list[tuple[str, int]] = []
        for tag, boost, pats in self.impact_rules:
            if any(p.search(impact_search_text) for p in pats):
                if tag not in item.tags:
                    item.tags.append(tag)
                matched_impacts.append((tag, boost))

        # 3. Production-stack Security CVE Escalation (e.g., Rehberger, Thacker -> Lane 1 Critical)
        escalate_cve = bool(source.options.get("escalate_cve_to_critical", False))
        if escalate_cve and item.lane != "critical":
            has_sec_trigger = any(p.search(full_text) for p in self.sec_trigger_pats)
            has_prod_stack = any(p.search(full_text) for p in self.sec_stack_pats)
            if has_sec_trigger and has_prod_stack:
                item.lane = "critical"
                if "SECURITY" not in item.tags:
                    item.tags.append("SECURITY")
                item.score_breakdown.append(
                    RuleHit(
                        rule="escalation:security_cve",
                        delta=35,
                        reason="Production-stack CVE/exploit escalated to Lane 1 Critical",
                    )
                )

        # Check protected impact tags strictly from content-matched impacts, CVE escalation, or adapter diffs
        escalated_security = any(h.rule == "escalation:security_cve" for h in item.score_breakdown)
        content_protected = (
            adapter_protected_tags
            | {tag for tag, _ in matched_impacts if tag in self.protected_tags}
            | ({"SECURITY"} if escalated_security else set())
        )
        has_protected_tag = bool(content_protected)

        # 4. Base & Tier Score
        base = self.base_score_by_lane.get(item.lane, 35)
        score = base
        item.score_breakdown.append(
            RuleHit(rule=f"base:{item.lane}", delta=base, reason=f"Lane baseline ({item.lane})")
        )
        if source.tier and source.tier in self.tier_boost:
            tb = self.tier_boost[source.tier]
            score += tb
            item.score_breakdown.append(
                RuleHit(rule=f"tier:{source.tier}", delta=tb, reason=f"Source tier boost ({source.tier})")
            )

        # Add security escalation delta if already recorded
        for existing_hit in item.score_breakdown:
            if existing_hit.rule == "escalation:security_cve":
                score += existing_hit.delta

        for tag, boost in matched_impacts:
            score += boost
            item.score_breakdown.append(
                RuleHit(rule=f"impact:{tag}", delta=boost, reason=f"Matched {tag} rule")
            )

        # 5. Structural & Per-Source Filters (bypassed ONLY for Lane 1 Critical alerts)
        filt = source.filter or {}
        mode = str(filt.get("mode", "pass_all")).strip().lower()

        if item.lane != "critical":
            # Optional negative title regex
            excl_title_pat = filt.get("exclude_title_regex")
            if excl_title_pat and re.search(str(excl_title_pat), item.title) and not has_protected_tag:
                item.score = score
                return self._quarantine(item, "exclude_title_regex", "filter:exclude_title_regex")

            # Optional URL regex (e.g., METR scoped to /blog/*)
            url_pat = filt.get("url_regex")
            if url_pat and not re.search(str(url_pat), item.url):
                item.score = score
                return self._quarantine(item, f"url_regex_mismatch:{url_pat}", "filter:url_regex")

            # Optional positive title regex (e.g., Zvi Mowshowitz, Azure AI)
            title_pat = filt.get("title_regex")
            if title_pat:
                target_txt = title_summary if filt.get("title_regex_include_summary") else item.title
                if not re.search(str(title_pat), target_txt):
                    item.score = score
                    return self._quarantine(item, "title_regex_mismatch", "filter:title_regex")

            if mode == "category_include":
                allowed = [c.lower() for c in (filt.get("include_categories") or [])]
                match_type = str(filt.get("category_match", "exact")).lower()
                item_cats = [c.lower() for c in item.categories]
                cat_ok = False
                for ic in item_cats:
                    if match_type == "substring":
                        if any(ac in ic for ac in allowed):
                            cat_ok = True
                            break
                    else:
                        if ic in allowed:
                            cat_ok = True
                            break
                # Fallback title regex (e.g. Latent Space `[AINews]` prefix)
                fb_pat = filt.get("fallback_title_regex")
                if not cat_ok and fb_pat and re.search(str(fb_pat), item.title):
                    cat_ok = True
                # Rescue by protected impact tag on official lab feeds only if allowed
                if not cat_ok and filt.get("rescue_on_protected_impact", False) and has_protected_tag:
                    cat_ok = True
                    item.score_breakdown.append(
                        RuleHit(rule="filter:protected_rescue", delta=0, reason="Rescued by protected impact tag")
                    )
                if not cat_ok:
                    item.score = score
                    return self._quarantine(
                        item,
                        f"category_not_included:{item.categories}",
                        "filter:category_include",
                    )

            elif mode == "category_exclude":
                excluded = {c.lower() for c in (filt.get("exclude_categories") or [])}
                item_cats = [c.lower() for c in item.categories]
                if item_cats and all(ic in excluded for ic in item_cats):
                    if has_protected_tag:
                        item.score_breakdown.append(
                            RuleHit(rule="filter:protected_rescue", delta=0, reason="Category exclusion bypassed by protected impact tag")
                        )
                    else:
                        item.score = score
                        return self._quarantine(
                            item,
                            f"category_excluded:{item.categories}",
                            "filter:category_exclude",
                        )

            elif mode == "willison_ai":
                # Simon Willison tags/ai.atom rule: drop "Quoting ..." and short linkblog items
                # unless it is an /entries/ article OR body >= 1800 chars.
                min_chars = int(filt.get("min_body_chars", 1800))
                if item.title.strip().lower().startswith("quoting "):
                    item.score = score
                    return self._quarantine(item, "willison_quoting_drop", "filter:willison_ai")
                body_len = len(item.body_text or item.summary or "")
                is_entry = "/entries/" in item.url.lower()
                if not is_entry and body_len < min_chars:
                    item.score = score
                    return self._quarantine(
                        item,
                        f"willison_short_link:{body_len}<{min_chars}",
                        "filter:willison_ai",
                    )
                item.score_breakdown.append(
                    RuleHit(
                        rule="filter:willison_ai",
                        delta=6,
                        reason=f"Passed Willison gate ({'entry' if is_entry else f'{body_len} chars'})",
                    )
                )
                score += 6

            elif mode == "body_ai_gate":
                passed, reason = self.evaluate_body_ai_gate(f"{title_summary}\n{item.body_text}")
                if not passed:
                    item.score = score
                    return self._quarantine(item, f"body_ai_gate_failed:{reason}", "filter:body_ai_gate")
                item.score_breakdown.append(
                    RuleHit(rule="filter:body_ai_gate", delta=5, reason=f"Passed BODY_AI_GATE: {reason}")
                )
                score += 5

            elif mode == "title_summary_ai_gate":
                passed, reason = self.evaluate_body_ai_gate(title_summary)
                if not passed:
                    item.score = score
                    return self._quarantine(item, f"title_summary_ai_gate_failed:{reason}", "filter:title_summary_ai_gate")
                item.score_breakdown.append(
                    RuleHit(rule="filter:title_summary_ai_gate", delta=5, reason=f"Passed title/summary AI gate: {reason}")
                )
                score += 5

            elif mode == "community_gate":
                passed, reason = self.evaluate_community_gate(item.title, item.summary)
                if not passed:
                    item.score = score
                    return self._quarantine(item, reason, "filter:community_gate")
                item.score_breakdown.append(
                    RuleHit(rule="filter:community_gate", delta=8, reason=f"Passed community gate: {reason}")
                )
                score += 8

        # 6. Noise Penalties (ALWAYS bypassed for Lane 1 Critical OR protected impact tags!)
        exempt_podcast = bool(source.options.get("exempt_podcast_penalty", False))
        for np in self.noise_penalties:
            if np["respect_exempt_podcast"] and exempt_podcast:
                continue
            if np["pattern"].search(title_summary):
                if item.lane == "critical" or has_protected_tag:
                    item.score_breakdown.append(
                        RuleHit(
                            rule=f"noise_bypassed:{np['name']}",
                            delta=0,
                            reason="Noise penalty overridden by Lane 1 / protected impact tag",
                        )
                    )
                else:
                    pen = np["penalty"]
                    score -= pen
                    item.score_breakdown.append(
                        RuleHit(
                            rule=f"noise:{np['name']}",
                            delta=-pen,
                            reason=f"Matched PR/marketing noise pattern ({np['name']})",
                        )
                    )

        # Community points / upvotes bonus (if provided by HN/HF Papers)
        points = item.raw_metadata.get("points") or item.raw_metadata.get("upvotes")
        if isinstance(points, (int, float)) and points > 0:
            pts_boost = min(int(points // 50) * 3, 24)
            if pts_boost > 0:
                score += pts_boost
                item.score_breakdown.append(
                    RuleHit(rule="signal:community_points", delta=pts_boost, reason=f"Community score ({int(points)})")
                )

        item.score = score

        # 7. Final Threshold Check (Lane 1 Critical can NEVER be suppressed)
        if item.lane != "critical":
            min_score = self.min_score_by_lane.get(item.lane, 25)
            if item.score < min_score:
                return self._quarantine(
                    item,
                    f"score_below_threshold:{item.score}<{min_score}",
                    "threshold:min_score",
                )

        return item
