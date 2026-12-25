"""GitHub REST adapters: /releases (prerelease/alpha-safe) and /commits (OpenAPI specs)."""

from __future__ import annotations

import json
import re
from typing import Any

from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
from crawler.models import FeedItem, SourceConfig
from crawler.text_utils import (
    canonicalize_url,
    clean_summary,
    isoformat_utc,
    make_item_id,
    parse_datetime,
)

_BREAKING_RELEASE_RE = re.compile(
    r"(?i)(?:^#+\s*breaking|\bbreaking\s+change|\bremoved\s+(?:support|parameter|endpoint|method)|\bdeprecat(?:ed|ing)\b|major\s+version|\bmigration\b)"
)


def parse_github_releases(
    releases_data: list[dict[str, Any]],
    source: SourceConfig,
    now_iso: str,
) -> list[FeedItem]:
    """Filter GitHub REST /releases avoiding prerelease/alpha overflow."""
    allow_prerelease = bool(source.options.get("include_prereleases", False))
    tag_inc_raw = source.options.get("tag_include_regex")
    tag_exc_raw = source.options.get("tag_exclude_regex") or r"(?i)(?:alpha|beta|rc\d*|canary|nightly|dev\d*|rust-v.*-alpha)"
    tag_inc = re.compile(tag_inc_raw) if tag_inc_raw else None
    tag_exc = re.compile(tag_exc_raw) if tag_exc_raw else None
    max_items = int(source.options.get("max_items", 10))
    escalate_breaking = bool(source.options.get("escalate_breaking_to_critical", False))

    items: list[FeedItem] = []
    for rel in releases_data:
        if not isinstance(rel, dict):
            continue
        if rel.get("draft"):
            continue
        if not allow_prerelease and rel.get("prerelease"):
            continue

        tag = str(rel.get("tag_name") or "").strip()
        if not tag:
            continue
        if tag_inc and not tag_inc.search(tag):
            continue
        if not allow_prerelease and tag_exc and tag_exc.search(tag):
            continue

        name = str(rel.get("name") or tag).strip()
        body = str(rel.get("body") or "").strip()
        html_url = str(rel.get("html_url") or "").strip()
        pub_raw = rel.get("published_at") or rel.get("created_at") or now_iso
        dt = parse_datetime(pub_raw)
        pub_iso = isoformat_utc(dt) if dt else now_iso

        display_title = name if tag.lower() in name.lower() else f"{name} ({tag})"
        full_title = f"{source.name}: {display_title}"

        tags = ["API_SDK"]
        lane = source.lane
        if escalate_breaking and _BREAKING_RELEASE_RE.search(f"{display_title}\n{body[:3000]}"):
            tags.append("BREAKING_DEPRECATION")
            lane = "critical"

        items.append(
            FeedItem(
                id=make_item_id(source.id, f"rel::{tag}"),
                title=full_title,
                url=html_url,
                canonical_url=canonicalize_url(html_url),
                source_id=source.id,
                source_name=source.name,
                entity=source.entity,
                entity_type=source.entity_type,
                tier=source.tier,
                lane=lane,
                published_at=pub_iso,
                discovered_at=now_iso,
                summary=clean_summary(body or display_title, max_chars=360),
                body_text=body[:8000],
                tags=tags,
                raw_metadata={"repo": source.options.get("repo", ""), "tag": tag},
            )
        )
        if len(items) >= max_items:
            break

    return items


@register_adapter("github_releases")
class GitHubReleasesAdapter(BaseAdapter):
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        repo = str(source.options.get("repo") or "").strip()
        per_page = int(source.options.get("per_page", 30))
        url = source.url or f"https://api.github.com/repos/{repo}/releases?per_page={per_page}"

        resp = ctx.http.get(url, use_cache=True, github_auth=True)
        if resp.not_modified:
            return AdapterResult(http_status=304, not_modified=True, latency_ms=resp.latency_ms)
        if resp.status_code != 200 or resp.error:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=resp.error or f"HTTP {resp.status_code}",
            )

        try:
            data = json.loads(resp.text)
        except json.JSONDecodeError as exc:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=f"GitHub JSON error: {exc}",
            )

        if not isinstance(data, list):
            return AdapterResult(http_status=200, latency_ms=resp.latency_ms, error="Expected JSON list")

        items = parse_github_releases(data, source, ctx.now_iso)
        return AdapterResult(items=items, http_status=200, latency_ms=resp.latency_ms)


@register_adapter("github_commits")
class GitHubCommitsAdapter(BaseAdapter):
    """Watches official spec repos (e.g., openai/openai-openapi) filtering out typo/example noise."""

    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        repo = str(source.options.get("repo") or "").strip()
        per_page = int(source.options.get("per_page", 20))
        url = source.url or f"https://api.github.com/repos/{repo}/commits?per_page={per_page}"

        resp = ctx.http.get(url, use_cache=True, github_auth=True)
        if resp.not_modified:
            return AdapterResult(http_status=304, not_modified=True, latency_ms=resp.latency_ms)
        if resp.status_code != 200 or resp.error:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=resp.error or f"HTTP {resp.status_code}",
            )

        try:
            data = json.loads(resp.text)
        except json.JSONDecodeError as exc:
            return AdapterResult(
                http_status=resp.status_code,
                latency_ms=resp.latency_ms,
                error=f"GitHub Commits JSON error: {exc}",
            )

        if not isinstance(data, list):
            return AdapterResult(http_status=200, latency_ms=resp.latency_ms, error="Expected JSON list")

        excl_raw = source.options.get(
            "exclude_commit_regex",
            r"(?i)^(?:typo|fix\s+typo|docs?:|example|readme|chore|ci:|lint|format|bump\s+actions|merge\s+pull\s+request)",
        )
        excl_pat = re.compile(excl_raw) if excl_raw else None
        max_items = int(source.options.get("max_items", 8))

        items: list[FeedItem] = []
        for entry in data:
            if not isinstance(entry, dict):
                continue
            sha = str(entry.get("sha") or "")[:12]
            commit = entry.get("commit") if isinstance(entry.get("commit"), dict) else {}
            message = str(commit.get("message") or "").strip()
            headline = message.splitlines()[0].strip() if message else ""
            if not headline or not sha:
                continue
            if excl_pat and excl_pat.search(headline):
                continue

            html_url = str(entry.get("html_url") or f"https://github.com/{repo}/commit/{sha}")
            author = commit.get("author") or commit.get("committer") or {}
            pub_raw = author.get("date") or ctx.now_iso
            dt = parse_datetime(pub_raw)
            pub_iso = isoformat_utc(dt) if dt else ctx.now_iso

            title_prefix = str(source.options.get("title_prefix") or source.name).strip()
            items.append(
                FeedItem(
                    id=make_item_id(source.id, f"commit::{sha}"),
                    title=f"{title_prefix}: {headline}",
                    url=html_url,
                    canonical_url=canonicalize_url(html_url),
                    source_id=source.id,
                    source_name=source.name,
                    entity=source.entity,
                    entity_type=source.entity_type,
                    tier=source.tier or "first_party_doc",
                    lane=source.lane,
                    published_at=pub_iso,
                    discovered_at=ctx.now_iso,
                    summary=clean_summary(message, max_chars=360),
                    body_text=message[:4000],
                    tags=["API_SDK"],
                    raw_metadata={"repo": repo, "sha": sha},
                )
            )
            if len(items) >= max_items:
                break

        return AdapterResult(items=items, http_status=200, latency_ms=resp.latency_ms)
