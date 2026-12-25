"""Stage 2: Heading-scoped Semantic Markdown/HTML Doc-Diff Engine (Zero LLM)."""

from __future__ import annotations

import difflib
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from crawler.models import DiffHunk
from crawler.text_utils import (
    clean_summary,
    html_to_markdown,
    isoformat_utc,
    now_utc,
    parse_datetime,
    slugify_anchor,
)

_FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")
_EXPLICIT_ANCHOR_RE = re.compile(r"\s*\{#([a-zA-Z0-9_\-]+)\}\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_MONTH_NAMES = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_MONTH_ONLY_RE = re.compile(
    r"^(January|February|March|April|May|June|July|August|September|October|November|December)(?:\s+(20\d{2}))?$",
    re.I,
)
_DATE_HEADING_RE = re.compile(
    r"(?:(?P<iso>\d{4}[-/]\d{1,2}[-/]\d{1,2})"
    r"|(?P<mdy>(?:Jan(?:uary|\.)?|Feb(?:ruary|\.)?|Mar(?:ch|\.)?|Apr(?:il|\.)?|May|Jun(?:e|\.)?|"
    r"Jul(?:y|\.)?|Aug(?:ust|\.)?|Sept?\.?(?:ember)?|Oct(?:ober|\.)?|Nov(?:ember|\.)?|Dec(?:ember|\.)?)"
    r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,\s*\d{4})?)"
    r"|(?P<dmy>\d{1,2}(?:st|nd|rd|th)?\s+"
    r"(?:Jan(?:uary|\.)?|Feb(?:ruary|\.)?|Mar(?:ch|\.)?|Apr(?:il|\.)?|May|Jun(?:e|\.)?|"
    r"Jul(?:y|\.)?|Aug(?:ust|\.)?|Sept?\.?(?:ember)?|Oct(?:ober|\.)?|Nov(?:ember|\.)?|Dec(?:ember|\.)?)"
    r"(?:,?\s*\d{4})?))",
    re.I,
)


@dataclass
class DocSection:
    heading: str
    level: int
    anchor: str
    lines: list[str]

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip()


def normalize_doc_content(
    raw_content: str,
    *,
    fmt: str = "markdown",
    volatile_patterns: list[re.Pattern[str]] | None = None,
) -> str:
    """Normalize Markdown or HTML doc content for deterministic hashing & diffing."""
    text = raw_content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if fmt == "html":
        text = html_to_markdown(text)
    else:
        # Strip YAML / Mintlify frontmatter block
        text = _FRONTMATTER_RE.sub("", text, count=1)

    out_lines: list[str] = []
    v_pats = volatile_patterns or []
    for line in text.split("\n"):
        stripped_right = line.rstrip()
        if any(p.search(stripped_right) for p in v_pats):
            continue
        out_lines.append(stripped_right)

    normalized = "\n".join(out_lines)
    # Collapse excessive blank lines while preserving section structure
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized


def content_hash(normalized_text: str) -> str:
    return hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()


def split_into_sections(normalized_md: str) -> list[DocSection]:
    """Split normalized Markdown into ordered heading-scoped sections, ignoring code fences."""
    sections: list[DocSection] = []
    current_heading = "Overview"
    current_level = 0
    current_explicit_anchor = ""
    current_lines: list[str] = []
    in_fence = False
    seen_anchors: dict[str, int] = {}

    def flush() -> None:
        if not current_lines and current_level == 0:
            return
        if current_explicit_anchor:
            base_anchor = current_explicit_anchor
        else:
            base_anchor = slugify_anchor(current_heading) if current_level > 0 else ""
        if base_anchor:
            count = seen_anchors.get(base_anchor, 0)
            seen_anchors[base_anchor] = count + 1
            anchor = f"{base_anchor}-{count}" if count > 0 else base_anchor
        else:
            anchor = ""
        sections.append(
            DocSection(
                heading=current_heading,
                level=current_level,
                anchor=anchor,
                lines=list(current_lines),
            )
        )

    for line in normalized_md.split("\n"):
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            current_lines.append(line)
            continue

        if not in_fence:
            m = _HEADING_RE.match(line)
            if m:
                flush()
                current_level = len(m.group(1))
                raw_heading = m.group(2).strip()
                am = _EXPLICIT_ANCHOR_RE.search(raw_heading)
                if am:
                    current_explicit_anchor = am.group(1).strip()
                    current_heading = _EXPLICIT_ANCHOR_RE.sub("", raw_heading).strip()
                else:
                    current_explicit_anchor = ""
                    current_heading = raw_heading
                current_lines = [line]
                continue

        current_lines.append(line)

    flush()
    return sections


