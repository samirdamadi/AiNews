"""Text, XML, HTML, URL, date, and token utilities for deterministic parsing."""

from __future__ import annotations

import email.utils
import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup, NavigableString, Tag

# Illegal XML 1.0 control characters
_INVALID_XML_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_TRACKING_PARAMS = frozenset({
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "utm_reader",
    "ref",
    "ref_src",
    "ref_url",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "source",
    "publication_id",
    "triedRedirect",
    "r",
})

_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "as", "is", "are", "was", "were", "be",
    "been", "being", "it", "its", "this", "that", "these", "those", "we",
    "our", "you", "your", "new", "now", "how", "why", "what", "when",
    "where", "who", "into", "over", "about", "more", "than", "out", "up",
    "all", "can", "will", "just", "has", "have", "had", "not", "no", "vs",
    "introducing", "announcing", "announcement", "update", "updates",
    "release", "released", "releasing", "launch", "launched", "launching",
    "available", "today", "blog", "post", "guide", "docs", "api",
})

_HUMAN_DATE_PATTERNS = [
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%m/%d/%Y",
]

_BARE_INDEX_PATHS = frozenset({
    "", "/", "/blog", "/blog/", "/news", "/news/", "/posts", "/posts/",
    "/articles", "/articles/", "/writing", "/writing/", "/essays", "/essays/",
    "/research", "/research/", "/engineering", "/engineering/",
})


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def isoformat_utc(dt: datetime | None = None) -> str:
    target = dt or now_utc()
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    else:
        target = target.astimezone(timezone.utc)
    return (
        f"{target.year:04d}-{target.month:02d}-{target.day:02d}"
        f"T{target.hour:02d}:{target.minute:02d}:{target.second:02d}Z"
    )


def strip_xml_hazards(raw: bytes | str) -> str:
    """Decode UTF-8 safely, strip UTF-8 BOM, and remove illegal XML 1.0 control chars."""
    if isinstance(raw, bytes):
        text = raw.decode("utf-8-sig", errors="replace")
    else:
        text = raw.lstrip("\ufeff")
    return _INVALID_XML_CHAR_RE.sub("", text)


def html_to_text(html_str: str, max_chars: int | None = None) -> str:
    """Extract clean plain text from HTML."""
    if not html_str:
        return ""
    if "<" not in html_str and "&" not in html_str:
        text = re.sub(r"\s+", " ", html_str).strip()
        return text[:max_chars] if max_chars else text
    soup = BeautifulSoup(html_str, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    if max_chars and len(text) > max_chars:
        return text[: max_chars - 1].rstrip() + "…"
    return text


def html_to_markdown(html_str: str) -> str:
    """Convert SSR documentation HTML into heading- and table-preserving Markdown for semantic diffing."""
    if not html_str:
        return ""
    soup = BeautifulSoup(html_str, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "iframe"]):
        tag.decompose()

    # Prefer main content container when present
    root = (
        soup.find("main")
        or soup.find("article")
        or soup.find(attrs={"role": "main"})
        or soup.find(id=re.compile(r"^(main|content|article|doc)", re.I))
        or soup.body
        or soup
    )

    lines: list[str] = []

    def render_inline(node: Tag | NavigableString) -> str:
        if isinstance(node, NavigableString):
            return re.sub(r"\s+", " ", str(node))
        if not isinstance(node, Tag):
            return ""
        name = node.name.lower()
        if name == "code":
            txt = node.get_text("", strip=True)
            return f"`{txt}`" if txt else ""
        if name in ("strong", "b"):
            inner = "".join(render_inline(c) for c in node.children).strip()
            return f"**{inner}**" if inner else ""
        if name == "a":
            inner = "".join(render_inline(c) for c in node.children).strip()
            href = (node.get("href") or "").strip()
            if inner and href and not href.startswith("#") and not href.startswith("javascript:"):
                return f"[{inner}]({href})"
            return inner
        if name == "br":
            return " "
        return "".join(render_inline(c) for c in node.children)

    def walk(el: Tag) -> None:
        for child in el.children:
            if not isinstance(child, Tag):
                continue
            name = child.name.lower()
            if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
                level = int(name[1])
                heading = re.sub(r"\s+", " ", child.get_text(" ", strip=True)).strip()
                if heading:
                    lines.append("")
                    lines.append(f"{'#' * min(level, 4)} {heading}")
            elif name == "table":
                rows = child.find_all("tr")
                if rows:
                    lines.append("")
                    for idx, tr in enumerate(rows):
                        cells = [
                            re.sub(r"\s+", " ", render_inline(td)).strip().replace("|", "\\|")
                            for td in tr.find_all(["th", "td"])
                        ]
                        if cells:
                            lines.append("| " + " | ".join(cells) + " |")
                            if idx == 0:
                                lines.append("| " + " | ".join(["---"] * len(cells)) + " |")
            elif name in ("p", "blockquote"):
                txt = re.sub(r"\s+", " ", render_inline(child)).strip()
                if txt:
                    prefix = "> " if name == "blockquote" else ""
                    lines.append(f"{prefix}{txt}")
            elif name == "pre":
                code_txt = child.get_text("\n", strip=True)
                if code_txt:
                    lines.append("```")
                    lines.append(code_txt)
                    lines.append("```")
            elif name in ("ul", "ol"):
                for li in child.find_all("li", recursive=False):
                    txt = re.sub(r"\s+", " ", render_inline(li)).strip()
                    if txt:
                        lines.append(f"- {txt}")
            else:
                walk(child)

    walk(root)
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned


