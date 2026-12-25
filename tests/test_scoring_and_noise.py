"""Golden regression tests for Stage 3 Scoring, Filters, BODY_AI_GATE, Hygiene & Escalation."""

from __future__ import annotations

from pathlib import Path

from crawler.config_loader import load_rules, load_sources
from crawler.models import FeedItem, SourceConfig
from crawler.scoring import ScoringEngine
from crawler.text_utils import canonicalize_url

ROOT = Path(__file__).resolve().parent.parent
RULES = load_rules(ROOT / "config" / "rules.yaml")
SOURCES_BY_ID = {s.id: s for s in load_sources(ROOT / "config" / "sources.yaml")}
SCORER = ScoringEngine(RULES)


def _mk_item(
    source: SourceConfig,
    title: str,
    *,
    url: str = "https://example.com/posts/test-1",
    summary: str = "",
    body_text: str = "",
    published_at: str = "2026-12-20T12:00:00Z",
    categories: list[str] | None = None,
    is_paywalled: bool = False,
    is_audio_stub: bool = False,
) -> FeedItem:
    return FeedItem(
        id="item_1",
        title=title,
        url=url,
        canonical_url=canonicalize_url(url),
        source_id=source.id,
        source_name=source.name,
        entity=source.entity,
        entity_type=source.entity_type,
        tier=source.tier,
        lane=source.lane,
        published_at=published_at,
        discovered_at="2026-12-20T12:05:00Z",
        summary=summary,
        body_text=body_text,
        categories=categories or [],
        is_paywalled=is_paywalled,
        is_audio_stub=is_audio_stub,
    )


def test_openai_rss_fluff_excluded_while_research_and_billing_pass():
    src = SOURCES_BY_ID["openai_news_rss"]

    fluff = _mk_item(
        src,
        "How Acme Bakery uses ChatGPT — a customer story",
        url="https://openai.com/index/acme-bakery/",
        categories=["Story"],
    )
    res_fluff = SCORER.score_item(fluff, src)
    assert res_fluff.quarantined is True

    research = _mk_item(
        src,
        "Introducing GPT-6.3 Astra for multimodal reasoning",
        url="https://openai.com/index/gpt-6-3-astra/",
        categories=["Research", "Product"],
    )
    res_research = SCORER.score_item(research, src)
    assert res_research.quarantined is False
    assert "NEW_MODEL" in res_research.tags
    assert "gpt-6.3-astra" in res_research.model_ids

    # Even if categorized under an excluded category AND containing PR words ("case study"),
    # protected COST_CACHE_BILLING tag rescues and overrides noise penalties!
    billing_rescue = _mk_item(
        src,
        "Case study: Migrating to GPT-5.6 prompt caching 1.25× write surcharge",
        url="https://openai.com/index/prompt-caching-migration/",
        categories=["Story"],
    )
    res_rescue = SCORER.score_item(billing_rescue, src)
    assert res_rescue.quarantined is False
    assert "COST_CACHE_BILLING" in res_rescue.tags
    assert any(h.rule.startswith("noise_bypassed:") for h in res_rescue.score_breakdown)


def test_dwarkesh_body_ai_gate_blocks_history_and_exempts_podcast_penalty():
    src = SOURCES_BY_ID["voice_dwarkesh_patel"]

    history = _mk_item(
        src,
        "Why the Roman Empire Fell — Interview with Historian",
        summary="A deep dive into late Roman taxation, legions, and civic alignment.",
        body_text=(
            "We discuss grain doles, consular model politics, and imperial agents across Gaul. "
            "Thanks for reading! Sponsored by OpenAI."  # Boilerplate stripped before gate!
        ),
    )
    res_hist = SCORER.score_item(history, src)
    assert res_hist.quarantined is True
    assert "body_ai_gate_failed" in res_hist.quarantine_reason

    ai_interview = _mk_item(
        src,
        "Dario Amodei — Podcast Episode on Claude Scaling & RLHF",
        summary="Full interview on Anthropic, frontier model safety, and post-training compute.",
        body_text="We talk about Claude, Anthropic, RLHF, and reasoning models.",
    )
    res_ai = SCORER.score_item(ai_interview, src)
    assert res_ai.quarantined is False
    # Dwarkesh is exempt from the generic podcast_episode noise penalty
    assert not any(h.rule == "noise:podcast_episode" for h in res_ai.score_breakdown)


