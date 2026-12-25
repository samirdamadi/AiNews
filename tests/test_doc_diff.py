"""Golden regression tests for Stage 2 Semantic Doc-Diff Engine."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from crawler.config_loader import load_rules
from crawler.doc_diff import SemanticDocDiffer, extract_markdown_changelog_entries

RULES = load_rules(Path(__file__).resolve().parent.parent / "config" / "rules.yaml")


def test_golden_gpt56_prompt_caching_surcharge_detected():
    """Golden fixture: GPT-5.6 introduces 1.25x/2.5x cache-write surcharge & explicit mode."""
    old_doc = """---
title: Prompt caching
updated: 2026-06-01
---
# Prompt caching

## Pricing and TTL

Cached prompt reads receive a 75% discount. Cache writes have no additional fee.
Default retention is 5-10 minutes of inactivity.
"""
    new_doc = """---
title: Prompt caching
updated: 2026-07-09
---
# Prompt caching

## Pricing and TTL

Starting with GPT-5.6, cache writes incur a 1.25× surcharge for the default 30m TTL,
and a 2.5× surcharge for extended 12h retention.
Use `prompt_cache_options.mode: explicit` to set explicit cache breakpoints.
"""
    differ = SemanticDocDiffer(RULES)
    hunks = differ.diff_documents(differ.normalize(old_doc), differ.normalize(new_doc))

    assert len(hunks) == 1
    hunk = hunks[0]
    assert hunk.section == "Pricing and TTL"
    assert hunk.anchor == "pricing-and-ttl"
    assert "NUMERIC_RATE_TABLE" in hunk.triggers
    assert "API_SURFACE" in hunk.triggers
    assert "BEHAVIORAL_BILLING" in hunk.triggers
    assert "1.25×" in hunk.unified_diff
    assert "prompt_cache_options.mode: explicit" in hunk.unified_diff


def test_golden_gpt62_instructions_behavioral_prose_billing_trap():
    """Golden fixture: pure prose billing trap (zero $ numbers) caught via API + behavioral markers."""
    old_doc = """# Prompt caching

## Request structure

Top-level `instructions` are placed at the start of the prompt prefix and included in cached tokens.
"""
    new_doc = """# Prompt caching

## Request structure

> **Important:** Starting with GPT-6.2, top-level `instructions` are appended after `input`
> beyond cache breakpoints and billed at full uncached rates unless moved into an initial
> `developer` message.
"""
    differ = SemanticDocDiffer(RULES)
    hunks = differ.diff_documents(differ.normalize(old_doc), differ.normalize(new_doc))

    assert len(hunks) == 1
    assert "API_SURFACE" in hunks[0].triggers
    assert "BEHAVIORAL_BILLING" in hunks[0].triggers
    assert "instructions" in hunks[0].unified_diff
    assert "uncached" in hunks[0].unified_diff


def test_cosmetic_and_volatile_wrapper_edits_suppressed():
    """Mintlify frontmatter, 'Last updated:', 'Copy page', whitespace, and pure typo edits cause ZERO alerts."""
    old_doc = """---
title: Prompt caching
lastUpdated: 2026-12-01
---
Last updated: December 1, 2026
Copy page
<!-- build-sha: 1111 -->
# Overview

Welcome to our developer documentation! We hope you enjoy building with our platform.
Was this page helpful?
"""
    new_doc = """---
title: Prompt caching
lastUpdated: 2026-12-25
---
Last updated: December 25, 2026
Copy page
<!-- build-sha: 9999 -->
# Overview

Welcome to our developer documentation. We truly hope you enjoy building cool apps on our platform!
Was this page helpful?
"""
    differ = SemanticDocDiffer(RULES)
    hunks = differ.diff_documents(differ.normalize(old_doc), differ.normalize(new_doc))
    assert hunks == []


def test_code_fence_comments_not_treated_as_headings():
    old_doc = """# Caching

## Example

```python
# Initialize client
x = 1
```
"""
    new_doc = """# Caching

## Example

```python
# Initialize client cleanly
x = 1
```
"""
    differ = SemanticDocDiffer(RULES)
    hunks = differ.diff_documents(differ.normalize(old_doc), differ.normalize(new_doc))
    assert hunks == []


def test_html_doc_diff_catches_alibaba_free_quota_removal():
    old_html = """<html><body><main>
    <h1>Removed Free Quotas</h1>
    <h2>Qwen-Max</h2>
    <table><tr><th>Model</th><th>Free Quota</th></tr><tr><td>qwen-max</td><td>1,000,000 tokens</td></tr></table>
    </main></body></html>"""
    new_html = """<html><body><main>
    <h1>Removed Free Quotas</h1>
    <h2>Qwen-Max</h2>
    <table><tr><th>Model</th><th>Free Quota</th></tr><tr><td>qwen-max</td><td>0 tokens (removed Jan 2027)</td></tr></table>
    </main></body></html>"""
    differ = SemanticDocDiffer(RULES)
    hunks = differ.diff_documents(
        differ.normalize(old_html, fmt="html"),
        differ.normalize(new_html, fmt="html"),
    )
    assert len(hunks) == 1
    assert "NUMERIC_RATE_TABLE" in hunks[0].triggers
    assert "BEHAVIORAL_BILLING" in hunks[0].triggers
    assert "removed Jan 2027" in hunks[0].unified_diff


def test_year_aware_changelog_extraction():
    md = """# Release Notes

