"""Golden regression tests for Layer A Pricing & Deprecation Oracles."""

from __future__ import annotations

from pathlib import Path

from crawler.config_loader import load_rules
from crawler.pricing_diff import (
    diff_genai_prices,
    diff_litellm_prices,
    diff_openrouter_models,
    extract_genai_prices_snapshot,
    extract_litellm_snapshot,
    extract_openrouter_snapshot,
)

RULES = load_rules(Path(__file__).resolve().parent.parent / "config" / "rules.yaml")


def test_genai_prices_v3_catches_cache_write_surcharge_and_ignores_tiny_jitter():
    old_raw = {
        "units": {},
        "providers": [
            {
                "id": "openai",
                "name": "OpenAI",
                "pricing_urls": ["https://developers.openai.com/api/docs/pricing"],
                "models": [
                    {
                        "id": "gpt-5.6",
                        "name": "GPT-5.6",
                        "context_window": 400000,
                        "prices": {"input_mtok": 2.0, "output_mtok": 10.0, "cache_read_mtok": 0.5},
                    },
                    {
                        "id": "gpt-5-mini",
                        "name": "GPT-5 Mini",
                        "context_window": 400000,
                        "prices": {"input_mtok": 0.25, "output_mtok": 2.0},
                    },
                ],
            },
            {
                "id": "random-reseller",
                "name": "Reseller",
                "models": [{"id": "foo", "prices": {"input_mtok": 9.9}}],
            },
        ],
    }
    new_raw = {
        "units": {},
        "providers": [
            {
                "id": "openai",
                "name": "OpenAI",
                "pricing_urls": ["https://developers.openai.com/api/docs/pricing"],
                "models": [
                    {
                        "id": "gpt-5.6",
                        "name": "GPT-5.6",
                        "context_window": 400000,
                        "price_comments": "1.25x cache write surcharge; see prompt-caching guide.",
                        "prices": {
                            "input_mtok": 2.0,
                            "output_mtok": 10.0,
                            "cache_read_mtok": 0.5,
                            "cache_write_mtok": 2.5,
                        },
                    },
                    {
                        "id": "gpt-5-mini",
                        "name": "GPT-5 Mini",
                        "context_window": 400000,
                        # 0.4% tiny jitter (< 1%) must NOT trigger noise alert
                        "prices": {"input_mtok": 0.251, "output_mtok": 2.0},
                    },
                ],
            },
            {
                "id": "deepseek",
                "name": "DeepSeek",
                "pricing_urls": ["https://api-docs.deepseek.com/quick_start/pricing"],
                "models": [
                    {
                        "id": "deepseek-v4.1",
                        "name": "DeepSeek V4.1",
                        "context_window": 1000000,
                        "prices": [
                            {"prices": {"input_mtok": 0.14, "output_mtok": 0.56}},
                            {"constraint": {"start_time": "00:30:00Z"}, "prices": {"input_mtok": 0.28}},
                        ],
                    }
                ],
            },
        ],
    }

    old_snap = extract_genai_prices_snapshot(old_raw, RULES)
    new_snap = extract_genai_prices_snapshot(new_raw, RULES)

    assert "random-reseller/foo" not in old_snap
    events = diff_genai_prices(old_snap, new_snap, RULES)
    by_mid = {e["model_id"]: e for e in events}

    assert "gpt-5-mini" not in by_mid  # <1% jitter suppressed
    assert "gpt-5.6" in by_mid
    assert "cache pricing" in by_mid["gpt-5.6"]["title"].lower()
    assert "+ cache_write_mtok: 2.5" in by_mid["gpt-5.6"]["hunks"][0].unified_diff
    assert "deepseek-v4.1" in by_mid
    assert "NEW_MODEL" in by_mid["deepseek-v4.1"]["tags"]