def test_body_ai_gate_rejects_ambiguous_standalone_words_and_passes_two_medium_terms():
    # Standalone words (model, agent, token, alignment, prompt) must NOT pass
    passed_ambig, _ = SCORER.evaluate_body_ai_gate(
        "My business model as a travel agent uses token wheel alignment and a prompt reply."
    )
    assert passed_ambig is False

    # 2 distinct medium terms pass
    passed_med, reason = SCORER.evaluate_body_ai_gate(
        "Comparing quantization and distillation strategies for open-weights language models."
    )
    assert passed_med is True
    assert "medium" in reason


def test_simon_willison_rule_drops_quoting_and_short_links_keeps_launches():
    src = SOURCES_BY_ID["voice_simon_willison"]

    quoting = _mk_item(
        src,
        "Quoting Sam Altman on AI agents",
        url="https://simonwillison.net/2026/Dec/20/quoting-sam/",
        body_text="x" * 3000,
    )
    assert SCORER.score_item(quoting, src).quarantined is True

    short_link = _mk_item(
        src,
        "Interesting link about LLM evals",
        url="https://simonwillison.net/2026/Dec/20/short-link/",
        body_text="Brief 200 char note about a blog post.",
    )
    assert SCORER.score_item(short_link, src).quarantined is True

    entry_launch = _mk_item(
        src,
        "First impressions of GPT-6.3 Astra",
        url="https://simonwillison.net/entries/2026/Dec/20/gpt-63-astra/",
        body_text="Hands-on test of GPT-6.3 Astra.",
    )
    assert SCORER.score_item(entry_launch, src).quarantined is False

    long_note = _mk_item(
        src,
        "Testing GLM-5.4 locally",
        url="https://simonwillison.net/2026/Dec/20/glm-54/",
        body_text="Detailed benchmark writeup on GLM-5.4. " * 100,
    )
    assert SCORER.score_item(long_note, src).quarantined is False


def test_zvi_strict_regex_filters_non_ai_posts():
    src = SOURCES_BY_ID["voice_zvi_mowshowitz"]

    ai_digest = _mk_item(src, "AI #142: GPT-6.3 Astra and Prompt Caching Costs")
    assert SCORER.score_item(ai_digest, src).quarantined is False

    sys_card = _mk_item(src, "Claude 5.6 System Card Analysis")
    assert SCORER.score_item(sys_card, src).quarantined is False

    other = _mk_item(src, "Monthly Linkpost and Board Game Reviews")
    assert SCORER.score_item(other, src).quarantined is True


def test_security_cve_escalation_to_critical_lane():
    rehberger = SOURCES_BY_ID["voice_johann_rehberger"]
    thacker = SOURCES_BY_ID["voice_joseph_thacker"]

    cve_post = _mk_item(
        rehberger,
        "CVE-2026-44102: Prompt injection data exfiltration in Claude MCP server",
        body_text="Demonstrating live data exfiltration via malicious MCP tool descriptions in Anthropic Claude.",
    )
    res_cve = SCORER.score_item(cve_post, rehberger)
    assert res_cve.quarantined is False
    assert res_cve.lane == "critical"
    assert "SECURITY" in res_cve.tags

    # Non-AI personal post on Joseph Thacker filtered out by category_include
    personal = _mk_item(
        thacker,
        "Reflections on fatherhood",
        categories=["parenting"],
        body_text="Family thoughts.",
    )
    assert SCORER.score_item(personal, thacker).quarantined is True

    # Non-CVE AI post stays in voices
    ai_sec = _mk_item(
        thacker,
        "Thoughts on AI red teaming methodologies",
        categories=["ai"],
        body_text="General best practices for evaluating defensive tooling.",
    )
    res_sec = SCORER.score_item(ai_sec, thacker)
    assert res_sec.quarantined is False
    assert res_sec.lane == "voices"