def canonicalize_url(url: str, base_url: str = "") -> str:
    """Normalize a URL for Tier 1 deduplication (strips UTM params, www., trailing slash, .md variant)."""
    if not url:
        return ""
    resolved = urljoin(base_url, url.strip()) if base_url else url.strip()
    parsed = urlparse(resolved)
    if not parsed.scheme or not parsed.netloc:
        return resolved

    scheme = "https" if parsed.scheme.lower() in ("http", "https") else parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    if netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]

    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path.endswith(".md"):
        path = path[:-3]
    if path.endswith("/index.html"):
        path = path[:-11]
    elif path.endswith(".html"):
        path = path[:-5]
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")

    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    kept_params.sort()
    query = urlencode(kept_params)
    return urlunparse((scheme, netloc, path, "", query, ""))


def is_bare_index_url(url: str) -> bool:
    """Return True if URL points to a bare section index like /blog/ or /."""
    if not url:
        return True
    parsed = urlparse(url.strip())
    if parsed.query:
        return False
    return (parsed.path or "/").lower() in _BARE_INDEX_PATHS


def parse_datetime(value: str | int | float | None, default_year: int | None = None) -> datetime | None:
    """Parse RFC 2822, ISO-8601, Unix epoch, or common human date strings to UTC datetime."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if value <= 0:
            return None
        try:
            # Handle millisecond timestamps
            ts = value / 1000.0 if value > 1e12 else float(value)
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (ValueError, OSError, OverflowError):
            return None

    raw = str(value).strip()
    if not raw:
        return None

    # 1. ISO-8601 (only convert trailing Z/z to +00:00)
    iso_candidate = re.sub(r"[Zz]$", "+00:00", raw)
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt
    except ValueError:
        pass

    # 1.5 Guard against Hugo / CMS 4-digit sentinel years < 1900 (e.g. "Mon, 01 Jan 0001 00:00:00 GMT")
    # because Python's email.utils.parsedate_to_datetime misinterprets "0001" as 2-digit year 2001!
    # Match ONLY year positions (never RFC-2822 numeric timezone offsets like +0000, -0500, -0800, +0800).
    m_low_year = (
        re.match(r"^(0\d{3}|1[0-8]\d{2})[-/]", raw)
        or re.search(
            r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(0\d{3}|1[0-8]\d{2})\b",
            raw,
            re.I,
        )
        or re.search(
            r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(0\d{3}|1[0-8]\d{2})\b",
            raw,
            re.I,
        )
    )
    if m_low_year:
        y = int(m_low_year.group(1))
        if y == 0:
            return None
        return datetime(y, 1, 1, tzinfo=timezone.utc)

    # 2. RFC 2822 (RSS pubDate)
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            else:
                dt = dt.astimezone(timezone.utc)
            return dt
    except (TypeError, ValueError, IndexError):
        pass

    # 3. Clean ordinal suffixes ("July 9th, 2026") and month periods ("Dec. 3, 2026")
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", raw, flags=re.I)
    cleaned = re.sub(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.\s*",
        lambda m: ("Sep" if m.group(1).lower() == "sept" else m.group(1)) + " ",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"\bSept\b", "Sep", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    for fmt in _HUMAN_DATE_PATTERNS:
        try:
            dt = datetime.strptime(cleaned, fmt).replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue

    # 4. Month + Day without year (e.g., "Jul 9" in changelog headings) when default_year provided
    if default_year is not None:
        for fmt in ("%B %d", "%b %d"):
            try:
                dt = datetime.strptime(cleaned, fmt).replace(year=default_year, tzinfo=timezone.utc)
                return dt
            except ValueError:
                continue

    return None


def is_valid_published_date(dt: datetime | None, min_year: int = 2000) -> bool:
    """Reject undated CMS sentinel dates such as Hugo 0001-01-01."""
    if dt is None:
        return False
    return dt.year >= min_year


def make_item_id(source_id: str, unique_key: str) -> str:
    """Deterministic short ID stable across runs."""
    digest = hashlib.sha256(f"{source_id}::{unique_key}".encode("utf-8")).hexdigest()
    return digest[:16]


def slugify_anchor(heading: str) -> str:
    """Create a GitHub/Mintlify-style markdown heading anchor."""
    cleaned = re.sub(r"`([^`]+)`", r"\1", heading.lower().strip())
    cleaned = re.sub(r"[^a-z0-9\s\-]", "", cleaned)
    cleaned = re.sub(r"\s+", "-", cleaned).strip("-")
    return cleaned


def extract_model_ids(text: str, patterns: list[re.Pattern[str]]) -> list[str]:
    """Extract canonicalized model IDs (e.g., 'gpt-5.6', 'claude-4.5-sonnet')."""
    if not text:
        return []
    found: set[str] = set()
    for pat in patterns:
        for m in pat.finditer(text):
            raw = m.group(1) if m.lastindex else m.group(0)
            norm = re.sub(r"[\s_]+", "-", raw.strip().lower())
            norm = re.sub(r"-{2,}", "-", norm).strip("-")
            if len(norm) >= 3:
                found.add(norm)
    return sorted(found)


def tokenize_title(title: str) -> set[str]:
    """Stopword-stripped lowercase token set for Tier 3 Jaccard deduplication."""
    tokens = re.findall(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*", title.lower())
    return {t for t in tokens if len(t) > 1 and t not in _STOPWORDS}


def jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def clean_summary(text: str, max_chars: int = 360) -> str:
    cleaned = html_to_text(text)
    if len(cleaned) <= max_chars:
        return cleaned
    cut = cleaned[: max_chars - 1].rsplit(" ", 1)[0]
    return (cut if len(cut) > max_chars // 2 else cleaned[: max_chars - 1]).rstrip() + "…"