def test_openrouter_strips_suffixes_and_blocks_jitter():
    old_raw = {
        "data": [
            {
                "id": "openai/gpt-5.6",
                "name": "OpenAI: GPT-5.6",
                "context_length": 400000,
                "pricing": {"prompt": "0.000002", "completion": "0.00001"},
            },
            {
                "id": "openai/gpt-5.6:free",
                "name": "OpenAI: GPT-5.6 (free)",
                "context_length": 400000,
                "pricing": {"prompt": "0", "completion": "0"},
            },
            {
                "id": "some-router/cheap-llm",
                "name": "Router Model",
                "context_length": 32000,
                "pricing": {"prompt": "0.000001", "completion": "0.000002"},
            },
        ]
    }
    new_raw = {
        "data": [
            {
                "id": "openai/gpt-5.6",
                "name": "OpenAI: GPT-5.6",
                "context_length": 400000,
                # Tiny 0.5% jitter on prompt, real addition of input_cache_write
                "pricing": {
                    "prompt": "0.00000201",
                    "completion": "0.00001",
                    "input_cache_write": "0.0000025",
                },
            },
            {
                "id": "openai/gpt-5.6:nitro",
                "name": "OpenAI: GPT-5.6 (nitro)",
                "context_length": 400000,
                "pricing": {"prompt": "0.000005", "completion": "0.00002"},
            },
        ]
    }

    old_snap = extract_openrouter_snapshot(old_raw, RULES)
    new_snap = extract_openrouter_snapshot(new_raw, RULES)

    assert "openai/gpt-5.6:free" not in old_snap
    assert "openai/gpt-5.6:nitro" not in new_snap
    assert "some-router/cheap-llm" not in old_snap

    events = diff_openrouter_models(old_snap, new_snap, RULES)
    assert len(events) == 1
    diff_txt = events[0]["hunks"][0].unified_diff
    assert "cache_write_mtok" in diff_txt
    assert "input_mtok" not in diff_txt  # 0.5% jitter ignored!


def test_litellm_allowlist_and_deprecation_detection():
    old_raw = {
        "sample_spec": {"litellm_provider": "openai"},
        "gpt-5.1": {
            "litellm_provider": "openai",
            "input_cost_per_token": 2e-6,
            "output_cost_per_token": 8e-6,
        },
        "openrouter/openai/gpt-5.1": {
            "litellm_provider": "openrouter",
            "input_cost_per_token": 2e-6,
        },
    }
    new_raw = {
        "sample_spec": {"litellm_provider": "openai"},
        "gpt-5.1": {
            "litellm_provider": "openai",
            "input_cost_per_token": 2e-6,
            "output_cost_per_token": 8e-6,
            "deprecation_date": "2027-03-01",
            "successor_model": "gpt-6.2",
            "deprecation_source": "https://developers.openai.com/api/docs/deprecations",
        },
        "gpt-5.6": {
            "litellm_provider": "openai",
            "input_cost_per_token": 2e-6,
            "cache_creation_input_token_cost_above_12hr": 5e-6,
            "input_cost_per_token_above_272k_tokens": 4e-6,
        },
        "together_ai/reseller/foo": {
            "litellm_provider": "together_ai",
            "deprecation_date": "2027-01-01",
        },
    }

    old_snap = extract_litellm_snapshot(old_raw, RULES)
    new_snap = extract_litellm_snapshot(new_raw, RULES)

    assert "openrouter/openai/gpt-5.1" not in old_snap
    assert "together_ai/reseller/foo" not in new_snap

    events = diff_litellm_prices(old_snap, new_snap, RULES)
    by_mid = {e["model_id"]: e for e in events}
    assert "gpt-5.1" in by_mid
    assert "BREAKING_DEPRECATION" in by_mid["gpt-5.1"]["tags"]
    assert "gpt-6.2" in by_mid["gpt-5.1"]["title"]
    assert "gpt-5.6" in by_mid
    assert "COST_CACHE_BILLING" in by_mid["gpt-5.6"]["tags"]