def test_hn_megacorp_disambiguation_and_unknown_lab_breakout():
    hn = SOURCES_BY_ID["comm_hn_algolia"]

    # Megacorp hardware noise -> DROPPED
    glasses = _mk_item(hn, "Meta glasses banned in university exam halls")
    res_glasses = SCORER.score_item(glasses, hn)
    assert res_glasses.quarantined is True
    assert "megacorp_non_ai" in res_glasses.quarantine_reason

    # Megacorp + AI concept -> KEPT
    meta_ai = _mk_item(hn, "Meta releases Muse Spark open-weight LLM with 1M context window")
    assert SCORER.score_item(meta_ai, hn).quarantined is False

    # Unknown lab breakout (e.g. Neutrino-2 70B reasoning weights) -> KEPT
    breakout = _mk_item(hn, "Neutrino-2 70B open-weights reasoning model released under Apache 2.0")
    res_breakout = SCORER.score_item(breakout, hn)
    assert res_breakout.quarantined is False
    assert any("unknown_lab_breakout" in h.reason for h in res_breakout.score_breakdown)


def test_hygiene_hugo_sentinel_date_bare_index_audio_stub_and_paywall_badge():
    src = SOURCES_BY_ID["voice_nathan_lambert"]

    # Hugo year < 2000 sentinel -> quarantined
    sentinel = _mk_item(src, "FAQ", published_at="0001-01-01T00:00:00Z")
    res_sent = SCORER.score_item(sentinel, src)
    assert res_sent.quarantined is True
    assert "sentinel" in res_sent.quarantine_reason

    # Bare /blog/ index URL -> quarantined
    bare = _mk_item(src, "Blog Home", url="https://example.com/blog/")
    assert SCORER.score_item(bare, src).quarantined is True

    # Substack audio stub -> quarantined
    audio = _mk_item(src, "Post-training deep dive (Audio)", is_audio_stub=True)
    assert SCORER.score_item(audio, src).quarantined is True

    # Paywalled preview -> NOT suppressed, receives PAYWALLED_PREVIEW tag
    paywalled = _mk_item(src, "DeepSeek V4.1 RLVR architecture breakdown", is_paywalled=True)
    res_pw = SCORER.score_item(paywalled, src)
    assert res_pw.quarantined is False
    assert "PAYWALLED_PREVIEW" in res_pw.tags

    # Official lab fluff ("tips and prompts") must actually drop below models_labs threshold
    g_src = SOURCES_BY_ID["google_ai_blog"]
    fluff_tips = _mk_item(g_src, "70 of our most helpful tips and prompts of 2026")
    res_tips = SCORER.score_item(fluff_tips, g_src)
    assert res_tips.quarantined is True
    assert "score_below_threshold" in res_tips.quarantine_reason


def test_inflected_impact_breakout_and_security_regexes_match_real_english():
    """Regression: inflected terms (removed/changed/updated/reduced/fine-tuned/exfiltration) must match."""
    qwen = SOURCES_BY_ID["qwen_docs_watch"]
    for title in (
        "Free quota removed for Qwen-Max",
        "Free tier changed for Batch API",
        "Rate limits updated for GPT-5",
        "Rate limit reduced on tier 1",
    ):
        scored = SCORER.score_item(_mk_item(qwen, title), qwen)
        assert "COST_CACHE_BILLING" in scored.tags, f"Expected COST_CACHE_BILLING for {title!r}"

    hn = SOURCES_BY_ID["comm_hn_algolia"]
    ft_breakout = SCORER.score_item(
        _mk_item(hn, "Neutrino-3 70B fine-tuned on synthetic math data"),
        hn,
    )
    assert ft_breakout.quarantined is False
    assert any("unknown_lab_breakout" in h.reason for h in ft_breakout.score_breakdown)

    rehberger = SOURCES_BY_ID["voice_johann_rehberger"]
    exfil = SCORER.score_item(
        _mk_item(
            rehberger,
            "Prompt injection exfiltration in Claude MCP",
            body_text="Step-by-step reproduction against Anthropic Claude MCP.",
        ),
        rehberger,
    )
    assert exfil.lane == "critical"
    assert "SECURITY" in exfil.tags
