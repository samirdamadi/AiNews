"""Golden regression tests for Stage 4 3-Tier Deduplication & Non-Suppressive Analysis Pills."""

from __future__ import annotations

from pathlib import Path

from crawler.config_loader import load_rules
from crawler.dedup import DeduplicationEngine
from crawler.models import DiffHunk, FeedItem
from crawler.text_utils import canonicalize_url

RULES = load_rules(Path(__file__).resolve().parent.parent / "config" / "rules.yaml")
DEDUPER = DeduplicationEngine(RULES)


def _item(
    item_id: str,
    *,
    title: str,
    url: str,
    source_id: str,
    source_name: str,
    entity: str,
    entity_type: str = "organization",
    tier: str = "official_lab",
    lane: str = "models_labs",
    published_at: str = "2026-12-20T12:00:00Z",
    tags: list[str] | None = None,
    model_ids: list[str] | None = None,
    score: int = 80,
    diff_hunks: list[DiffHunk] | None = None,
) -> FeedItem:
    return FeedItem(
        id=item_id,
        title=title,
        url=url,
        canonical_url=canonicalize_url(url),
        source_id=source_id,
        source_name=source_name,
        entity=entity,
        entity_type=entity_type,
        tier=tier,
        lane=lane,
        published_at=published_at,
        discovered_at=published_at,
        tags=list(tags or []),
        model_ids=list(model_ids or []),
        score=score,
        diff_hunks=list(diff_hunks or []),
    )


def test_tier1_canonical_url_strips_utm_and_md_variants():
    a = _item(
        "a",
        title="OpenAI Prompt Caching Pricing",
        url="https://developers.openai.com/api/docs/guides/prompt-caching.md",
        source_id="openai_docs_watch",
        source_name="OpenAI Docs",
        entity="OpenAI",
        tier="first_party_doc",
        lane="critical",
        score=140,
    )
    b = _item(
        "b",
        title="Prompt caching guide",
        url="https://www.developers.openai.com/api/docs/guides/prompt-caching?utm_source=hn&ref=front",
        source_id="comm_hn_algolia",
        source_name="Hacker News",
        entity="Hacker News",
        entity_type="community",
        lane="community",
        score=60,
    )
    out = DEDUPER.deduplicate([b, a])
    assert len(out) == 1
    assert out[0].id == "a"
    assert out[0].score == 155  # +15 corroboration bonus
    assert len(out[0].corroborations) == 1


def test_tier2_merges_doc_diff_pricing_oracle_and_hn_into_single_critical_card():
    doc_diff = _item(
        "doc",
        title="OpenAI Prompt Caching Guide changed: Pricing and TTL",
        url="https://developers.openai.com/api/docs/guides/prompt-caching.md#pricing-and-ttl",
        source_id="openai_docs_watch",
        source_name="OpenAI Docs",
        entity="OpenAI",
        tier="first_party_doc",
        lane="critical",
        tags=["COST_CACHE_BILLING"],
        model_ids=["gpt-5.6"],
        score=150,
        diff_hunks=[DiffHunk(section="Pricing and TTL", anchor="pricing-and-ttl", unified_diff="+ 1.25x surcharge")],
    )
    oracle = _item(
        "oracle",
        title="OpenAI cache pricing changed for GPT-5.6 (cache_write_mtok)",
        url="https://developers.openai.com/api/docs/pricing",
        source_id="oracle_genai_prices",
        source_name="genai-prices v3",
        entity="OpenAI",
        tier="oracle",
        lane="critical",
        tags=["COST_CACHE_BILLING"],
        model_ids=["gpt-5.6"],
        published_at="2026-12-20T18:00:00Z",
        score=145,
        diff_hunks=[DiffHunk(section="genai-prices v3: openai/gpt-5.6", anchor="", unified_diff="+ cache_write_mtok: 2.5")],
    )
    hn = _item(
        "hn",
        title="GPT-5.6 prompt caching now charges 1.25x write surcharge",
        url="https://news.ycombinator.com/item?id=99999",
        source_id="comm_hn_algolia",
        source_name="Hacker News",
        entity="Hacker News",
        entity_type="community",
        lane="community",
        tags=["COST_CACHE_BILLING"],
        model_ids=["gpt-5.6"],
        published_at="2026-12-21T02:00:00Z",
        score=65,
    )

    out = DEDUPER.deduplicate([hn, oracle, doc_diff])
    assert len(out) == 1
    card = out[0]
    assert card.id == "doc"
    assert len(card.corroborations) == 2
    assert len(card.diff_hunks) == 2  # Preserves both doc diff and oracle diff hunks!
    assert card.score == 150 + 30  # +15 * 2 independent confirming sources


