"""Layer A: Canonical JSON Pricing, Cache-Multiplier & Deprecation Diff Engine."""

from __future__ import annotations

import json
import math
from typing import Any

from crawler.models import DiffHunk

# Canonical human-readable entity mapping for pricing oracle provider IDs
PROVIDER_ENTITY_MAP: dict[str, str] = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "google": "Google AI",
    "google-gla": "Google AI",
    "gemini": "Google AI",
    "deepseek": "DeepSeek",
    "alibaba": "Qwen",
    "qwen": "Qwen",
    "dashscope": "Qwen",
    "zhipu": "GLM / Z.ai",
    "zai": "GLM / Z.ai",
    "z-ai": "GLM / Z.ai",
    "meta": "Meta",
    "meta-llama": "Meta",
    "meta_llama": "Meta",
    "xai": "xAI",
    "x-ai": "xAI",
    "mistral": "Mistral AI",
    "mistralai": "Mistral AI",
    "moonshot": "Moonshot / Kimi",
    "moonshotai": "Moonshot / Kimi",
    "minimax": "MiniMax",
    "cohere": "Cohere",
}

PROVIDER_FALLBACK_DOCS: dict[str, str] = {
    "OpenAI": "https://developers.openai.com/api/docs/pricing",
    "Anthropic": "https://platform.claude.com/docs/en/about-claude/pricing",
    "Google AI": "https://aistudio.google.com/docs/pricing",
    "DeepSeek": "https://api-docs.deepseek.com/quick_start/pricing",
    "Qwen": "https://www.alibabacloud.com/help/en/model-studio/model-pricing",
    "GLM / Z.ai": "https://docs.z.ai/guides/overview/pricing",
    "Meta": "https://dev.meta.ai/docs/pricing-rate-limits",
    "xAI": "https://docs.grok.com/developers/pricing",
    "Mistral AI": "https://docs.mistral.ai/inference/pricing",
    "Moonshot / Kimi": "https://platform.kimi.ai/docs/pricing/chat",
    "MiniMax": "https://platform.minimax.io/docs/pricing/overview",
    "Cohere": "https://docs.cohere.com/v2/changelog",
}


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(val, str):
        try:
            f = float(val.strip())
            return None if (math.isnan(f) or math.isinf(f)) else f
        except ValueError:
            return None
    return None


def _is_significant_numeric_change(old_val: Any, new_val: Any, min_rel_change: float) -> bool:
    """Return True if a numeric change exceeds min_rel_change (blocks <1% routing/FX jitter)."""
    old_f = _to_float(old_val)
    new_f = _to_float(new_val)
    if old_f is not None and new_f is not None:
        if old_f == new_f:
            return False
        if old_f == 0.0 or new_f == 0.0:
            return True
        return abs(new_f - old_f) / abs(old_f) >= min_rel_change
    return old_val != new_val


def _fmt_price_per_m(val: float | None) -> str:
    if val is None:
        return "none"
    if val == 0:
        return "$0"
    if val >= 0.01:
        return f"${val:.4g}/M"
    return f"${val:.6g}/M"


def _normalize_genai_prices_field(prices_obj: Any) -> dict[str, Any]:
    """Flatten genai-prices v3 `prices` (dict or conditional list) into deterministic comparable fields."""
    out: dict[str, Any] = {}
    if isinstance(prices_obj, dict):
        for k, v in prices_obj.items():
            if isinstance(v, (int, float, str)):
                out[k] = v
            elif isinstance(v, dict):
                out[k] = json.dumps(v, sort_keys=True)
    elif isinstance(prices_obj, list):
        for idx, entry in enumerate(prices_obj):
            if not isinstance(entry, dict):
                continue
            constraint = entry.get("constraint")
            prefix = f"cond[{idx}]" if constraint else "base"
            if isinstance(constraint, dict):
                c_parts = [f"{ck}={cv}" for ck, cv in sorted(constraint.items())]
                prefix = f"[{','.join(c_parts)}]"
            inner = entry.get("prices") if isinstance(entry.get("prices"), dict) else entry
            for k, v in inner.items():
                if k == "constraint":
                    continue
                fkey = f"{prefix}.{k}" if prefix != "base" else k
                if isinstance(v, (int, float, str)):
                    out[fkey] = v
                elif isinstance(v, dict):
                    out[fkey] = json.dumps(v, sort_keys=True)
    return out