## 2026

### Dec 18
Launched Grok 4.2 with native prompt caching.

### Jul 9
Added explicit prompt caching controls for GPT-5.6.

## 2025

### Nov 2
Legacy endpoint released.
"""
    entries = extract_markdown_changelog_entries(
        md,
        "https://docs.grok.com/developers/release-notes.md",
        max_entries=5,
        year_aware=True,
    )
    assert len(entries) == 3
    assert entries[0]["published_at"].startswith("2026-12-18")
    assert entries[1]["published_at"].startswith("2026-07-09")
    assert entries[2]["published_at"].startswith("2025-11-02")
    assert "#dec-18" in entries[0]["url"]


def test_changelog_extraction_google_anchors_deepseek_containers_xai_months_and_minimax_dots():
    now_ref = datetime(2026, 12, 25, 0, 0, tzinfo=timezone.utc)

    # 1. Google AI Studio `{#anchor}` syntax must NOT leak `{12-18-2026}` into title
    google_md = """# Release notes

## December 18, 2026 {#12-18-2026}

* **Gemini Helium (`gemini-helium`) generally available (GA)**: Released Gemini Helium with 1M context.
"""
    g_entries = extract_markdown_changelog_entries(
        google_md, "https://aistudio.google.com/docs/changelog.md", now_dt=now_ref
    )
    assert len(g_entries) == 1
    assert "Gemini Helium" in g_entries[0]["title"]
    assert "{12-18-2026}" not in g_entries[0]["title"]
    assert g_entries[0]["url"].endswith("#12-18-2026")

    # 2. DeepSeek parent date container `## Date: 2026-12-14` -> `### Child Heading`
    deepseek_md = """# Change Log

## Date: 2026-12-14

### DeepSeek-V4.1-Flash-1214 Update

DeepSeek V4.1 Flash was jointly trained and improves coding benchmarks.
"""
    ds_entries = extract_markdown_changelog_entries(
        deepseek_md, "https://api-docs.deepseek.com/updates.md", now_dt=now_ref
    )
    assert len(ds_entries) == 1
    assert ds_entries[0]["title"] == "DeepSeek-V4.1-Flash-1214 Update"
    assert ds_entries[0]["published_at"] == "2026-12-14T00:00:00Z"

    # 3. xAI month-only containers `## December` / `## November` -> `### Child Heading`
    xai_md = """# Release notes

## December

### Ramp limits

Sudden sharp increases in usage on a model can return a `429` with code `slow_down`.

## November

### grok-build-0.1 end of life

`grok-build-0.1` reached end of life on November 19, 2026 and is no longer served.
"""
    x_entries = extract_markdown_changelog_entries(
        xai_md, "https://docs.grok.com/developers/release-notes.md", year_aware=True, now_dt=now_ref
    )
    assert len(x_entries) == 2
    assert x_entries[0]["title"] == "Ramp limits"
    assert x_entries[0]["published_at"] == "2026-12-01T00:00:00Z"
    assert x_entries[1]["title"] == "grok-build-0.1 end of life"
    assert x_entries[1]["published_at"] == "2026-11-19T00:00:00Z"

    # 4. MiniMax abbreviated month with period (`Dec. 3, 2026`)
    minimax_md = """# Models

#### Dec. 3, 2026

> [card] [MiniMax M4](https://www.minimax.io/blog/m4)
"""
    mm_entries = extract_markdown_changelog_entries(
        minimax_md, "https://platform.minimax.io/docs/release-notes/models.md", now_dt=now_ref
    )
    assert len(mm_entries) == 1
    assert "MiniMax M4" in mm_entries[0]["title"]
    assert mm_entries[0]["published_at"] == "2026-12-03T00:00:00Z"

    # 5. Year-boundary future clamp: `### Dec 20` parsed on Jan 2, 2027 must resolve to Dec 20, 2026
    jan_ref = datetime(2027, 1, 2, 0, 0, tzinfo=timezone.utc)
    rollover_md = "# Updates\n\n### Dec 20\nReleased new caching tier.\n"
    r_entries = extract_markdown_changelog_entries(rollover_md, "https://example.com/cl.md", now_dt=jan_ref)
    assert len(r_entries) == 1
    assert r_entries[0]["published_at"] == "2026-12-20T00:00:00Z"