def test_tier3_collapses_duplicate_hn_threads_within_48h():
    t1 = _item(
        "hn1",
        title="DeepSeek V4.1 open-weight reasoning model released with 1M context",
        url="https://api-docs.deepseek.com/updates",
        source_id="comm_hn_algolia",
        source_name="Hacker News",
        entity="Hacker News",
        entity_type="community",
        lane="community",
        score=72,
    )
    t2 = _item(
        "hn2",
        title="DeepSeek V4.1 open-weight reasoning model benchmarks and 1M context review",
        url="https://news.ycombinator.com/item?id=88888",
        source_id="comm_hn_algolia",
        source_name="Hacker News",
        entity="Hacker News",
        entity_type="community",
        lane="community",
        published_at="2026-12-20T20:00:00Z",
        score=55,
    )
    out = DEDUPER.deduplicate([t1, t2])
    assert len(out) == 1
    assert out[0].id == "hn1"
    assert len(out[0].corroborations) == 1


def test_voices_and_eval_collectives_attach_as_analysis_pills_without_suppression():
    """Stage 4.4: Voices & METR evaluations attach to official release card AND keep standalone cards!"""
    release = _item(
        "rel",
        title="Introducing GPT-6.3 Astra",
        url="https://openai.com/index/gpt-6-3-astra/",
        source_id="openai_news_rss",
        source_name="OpenAI News",
        entity="OpenAI",
        entity_type="organization",
        tier="official_lab",
        lane="models_labs",
        tags=["NEW_MODEL"],
        model_ids=["gpt-6.3-astra"],
        score=95,
    )
    raschka = _item(
        "raschka",
        title="Architecture Deep Dive: GPT-6.3 Astra vs Qwen4",
        url="https://sebastianraschka.com/blog/2026/gpt-63-astra.html",
        source_id="voice_sebastian_raschka",
        source_name="Sebastian Raschka",
        entity="Sebastian Raschka",
        entity_type="person",
        tier="1B",
        lane="voices",
        tags=["NEW_MODEL", "RESEARCH"],
        model_ids=["gpt-6.3-astra"],
        published_at="2026-12-21T10:00:00Z",
        score=82,
    )
    metr = _item(
        "metr",
        title="METR Frontier Autonomy Assessment of GPT-6.3 Astra",
        url="https://metr.org/blog/2026-12-21-gpt-63-astra/",
        source_id="collective_metr",
        source_name="METR",
        entity="METR",
        entity_type="collective",
        tier="eval_collective",
        lane="models_labs",
        tags=["EVAL_BENCHMARK", "NEW_MODEL"],
        model_ids=["gpt-6.3-astra"],
        published_at="2026-12-21T14:00:00Z",
        score=88,
    )

    out = DEDUPER.deduplicate([release, raschka, metr])
    ids = {it.id for it in out}
    # ALL THREE standalone cards are preserved!
    assert ids == {"rel", "raschka", "metr"}

    rel_card = next(it for it in out if it.id == "rel")
    analysis_entities = {a.entity for a in rel_card.analysis_links}
    assert analysis_entities == {"Sebastian Raschka", "METR"}