def extract_genai_prices_snapshot(raw_data: dict[str, Any], rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Extract normalized canonical snapshot from pydantic/genai-prices v3 data.json."""
    cfg = rules.get("pricing_oracles") or {}
    allowlist = {p.lower() for p in (cfg.get("genai_prices_provider_allowlist") or [])}
    providers = raw_data.get("providers") if isinstance(raw_data, dict) else []
    if not isinstance(providers, list):
        return {}

    snapshot: dict[str, dict[str, Any]] = {}
    for prov in providers:
        if not isinstance(prov, dict):
            continue
        pid = str(prov.get("id", "")).strip().lower()
        if allowlist and pid not in allowlist:
            continue
        entity = PROVIDER_ENTITY_MAP.get(pid, prov.get("name") or pid)
        pricing_urls = prov.get("pricing_urls") or []
        doc_url = pricing_urls[0] if isinstance(pricing_urls, list) and pricing_urls else PROVIDER_FALLBACK_DOCS.get(entity, "")

        for model in prov.get("models") or []:
            if not isinstance(model, dict):
                continue
            mid = str(model.get("id", "")).strip()
            if not mid:
                continue
            key = f"{pid}/{mid}"
            prices = _normalize_genai_prices_field(model.get("prices"))
            snapshot[key] = {
                "provider_id": pid,
                "entity": entity,
                "model_id": mid,
                "name": str(model.get("name") or mid),
                "context_window": model.get("context_window"),
                "prices": prices,
                "price_comments": str(model.get("price_comments") or "").strip(),
                "doc_url": doc_url,
            }
    return snapshot


def diff_genai_prices(
    old_snap: dict[str, dict[str, Any]],
    new_snap: dict[str, dict[str, Any]],
    rules: dict[str, Any],
) -> list[dict[str, Any]]:
    """Diff two normalized genai-prices v3 snapshots and emit high-signal pricing/cache/model alerts."""
    cfg = rules.get("pricing_oracles") or {}
    min_rel = float(cfg.get("min_relative_price_change", 0.01))
    events: list[dict[str, Any]] = []

    for key, new_m in sorted(new_snap.items()):
        old_m = old_snap.get(key)
        entity = new_m["entity"]
        mid = new_m["model_id"]
        doc_url = new_m.get("doc_url") or PROVIDER_FALLBACK_DOCS.get(entity, "https://github.com/pydantic/genai-prices")

        if old_m is None:
            # Brand-new model added to pricing oracle
            p = new_m.get("prices") or {}
            lines = [f"+ Model added: {new_m['name']} (`{mid}`)"]
            if new_m.get("context_window"):
                lines.append(f"+ context_window: {new_m['context_window']:,}")
            for pk, pv in sorted(p.items()):
                lines.append(f"+ {pk}: {pv}")
            if new_m.get("price_comments"):
                lines.append(f"+ comment: {new_m['price_comments']}")

            tags = ["NEW_MODEL", "COST_CACHE_BILLING"]
            cache_note = ""
            if any("cache_write" in pk for pk in p):
                in_p = _to_float(p.get("input_mtok"))
                cw_p = _to_float(p.get("cache_write_mtok"))
                if in_p and cw_p and in_p > 0:
                    mult = cw_p / in_p
                    cache_note = f" (cache write {mult:.2g}× input)"

            events.append({
                "key": f"new::{key}",
                "entity": entity,
                "model_id": mid,
                "title": f"{entity} pricing added for {new_m['name']}{cache_note}",
                "url": doc_url,
                "tags": tags,
                "summary": f"Added to genai-prices v3: input={p.get('input_mtok', 'n/a')}/M, output={p.get('output_mtok', 'n/a')}/M"
                           + (f", cache_write={p.get('cache_write_mtok')}/M" if "cache_write_mtok" in p else "")
                           + (f". {new_m['price_comments'][:160]}" if new_m.get("price_comments") else ""),
                "hunks": [
                    DiffHunk(
                        section=f"genai-prices v3: {key}",
                        anchor="",
                        unified_diff="\n".join(lines),
                        triggers=["NUMERIC_RATE_TABLE", "ORACLE_NEW_MODEL"],
                        added_lines=lines,
                        removed_lines=[],
                    )
                ],
            })
            continue

        # Compare existing model prices, context window, and price_comments
        old_p = old_m.get("prices") or {}
        new_p = new_m.get("prices") or {}
        diff_lines: list[str] = []
        changed_fields: list[str] = []
        added_lines: list[str] = []
        removed_lines: list[str] = []

        for pk in sorted(set(old_p.keys()) | set(new_p.keys())):
            ov = old_p.get(pk)
            nv = new_p.get(pk)
            if ov == nv:
                continue
            if ov is not None and nv is not None and not _is_significant_numeric_change(ov, nv, min_rel):
                continue
            changed_fields.append(pk)
            if ov is not None:
                rm = f"- {pk}: {ov}"
                diff_lines.append(rm)
                removed_lines.append(rm)
            if nv is not None:
                ad = f"+ {pk}: {nv}"
                diff_lines.append(ad)
                added_lines.append(ad)

        if old_m.get("context_window") != new_m.get("context_window"):
            changed_fields.append("context_window")
            diff_lines.append(f"- context_window: {old_m.get('context_window')}")
            diff_lines.append(f"+ context_window: {new_m.get('context_window')}")

        if (old_m.get("price_comments") or "") != (new_m.get("price_comments") or ""):
            if new_m.get("price_comments"):
                changed_fields.append("price_comments")
                if old_m.get("price_comments"):
                    diff_lines.append(f"- comment: {old_m['price_comments']}")
                diff_lines.append(f"+ comment: {new_m['price_comments']}")

        if not changed_fields:
            continue

        is_cache = any("cache" in f.lower() for f in changed_fields)
        label = "cache pricing" if is_cache else "pricing/limits"
        events.append({
            "key": f"chg::{key}::{','.join(sorted(changed_fields))}",
            "entity": entity,
            "model_id": mid,
            "title": f"{entity} {label} changed for {new_m['name']} ({', '.join(changed_fields[:3])})",
            "url": doc_url,
            "tags": ["COST_CACHE_BILLING"],
            "summary": f"Updated fields in genai-prices v3 for {mid}: {', '.join(changed_fields)}."
                       + (f" {new_m['price_comments'][:160]}" if new_m.get("price_comments") else ""),
            "hunks": [
                DiffHunk(
                    section=f"genai-prices v3: {key}",
                    anchor="",
                    unified_diff="\n".join(diff_lines),
                    triggers=["NUMERIC_RATE_TABLE", "BEHAVIORAL_BILLING"] if is_cache else ["NUMERIC_RATE_TABLE"],
                    added_lines=added_lines,
                    removed_lines=removed_lines,
                )
            ],
        })

    return events


def _strip_openrouter_suffix(model_id: str, suffixes: list[str]) -> tuple[str, bool]:
    """Strip routing suffixes like :free/:batch/:nitro/:tee; returns (clean_id, had_suffix)."""
    low = model_id.lower()
    for suf in suffixes:
        if low.endswith(suf.lower()):
            return model_id[: -len(suf)], True
    return model_id, False


def extract_openrouter_snapshot(raw_data: dict[str, Any], rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Extract canonical first-party models from openrouter.ai/api/v1/models."""
    cfg = rules.get("pricing_oracles") or {}
    allow_prefixes = tuple(p.lower() for p in (cfg.get("openrouter_provider_allowlist") or []))
    strip_suffixes = list(cfg.get("openrouter_strip_suffixes") or [])
    items = raw_data.get("data") if isinstance(raw_data, dict) else []
    if not isinstance(items, list):
        return {}

    snapshot: dict[str, dict[str, Any]] = {}
    for m in items:
        if not isinstance(m, dict):
            continue
        raw_id = str(m.get("id", "")).strip()
        if not raw_id:
            continue
        clean_id, had_suffix = _strip_openrouter_suffix(raw_id, strip_suffixes)
        # Skip non-canonical suffix variants if canonical model exists or always ignore suffix variants
        if had_suffix:
            continue
        if allow_prefixes and not clean_id.lower().startswith(allow_prefixes):
            continue

        prov_prefix = clean_id.split("/", 1)[0].lower()
        entity = PROVIDER_ENTITY_MAP.get(prov_prefix, prov_prefix)
        pricing = m.get("pricing") if isinstance(m.get("pricing"), dict) else {}

        # Convert per-token strings to per-million floats for crisp human diffs
        def per_m(k: str) -> float | None:
            v = _to_float(pricing.get(k))
            return round(v * 1_000_000, 6) if v is not None else None

        overrides = pricing.get("overrides") if isinstance(pricing.get("overrides"), list) else []
        norm_prices = {
            "input_mtok": per_m("prompt"),
            "output_mtok": per_m("completion"),
            "cache_read_mtok": per_m("input_cache_read"),
            "cache_write_mtok": per_m("input_cache_write"),
        }
        norm_prices = {k: v for k, v in norm_prices.items() if v is not None}
        if overrides:
            norm_prices["overrides"] = json.dumps(overrides, sort_keys=True)

        snapshot[clean_id] = {
            "id": clean_id,
            "model_id": clean_id.split("/", 1)[-1],
            "entity": entity,
            "name": str(m.get("name") or clean_id),
            "context_length": m.get("context_length"),
            "created": m.get("created"),
            "prices": norm_prices,
            "doc_url": f"https://openrouter.ai/{clean_id}",
        }
    return snapshot


def diff_openrouter_models(
    old_snap: dict[str, dict[str, Any]],
    new_snap: dict[str, dict[str, Any]],
    rules: dict[str, Any],
) -> list[dict[str, Any]]:
    """Diff two OpenRouter canonical snapshots (ignoring <1% routing jitter)."""
    cfg = rules.get("pricing_oracles") or {}
    min_rel = float(cfg.get("min_relative_price_change", 0.01))
    events: list[dict[str, Any]] = []

    for mid, new_m in sorted(new_snap.items()):
        old_m = old_snap.get(mid)
        entity = new_m["entity"]
        short_id = new_m["model_id"]
        doc_url = new_m.get("doc_url") or PROVIDER_FALLBACK_DOCS.get(entity, "https://openrouter.ai/models")

        if old_m is None:
            p = new_m.get("prices") or {}
            lines = [
                f"+ New canonical model on OpenRouter: {new_m['name']} (`{mid}`)",
                f"+ context_length: {new_m.get('context_length')}",
            ]
            for pk, pv in sorted(p.items()):
                lines.append(f"+ {pk}: {_fmt_price_per_m(pv) if isinstance(pv, float) else pv}")
            events.append({
                "key": f"or_new::{mid}",
                "entity": entity,
                "model_id": short_id,
                "title": f"New model live on OpenRouter: {new_m['name']}",
                "url": doc_url,
                "tags": ["NEW_MODEL", "COST_CACHE_BILLING"],
                "summary": f"Context: {new_m.get('context_length')}, input: {_fmt_price_per_m(p.get('input_mtok'))}, output: {_fmt_price_per_m(p.get('output_mtok'))}"
                           + (f", cache_write: {_fmt_price_per_m(p.get('cache_write_mtok'))}" if p.get("cache_write_mtok") is not None else ""),
                "hunks": [
                    DiffHunk(
                        section=f"OpenRouter: {mid}",
                        anchor="",
                        unified_diff="\n".join(lines),
                        triggers=["NUMERIC_RATE_TABLE", "ORACLE_NEW_MODEL"],
                        added_lines=lines,
                        removed_lines=[],
                    )
                ],
            })
            continue

        old_p = old_m.get("prices") or {}
        new_p = new_m.get("prices") or {}
        changed_fields: list[str] = []
        diff_lines: list[str] = []
        added_lines: list[str] = []
        removed_lines: list[str] = []

        for pk in sorted(set(old_p.keys()) | set(new_p.keys())):
            ov = old_p.get(pk)
            nv = new_p.get(pk)
            if ov == nv:
                continue
            if ov is not None and nv is not None and not _is_significant_numeric_change(ov, nv, min_rel):
                continue
            changed_fields.append(pk)
            if ov is not None:
                rm = f"- {pk}: {_fmt_price_per_m(ov) if isinstance(ov, float) else ov}"
                diff_lines.append(rm)
                removed_lines.append(rm)
            if nv is not None:
                ad = f"+ {pk}: {_fmt_price_per_m(nv) if isinstance(nv, float) else nv}"
                diff_lines.append(ad)
                added_lines.append(ad)

        if old_m.get("context_length") != new_m.get("context_length"):
            changed_fields.append("context_length")
            diff_lines.append(f"- context_length: {old_m.get('context_length')}")
            diff_lines.append(f"+ context_length: {new_m.get('context_length')}")

        if not changed_fields:
            continue

        events.append({
            "key": f"or_chg::{mid}::{','.join(sorted(changed_fields))}",
            "entity": entity,
            "model_id": short_id,
            "title": f"{entity} OpenRouter pricing/limits changed for {new_m['name']} ({', '.join(changed_fields[:3])})",
            "url": doc_url,
            "tags": ["COST_CACHE_BILLING"],
            "summary": f"Changed on OpenRouter for {mid}: {', '.join(changed_fields)}.",
            "hunks": [
                DiffHunk(
                    section=f"OpenRouter: {mid}",
                    anchor="",
                    unified_diff="\n".join(diff_lines),
                    triggers=["NUMERIC_RATE_TABLE"],
                    added_lines=added_lines,
                    removed_lines=removed_lines,
                )
            ],
        })

    return events


_LITELLM_TRACKED_COST_FIELDS = (
    "input_cost_per_token",
    "output_cost_per_token",
    "cache_creation_input_token_cost",
    "cache_creation_input_token_cost_above_1hr",
    "cache_creation_input_token_cost_above_12hr",
    "cache_read_input_token_cost",
    "input_cost_per_token_above_272k_tokens",
    "output_cost_per_token_above_272k_tokens",
    "input_cost_per_token_above_200k_tokens",
    "output_cost_per_token_above_200k_tokens",
)


def extract_litellm_snapshot(raw_data: dict[str, Any], rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Extract strictly allowlisted first-party models & deprecations from LiteLLM registry."""
    cfg = rules.get("pricing_oracles") or {}
    allow_providers = {p.lower() for p in (cfg.get("litellm_provider_allowlist") or [])}
    if not isinstance(raw_data, dict):
        return {}

    snapshot: dict[str, dict[str, Any]] = {}
    for model_key, spec in raw_data.items():
        if model_key == "sample_spec" or not isinstance(spec, dict):
            continue
        provider = str(spec.get("litellm_provider", "")).strip().lower()
        if not provider or (allow_providers and provider not in allow_providers):
            continue
        # Block router/reseller prefixes even if litellm_provider matches
        if "/" in model_key:
            prefix = model_key.split("/", 1)[0].lower()
            if prefix not in allow_providers:
                continue

        entity = PROVIDER_ENTITY_MAP.get(provider, provider)
        costs: dict[str, float] = {}
        for f in _LITELLM_TRACKED_COST_FIELDS:
            v = _to_float(spec.get(f))
            if v is not None:
                costs[f] = round(v * 1_000_000, 6)

        snapshot[model_key] = {
            "model_id": model_key.split("/", 1)[-1],
            "provider": provider,
            "entity": entity,
            "deprecation_date": str(spec.get("deprecation_date") or "").strip(),
            "successor_model": str(spec.get("successor_model") or "").strip(),
            "deprecation_source": str(spec.get("deprecation_source") or "").strip(),
            "max_input_tokens": spec.get("max_input_tokens"),
            "max_output_tokens": spec.get("max_output_tokens"),
            "costs_mtok": costs,
        }
    return snapshot


def diff_litellm_prices(
    old_snap: dict[str, dict[str, Any]],
    new_snap: dict[str, dict[str, Any]],
    rules: dict[str, Any],
) -> list[dict[str, Any]]:
    """Diff two allowlisted LiteLLM snapshots, prioritizing deprecations & long-TTL cache tiers."""
    cfg = rules.get("pricing_oracles") or {}
    min_rel = float(cfg.get("min_relative_price_change", 0.01))
    events: list[dict[str, Any]] = []

    for mkey, new_m in sorted(new_snap.items()):
        old_m = old_snap.get(mkey)
        entity = new_m["entity"]
        short_id = new_m["model_id"]
        fallback_url = PROVIDER_FALLBACK_DOCS.get(entity, "https://github.com/BerriAI/litellm")

        # 1. Deprecation added or changed
        old_dep = (old_m or {}).get("deprecation_date", "")
        new_dep = new_m.get("deprecation_date", "")
        if new_dep and new_dep != old_dep:
            succ = new_m.get("successor_model", "")
            dep_url = new_m.get("deprecation_source") or fallback_url
            diff_lines = []
            if old_dep:
                diff_lines.append(f"- deprecation_date: {old_dep}")
            diff_lines.append(f"+ deprecation_date: {new_dep}")
            if succ:
                diff_lines.append(f"+ successor_model: {succ}")
            events.append({
                "key": f"ll_dep::{mkey}::{new_dep}",
                "entity": entity,
                "model_id": short_id,
                "title": f"{entity} deprecation scheduled: {short_id} ({new_dep})"
                         + (f" -> {succ}" if succ else ""),
                "url": dep_url,
                "tags": ["BREAKING_DEPRECATION"],
                "summary": f"LiteLLM registry recorded deprecation_date={new_dep} for `{short_id}`"
                           + (f" with successor `{succ}`." if succ else "."),
                "hunks": [
                    DiffHunk(
                        section=f"LiteLLM Deprecation: {mkey}",
                        anchor="",
                        unified_diff="\n".join(diff_lines),
                        triggers=["BEHAVIORAL_BILLING", "ORACLE_DEPRECATION"],
                        added_lines=[ln for ln in diff_lines if ln.startswith("+")],
                        removed_lines=[ln for ln in diff_lines if ln.startswith("-")],
                    )
                ],
            })

        if old_m is None:
            # Only emit new-model cost alerts from LiteLLM when cache/long-tier fields exist
            # (genai-prices and OpenRouter already cover standard new models cleanly)
            costs = new_m.get("costs_mtok") or {}
            has_special_tier = any(
                k for k in costs if ("above_" in k or "cache_creation" in k)
            )
            if has_special_tier:
                lines = [f"+ Model `{short_id}` added with cache/tier pricing:"] + [
                    f"+ {k}: {_fmt_price_per_m(v)}" for k, v in sorted(costs.items())
                ]
                events.append({
                    "key": f"ll_new_tier::{mkey}",
                    "entity": entity,
                    "model_id": short_id,
                    "title": f"{entity} cache/long-tier pricing tracked for {short_id}",
                    "url": fallback_url,
                    "tags": ["COST_CACHE_BILLING"],
                    "summary": f"LiteLLM added tiered/cache pricing fields for `{short_id}`: {', '.join(sorted(costs.keys()))}.",
                    "hunks": [
                        DiffHunk(
                            section=f"LiteLLM Registry: {mkey}",
                            anchor="",
                            unified_diff="\n".join(lines),
                            triggers=["NUMERIC_RATE_TABLE"],
                            added_lines=lines,
                            removed_lines=[],
                        )
                    ],
                })
            continue

        # 2. Cost/tier changes on existing allowlisted first-party model
        old_c = old_m.get("costs_mtok") or {}
        new_c = new_m.get("costs_mtok") or {}
        changed_fields: list[str] = []
        diff_lines = []
        added_lines = []
        removed_lines = []

        for ck in sorted(set(old_c.keys()) | set(new_c.keys())):
            ov = old_c.get(ck)
            nv = new_c.get(ck)
            if ov == nv:
                continue
            if ov is not None and nv is not None and not _is_significant_numeric_change(ov, nv, min_rel):
                continue
            changed_fields.append(ck)
            if ov is not None:
                rm = f"- {ck}: {_fmt_price_per_m(ov)}"
                diff_lines.append(rm)
                removed_lines.append(rm)
            if nv is not None:
                ad = f"+ {ck}: {_fmt_price_per_m(nv)}"
                diff_lines.append(ad)
                added_lines.append(ad)

        if not changed_fields:
            continue

        events.append({
            "key": f"ll_chg::{mkey}::{','.join(sorted(changed_fields))}",
            "entity": entity,
            "model_id": short_id,
            "title": f"{entity} pricing/cache tier changed for {short_id} ({', '.join(changed_fields[:2])})",
            "url": fallback_url,
            "tags": ["COST_CACHE_BILLING"],
            "summary": f"LiteLLM first-party cost fields updated for `{short_id}`: {', '.join(changed_fields)}.",
            "hunks": [
                DiffHunk(
                    section=f"LiteLLM Registry: {mkey}",
                    anchor="",
                    unified_diff="\n".join(diff_lines),
                    triggers=["NUMERIC_RATE_TABLE"],
                    added_lines=added_lines,
                    removed_lines=removed_lines,
                )
            ],
        })

    return events