class SemanticDocDiffer:
    """Compares two document snapshots and emits DiffHunks ONLY when high-signal markers fire."""

    def __init__(self, rules: dict[str, Any]) -> None:
        dd = rules.get("doc_diff") or {}
        self.volatile_patterns = [re.compile(p) for p in (dd.get("volatile_line_patterns") or [])]
        self.numeric_patterns = [re.compile(p) for p in (dd.get("numeric_rate_table_patterns") or [])]
        self.api_patterns = [re.compile(p) for p in (dd.get("api_surface_patterns") or [])]
        self.behavioral_patterns = [re.compile(p) for p in (dd.get("behavioral_billing_patterns") or [])]

    def normalize(self, raw_content: str, fmt: str = "markdown") -> str:
        return normalize_doc_content(raw_content, fmt=fmt, volatile_patterns=self.volatile_patterns)

    def _fence_mask(self, lines: list[str]) -> set[str]:
        """Return set of raw lines occurring inside fenced code blocks so '# comment' isn't misread as heading."""
        in_fence = False
        fenced_lines: set[str] = set()
        for ln in lines:
            if _FENCE_RE.match(ln):
                in_fence = not in_fence
                continue
            if in_fence:
                fenced_lines.add(ln.strip())
        return fenced_lines

    def _classify_changed_lines(
        self,
        changed_lines: list[str],
        *,
        heading_changed: bool = False,
        fenced_lines: set[str] | None = None,
    ) -> list[str]:
        triggers: set[str] = set()
        fenced = fenced_lines or set()
        if heading_changed:
            triggers.add("API_SURFACE:heading_change")
        for line in changed_lines:
            cleaned = line.strip()
            if not cleaned:
                continue
            in_code = cleaned in fenced
            if any(p.search(cleaned) for p in self.numeric_patterns):
                triggers.add("NUMERIC_RATE_TABLE")
            for p in self.api_patterns:
                # Never treat '# comment' inside a fenced code block as a Markdown heading
                if in_code and p.pattern.startswith("^#"):
                    continue
                if p.search(cleaned):
                    triggers.add("API_SURFACE")
                    break
            if any(p.search(cleaned) for p in self.behavioral_patterns):
                triggers.add("BEHAVIORAL_BILLING")
        return sorted(triggers)

    def diff_documents(
        self,
        old_normalized: str,
        new_normalized: str,
        *,
        max_hunk_lines: int = 40,
    ) -> list[DiffHunk]:
        """Return semantic high-signal DiffHunks between old and new normalized documents."""
        if content_hash(old_normalized) == content_hash(new_normalized):
            return []

        old_sections = split_into_sections(old_normalized)
        new_sections = split_into_sections(new_normalized)

        # Index sections by (heading.lower(), occurrence_idx)
        def index_sections(secs: list[DocSection]) -> dict[tuple[str, int], DocSection]:
            counts: dict[str, int] = {}
            out: dict[tuple[str, int], DocSection] = {}
            for s in secs:
                key = s.heading.lower()
                idx = counts.get(key, 0)
                counts[key] = idx + 1
                out[(key, idx)] = s
            return out

        old_map = index_sections(old_sections)
        new_map = index_sections(new_sections)

        ordered_keys: list[tuple[str, int]] = []
        seen: set[tuple[str, int]] = set()
        for s in new_sections:
            k = (s.heading.lower(), sum(1 for x in ordered_keys if x[0] == s.heading.lower()))
            if k in new_map and k not in seen:
                ordered_keys.append(k)
                seen.add(k)
        for k in old_map:
            if k not in seen:
                ordered_keys.append(k)
                seen.add(k)

        hunks: list[DiffHunk] = []

        for key in ordered_keys:
            old_sec = old_map.get(key)
            new_sec = new_map.get(key)

            if old_sec and new_sec:
                if old_sec.lines == new_sec.lines:
                    continue
                diff_lines = list(
                    difflib.unified_diff(
                        old_sec.lines,
                        new_sec.lines,
                        fromfile="before",
                        tofile="after",
                        n=2,
                        lineterm="",
                    )
                )
                added = [ln[1:] for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++")]
                removed = [ln[1:] for ln in diff_lines if ln.startswith("-") and not ln.startswith("---")]
                # Skip pure whitespace/punctuation-only edits where alphanumeric content didn't change
                old_norm_join = re.sub(r"\s+", " ", " ".join(removed)).strip()
                new_norm_join = re.sub(r"\s+", " ", " ".join(added)).strip()
                if old_norm_join == new_norm_join:
                    continue

                fenced = self._fence_mask(old_sec.lines) | self._fence_mask(new_sec.lines)
                triggers = self._classify_changed_lines(
                    added + removed,
                    heading_changed=False,
                    fenced_lines=fenced,
                )
                if not triggers:
                    continue

                trimmed = diff_lines[2:]  # drop --- before / +++ after header
                if len(trimmed) > max_hunk_lines:
                    trimmed = trimmed[:max_hunk_lines] + [f"... ({len(trimmed) - max_hunk_lines} more diff lines)"]

                hunks.append(
                    DiffHunk(
                        section=new_sec.heading,
                        anchor=new_sec.anchor,
                        unified_diff="\n".join(trimmed),
                        triggers=triggers,
                        added_lines=added[:12],
                        removed_lines=removed[:12],
                    )
                )

            elif new_sec and not old_sec:
                added = list(new_sec.lines)
                triggers = self._classify_changed_lines(added, heading_changed=True)
                if not triggers:
                    continue
                preview = [f"+{ln}" for ln in added[:max_hunk_lines]]
                if len(added) > max_hunk_lines:
                    preview.append(f"... (+{len(added) - max_hunk_lines} more lines)")
                hunks.append(
                    DiffHunk(
                        section=f"[Added] {new_sec.heading}",
                        anchor=new_sec.anchor,
                        unified_diff="\n".join(preview),
                        triggers=triggers,
                        added_lines=added[:12],
                        removed_lines=[],
                    )
                )

            elif old_sec and not new_sec:
                removed = list(old_sec.lines)
                triggers = self._classify_changed_lines(removed, heading_changed=True)
                if not triggers:
                    continue
                preview = [f"-{ln}" for ln in removed[:max_hunk_lines]]
                if len(removed) > max_hunk_lines:
                    preview.append(f"... (-{len(removed) - max_hunk_lines} more lines)")
                hunks.append(
                    DiffHunk(
                        section=f"[Removed] {old_sec.heading}",
                        anchor=old_sec.anchor,
                        unified_diff="\n".join(preview),
                        triggers=triggers,
                        added_lines=[],
                        removed_lines=removed[:12],
                    )
                )

        return hunks


def extract_markdown_changelog_entries(
    normalized_md: str,
    base_url: str,
    *,
    max_entries: int = 8,
    year_aware: bool = False,
    now_dt: datetime | None = None,
) -> list[dict[str, Any]]:
    """Extract dated changelog entries from first-party Markdown changelog docs.

    Handles:
    - ISO / full date headings with body (`## December 18, 2026 {#12-18-2026}`, `#### Dec. 3, 2026`)
    - Parent date containers with child subheadings (`## Date: 2026-12-14` -> `### DeepSeek-V4.1 Update`)
    - Year + month/day headings (`# 2026` -> `## Jul 9`)
    - Month-only containers with child subheadings (`## December` -> `### Ramp limits`, xAI style)
    """
    sections = split_into_sections(normalized_md)
    entries: list[dict[str, Any]] = []
    ref_now = now_dt or now_utc()
    current_year = ref_now.year
    explicit_year_seen = False

    # Active container state when a date or month heading has no direct body lines
    active_container_level: int | None = None
    active_container_dt: datetime | None = None
    active_container_is_month_only = False
    last_month_num: int | None = None

    def _clean_title(raw: str) -> str:
        t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", raw)
        t = re.sub(r"^[-*•>]\s+", "", t).strip()
        t = re.sub(r"^\[card\]\s*", "", t, flags=re.I).strip()
        t = re.sub(r"[*_`#]", "", t).strip()
        t = re.sub(r"\s+", " ", t).strip()
        if len(t) > 140:
            t = t[:137].rstrip() + "…"
        return t

    def _clamp_inferred_dt(dt: datetime, has_explicit_year: bool) -> datetime:
        if not has_explicit_year and dt > (ref_now + timedelta(days=2)):
            try:
                return dt.replace(year=dt.year - 1)
            except ValueError:
                return dt - timedelta(days=365)
        return dt

    for sec in sections:
        heading = sec.heading.strip()
        if not heading or sec.level == 0:
            continue

        # Reset active parent date/month container when heading level pops back up
        if active_container_level is not None and sec.level <= active_container_level:
            active_container_level = None
            active_container_dt = None
            active_container_is_month_only = False

        body_lines = [ln for ln in sec.lines[1:] if ln.strip() and not re.match(r"^[-*_]{3,}\s*$", ln.strip())]

        # 1. Year-only container headings (e.g. "## 2026" or "## 2025 Release Notes")
        ym = _YEAR_RE.search(heading)
        mm_only = _MONTH_ONLY_RE.match(heading)
        dm = _DATE_HEADING_RE.search(heading)

        if ym and not dm and not mm_only and len(heading) <= 32:
            current_year = int(ym.group(1))
            explicit_year_seen = True
            last_month_num = None
            continue

        # 2. Month-only container headings (e.g. "## December", "## November", "## December 2026")
        if mm_only and not dm:
            m_name = mm_only.group(1).lower()
            m_num = _MONTH_NAMES[m_name]
            if mm_only.group(2):
                current_year = int(mm_only.group(2))
                explicit_year_seen = True
            else:
                if last_month_num is not None and m_num > last_month_num:
                    # Reverse-chronological rollover (e.g., January -> December of prior year)
                    current_year -= 1
                elif not explicit_year_seen and m_num > ref_now.month:
                    current_year = ref_now.year - 1
            last_month_num = m_num
            container_dt = datetime(current_year, m_num, 1, tzinfo=timezone.utc)
            if not body_lines:
                active_container_level = sec.level
                active_container_dt = container_dt
                active_container_is_month_only = True
                continue
            # Month heading with direct body lines
            title = _clean_title(body_lines[0]) or f"Changelog update ({heading})"
            entry_url = f"{base_url}#{sec.anchor}" if sec.anchor else base_url
            entries.append({
                "key": f"{container_dt.strftime('%Y-%m-%d')}::{slugify_anchor(title)[:48]}",
                "title": title,
                "url": entry_url,
                "published_at": isoformat_utc(container_dt),
                "summary": clean_summary("\n".join(body_lines[:6]), max_chars=360),
                "body_text": "\n".join(body_lines),
            })
            if len(entries) >= max_entries:
                break
            continue

        # 3. Direct dated heading (e.g., "## Dec 18, 2026", "### Jul 9", "## Date: 2026-12-14", "#### Dec. 3, 2026")
        if dm:
            date_str = dm.group(0)
            has_yr = bool(_YEAR_RE.search(date_str))
            dt = parse_datetime(date_str, default_year=current_year)
            if dt is None:
                continue
            dt = _clamp_inferred_dt(dt, has_explicit_year=has_yr or (year_aware and explicit_year_seen))
            if has_yr:
                current_year = dt.year
                explicit_year_seen = True
            last_month_num = dt.month

            if not body_lines:
                # Date container heading (e.g. DeepSeek `## Date: 2026-12-14` -> `### DeepSeek-V4.1 Update`)
                active_container_level = sec.level
                active_container_dt = dt
                active_container_is_month_only = False
                continue

            remainder = heading.replace(date_str, "")
            remainder = re.sub(r"(?i)\bdate\s*:", "", remainder).strip(" :-–—|")
            title = _clean_title(remainder) if len(remainder) >= 8 else _clean_title(body_lines[0])
            if not title:
                title = f"Changelog update ({dt.strftime('%Y-%m-%d')})"

            entry_url = f"{base_url}#{sec.anchor}" if sec.anchor else base_url
            entries.append({
                "key": f"{dt.strftime('%Y-%m-%d')}::{slugify_anchor(title)[:48]}",
                "title": title,
                "url": entry_url,
                "published_at": isoformat_utc(dt),
                "summary": clean_summary("\n".join(body_lines[:6]), max_chars=360),
                "body_text": "\n".join(body_lines),
            })
            if len(entries) >= max_entries:
                break
            continue

        # 4. Child subsection under an active date or month container (DeepSeek / xAI style)
        if active_container_dt is not None and active_container_level is not None and sec.level > active_container_level:
            if not body_lines:
                continue
            dt = active_container_dt
            if active_container_is_month_only:
                # Look for an explicit date inside the first 3 lines of the entry body (e.g. "November 19, 2026")
                body_head = " ".join(body_lines[:3])
                bm = _DATE_HEADING_RE.search(body_head)
                if bm:
                    parsed_body_dt = parse_datetime(bm.group(0), default_year=active_container_dt.year)
                    if parsed_body_dt and parsed_body_dt.month == active_container_dt.month:
                        dt = parsed_body_dt
            title = _clean_title(heading)
            if not title:
                continue
            entry_url = f"{base_url}#{sec.anchor}" if sec.anchor else base_url
            entries.append({
                "key": f"{dt.strftime('%Y-%m-%d')}::{slugify_anchor(title)[:48]}",
                "title": title,
                "url": entry_url,
                "published_at": isoformat_utc(dt),
                "summary": clean_summary("\n".join(body_lines[:6]), max_chars=360),
                "body_text": "\n".join(body_lines),
            })
            if len(entries) >= max_entries:
                break

    return entries