def test_distinct_critical_diffs_and_pricing_models_never_collapse_and_hn_pill_uses_hn_url():
    """Regressions:
    1. Sequential doc diffs on same page or two pricing models on same vendor URL must stay distinct.
    2. When HN links directly to the official article URL, its corroboration pill must link to hn_url.
    """
    diff_mon = _item(
        "diff_mon",
        title="OpenAI Prompt Caching Guide changed: Pricing and TTL",
        url="https://developers.openai.com/api/docs/guides/prompt-caching.md#pricing",
        source_id="openai_docs_watch",
        source_name="OpenAI Docs (Prompt Caching)",
        entity="OpenAI",
        tier="first_party_doc",
        lane="critical",
        tags=["COST_CACHE_BILLING"],
        model_ids=["gpt-5.6"],
        score=160,
        diff_hunks=[DiffHunk(section="Pricing", anchor="pricing", unified_diff="+ 1.25x")],
    )
    diff_mon.canonical_url = "https://developers.openai.com/api/docs/guides/prompt-caching#diff-aaa111"

    diff_wed = _item(
        "diff_wed",
        title="OpenAI Prompt Caching Guide changed: Request structure",
        url="https://developers.openai.com/api/docs/guides/prompt-caching.md#request-structure",
        source_id="openai_docs_watch",
        source_name="OpenAI Docs (Prompt Caching)",
        entity="OpenAI",
        tier="first_party_doc",
        lane="critical",
        published_at="2026-12-21T12:00:00Z",
        tags=["COST_CACHE_BILLING"],
        model_ids=["gpt-6.2"],
        score=140,
        diff_hunks=[DiffHunk(section="Request structure", anchor="request-structure", unified_diff="+ instructions uncached")],
    )
    diff_wed.canonical_url = "https://developers.openai.com/api/docs/guides/prompt-caching#diff-bbb222"

    # Two distinct LiteLLM deprecations on the same day sharing fallback pricing URL
    dep1 = _item(
        "dep1",
        title="OpenAI deprecation scheduled: gpt-4o (2027-03-01)",
        url="https://developers.openai.com/api/docs/deprecations",
        source_id="oracle_litellm_prices",
        source_name="LiteLLM Registry",
        entity="OpenAI",
        tier="oracle",
        lane="critical",
        tags=["BREAKING_DEPRECATION"],
        model_ids=["gpt-4o"],
        score=150,
    )
    dep1.canonical_url = "https://developers.openai.com/api/docs/deprecations#oracle-dep1"

    dep2 = _item(
        "dep2",
        title="OpenAI deprecation scheduled: gpt-4-turbo (2027-03-01)",
        url="https://developers.openai.com/api/docs/deprecations",
        source_id="oracle_litellm_prices",
        source_name="LiteLLM Registry",
        entity="OpenAI",
        tier="oracle",
        lane="critical",
        tags=["BREAKING_DEPRECATION"],
        model_ids=["gpt-4-turbo"],
        score=150,
    )
    dep2.canonical_url = "https://developers.openai.com/api/docs/deprecations#oracle-dep2"

    out_crit = DEDUPER.deduplicate([diff_mon, diff_wed, dep1, dep2])
    assert {it.id for it in out_crit} == {"diff_mon", "diff_wed", "dep1", "dep2"}

    # HN pointing directly to the official blog URL must still attach its HN discussion URL pill!
    lab_post = _item(
        "lab",
        title="Introducing GPT-6.3 Astra",
        url="https://openai.com/index/gpt-6-3-astra/",
        source_id="openai_news_rss",
        source_name="OpenAI News",
        entity="OpenAI",
        tier="official_lab",
        lane="models_labs",
        score=95,
    )
    hn_same_url = _item(
        "hn_same",
        title="Introducing GPT-6.3 Astra",
        url="https://openai.com/index/gpt-6-3-astra/",
        source_id="comm_hn_algolia",
        source_name="Hacker News",
        entity="Hacker News",
        entity_type="community",
        lane="community",
        score=60,
    )
    hn_same_url.raw_metadata["hn_url"] = "https://news.ycombinator.com/item?id=424242"

    out_hn = DEDUPER.deduplicate([lab_post, hn_same_url])
    assert len(out_hn) == 1
    assert len(out_hn[0].corroborations) == 1
    assert out_hn[0].corroborations[0].url == "https://news.ycombinator.com/item?id=424242"
