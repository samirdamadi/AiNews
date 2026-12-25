"""Configuration loader & strict validator for config/sources.yaml and config/rules.yaml."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from crawler.models import VALID_ENTITY_TYPES, VALID_LANES, DocTarget, SourceConfig

KNOWN_ADAPTERS = frozenset({
    "rss",
    "doc_diff",
    "llms_index",
    "sitemap",
    "html_changelog",
    "genai_prices",
    "openrouter_models",
    "litellm_prices",
    "hf_org",
    "hf_papers",
    "github_releases",
    "github_commits",
    "hn_algolia",
})

VALID_FILTER_MODES = frozenset({
    "pass_all",
    "category_include",
    "category_exclude",
    "willison_ai",
    "body_ai_gate",
    "title_summary_ai_gate",
    "community_gate",
})

VALID_DOC_FORMATS = frozenset({"markdown", "html"})


class ConfigValidationError(ValueError):
    """Raised when sources.yaml or rules.yaml has schema or regex errors."""


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ConfigValidationError(f"{path} must contain a top-level YAML mapping")
    return data


def _validate_regex(pattern: str, context: str, errors: list[str]) -> None:
    try:
        re.compile(pattern)
    except re.error as exc:
        errors.append(f"Invalid regex in {context}: {pattern!r} -> {exc}")


def _registered_adapters() -> set[str]:
    """Return all dynamically registered adapters (plus built-in baseline)."""
    adapters = set(KNOWN_ADAPTERS)
    try:
        from crawler.adapters import ADAPTER_REGISTRY
        adapters.update(ADAPTER_REGISTRY.keys())
    except Exception:
        pass
    return adapters


def load_sources(path: Path, *, allow_unknown_adapters: bool = False) -> list[SourceConfig]:
    """Parse and validate config/sources.yaml into SourceConfig objects."""
    raw = load_yaml(path)
    entries = raw.get("sources")
    if not isinstance(entries, list):
        raise ConfigValidationError(f"{path} must define a 'sources:' list")

    errors: list[str] = []
    seen_ids: set[str] = set()
    sources: list[SourceConfig] = []
    valid_adapters = _registered_adapters()

    for idx, item in enumerate(entries):
        prefix = f"sources[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be a mapping")
            continue

        sid = str(item.get("id", "")).strip()
        if not sid or not re.match(r"^[a-z0-9][a-z0-9_\-]*$", sid):
            errors.append(f"{prefix}.id must be a lowercase slug (got {sid!r})")
        elif sid in seen_ids:
            errors.append(f"Duplicate source id: {sid!r}")
        seen_ids.add(sid)

        name = str(item.get("name", "")).strip()
        entity = str(item.get("entity", "")).strip()
        entity_type = str(item.get("entity_type", "organization")).strip()
        lane = str(item.get("lane", "")).strip()
        adapter = str(item.get("adapter", "")).strip()

        if not name:
            errors.append(f"{sid or prefix}: missing 'name'")
        if not entity:
            errors.append(f"{sid or prefix}: missing 'entity'")
        if entity_type not in VALID_ENTITY_TYPES:
            errors.append(f"{sid}: invalid entity_type {entity_type!r} (valid: {VALID_ENTITY_TYPES})")
        if lane not in VALID_LANES:
            errors.append(f"{sid}: invalid lane {lane!r} (valid: {VALID_LANES})")
        if not allow_unknown_adapters and adapter not in valid_adapters:
            errors.append(f"{sid}: unknown adapter {adapter!r} (known: {sorted(valid_adapters)})")

        targets: list[DocTarget] = []
        raw_targets = item.get("targets") or []
        if raw_targets:
            if not isinstance(raw_targets, list):
                errors.append(f"{sid}: 'targets' must be a list")
            else:
                seen_tkeys: set[str] = set()
                for t_idx, t in enumerate(raw_targets):
                    if not isinstance(t, dict):
                        errors.append(f"{sid}.targets[{t_idx}] must be a mapping")
                        continue
                    tkey = str(t.get("key", "")).strip()
                    turl = str(t.get("url", "")).strip()
                    tlabel = str(t.get("label", tkey)).strip()
                    if not tkey or not turl:
                        errors.append(f"{sid}.targets[{t_idx}] requires 'key' and 'url'")
                        continue
                    if tkey in seen_tkeys:
                        errors.append(f"{sid}: duplicate target key {tkey!r}")
                    seen_tkeys.add(tkey)
                    tformat = str(t.get("format", "markdown")).strip().lower()
                    tchangelog_lane = str(t.get("changelog_lane", "models_labs")).strip()
                    if tformat not in VALID_DOC_FORMATS:
                        errors.append(f"{sid}.targets[{t_idx}]: invalid format {tformat!r} (valid: {sorted(VALID_DOC_FORMATS)})")
                    if tchangelog_lane not in VALID_LANES:
                        errors.append(f"{sid}.targets[{t_idx}]: invalid changelog_lane {tchangelog_lane!r} (valid: {VALID_LANES})")
                    targets.append(
                        DocTarget(
                            key=tkey,
                            label=tlabel,
                            url=turl,
                            format=tformat,
                            extract_changelog_entries=bool(t.get("extract_changelog_entries", False)),
                            changelog_lane=tchangelog_lane,
                            max_changelog_entries=int(t.get("max_changelog_entries", 8)),
                            year_aware_headings=bool(t.get("year_aware_headings", False)),
                        )
                    )

        url = str(item.get("url", "")).strip()
        options = dict(item.get("options") or {})
        filt = dict(item.get("filter") or {})

        if adapter == "doc_diff":
            if not targets and not url:
                errors.append(f"{sid}: doc_diff requires 'url' or non-empty 'targets'")
            elif not targets and url:
                targets = [
                    DocTarget(
                        key="main",
                        label=name,
                        url=url,
                        format=str(options.get("format", "markdown")),
                        extract_changelog_entries=bool(options.get("extract_changelog_entries", False)),
                        changelog_lane=str(options.get("changelog_lane", "models_labs")),
                        year_aware_headings=bool(options.get("year_aware_headings", False)),
                    )
                ]
        elif adapter in ("github_releases", "github_commits"):
            if not options.get("repo") and not url:
                errors.append(f"{sid}: {adapter} requires options.repo (owner/repo)")
        elif adapter == "hf_org":
            if not options.get("org") and not url:
                errors.append(f"{sid}: hf_org requires options.org")
        elif adapter not in ("hn_algolia", "hf_papers") and not url:
            errors.append(f"{sid}: adapter {adapter!r} requires 'url'")

        # Validate filter mode and regexes
        fmode = str(filt.get("mode", "pass_all")).strip().lower()
        if fmode not in VALID_FILTER_MODES:
            errors.append(f"{sid}: invalid filter.mode {fmode!r} (valid: {sorted(VALID_FILTER_MODES)})")
        for reg_key in ("title_regex", "url_regex", "exclude_title_regex", "fallback_title_regex"):
            if filt.get(reg_key):
                _validate_regex(str(filt[reg_key]), f"{sid}.filter.{reg_key}", errors)
        for reg_key in (
            "path_regex",
            "exclude_path_regex",
            "child_sitemap_regex",
            "tag_include_regex",
            "tag_exclude_regex",
            "exclude_commit_regex",
        ):
            if options.get(reg_key):
                _validate_regex(str(options[reg_key]), f"{sid}.options.{reg_key}", errors)

        interval_minutes = int(item.get("interval_minutes", 30))
        if interval_minutes < 1:
            errors.append(f"{sid}: interval_minutes must be >= 1")

        sla_raw = item.get("sla_hours")
        sla_hours = int(sla_raw) if sla_raw is not None else None

        sources.append(
            SourceConfig(
                id=sid,
                name=name,
                entity=entity,
                entity_type=entity_type,
                lane=lane,
                adapter=adapter,
                enabled=bool(item.get("enabled", True)),
                tier=str(item.get("tier", "")).strip(),
                url=url,
                targets=targets,
                interval_minutes=interval_minutes,
                sla_hours=sla_hours,
                tags=[str(t).strip() for t in (item.get("tags") or []) if str(t).strip()],
                filter=filt,
                options=options,
            )
        )

    if errors:
        raise ConfigValidationError("sources.yaml validation failed:\n  - " + "\n  - ".join(errors))

    return sources


def load_rules(path: Path) -> dict[str, Any]:
    """Load and validate regexes in config/rules.yaml."""
    rules = load_yaml(path)
    errors: list[str] = []

    for tag, cfg in (rules.get("impact_rules") or {}).items():
        for pat in cfg.get("patterns") or []:
            _validate_regex(str(pat), f"impact_rules.{tag}", errors)

    for np in rules.get("noise_penalties") or []:
        _validate_regex(str(np.get("pattern", "")), f"noise_penalties.{np.get('name')}", errors)

    doc_diff = rules.get("doc_diff") or {}
    for sec in ("volatile_line_patterns", "numeric_rate_table_patterns", "api_surface_patterns", "behavioral_billing_patterns"):
        for pat in doc_diff.get(sec) or []:
            _validate_regex(str(pat), f"doc_diff.{sec}", errors)

    gate = rules.get("body_ai_gate") or {}
    for sec in ("boilerplate_strip_patterns", "strong_terms", "medium_terms"):
        for pat in gate.get(sec) or []:
            _validate_regex(str(pat), f"body_ai_gate.{sec}", errors)

    comm = rules.get("community_rules") or {}
    for sec in ("megacorp_names", "ai_concept_patterns", "dedicated_ai_entities"):
        for pat in comm.get(sec) or []:
            _validate_regex(str(pat), f"community_rules.{sec}", errors)
    ulb = comm.get("unknown_lab_breakout") or {}
    for key in ("param_count_pattern", "technical_cooccurrence_pattern", "standalone_breakout_pattern"):
        if ulb.get(key):
            _validate_regex(str(ulb[key]), f"community_rules.unknown_lab_breakout.{key}", errors)

    sec_esc = rules.get("security_escalation") or {}
    for sec in ("trigger_patterns", "production_stack_patterns"):
        for pat in sec_esc.get(sec) or []:
            _validate_regex(str(pat), f"security_escalation.{sec}", errors)

    dedup = rules.get("deduplication") or {}
    for pat in dedup.get("model_id_patterns") or []:
        _validate_regex(str(pat), "deduplication.model_id_patterns", errors)

    if errors:
        raise ConfigValidationError("rules.yaml validation failed:\n  - " + "\n  - ".join(errors))

    return rules
