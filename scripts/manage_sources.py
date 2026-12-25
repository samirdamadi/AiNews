#!/usr/bin/env python3
"""CLI helper for managing, probing, adding, validating, and testing followed people & orgs."""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlparse

import yaml
from bs4 import BeautifulSoup

# Ensure repo root is importable when run as `python scripts/manage_sources.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from crawler.adapters import AdapterContext, get_adapter, list_adapters  # noqa: E402
from crawler.config_loader import (  # noqa: E402
    VALID_FILTER_MODES,
    ConfigValidationError,
    load_rules,
    load_sources,
)
from crawler.doc_diff import SemanticDocDiffer  # noqa: E402
from crawler.http_client import ResilientHttpClient  # noqa: E402
from crawler.models import VALID_ENTITY_TYPES, VALID_LANES  # noqa: E402
from crawler.scoring import ScoringEngine  # noqa: E402
from crawler.state import StateStore  # noqa: E402
from crawler.text_utils import isoformat_utc  # noqa: E402


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "custom_source"


def cmd_validate(args: argparse.Namespace) -> int:
    config_dir = Path(args.config_dir)
    try:
        sources = load_sources(config_dir / "sources.yaml")
        rules = load_rules(config_dir / "rules.yaml")
    except ConfigValidationError as exc:
        print(f"VALIDATION FAILED:\n{exc}", file=sys.stderr)
        return 1

    enabled = [s for s in sources if s.enabled]
    disabled = [s for s in sources if not s.enabled]
    by_type: dict[str, int] = {}
    by_lane: dict[str, int] = {}
    for s in enabled:
        by_type[s.entity_type] = by_type.get(s.entity_type, 0) + 1
        by_lane[s.lane] = by_lane.get(s.lane, 0) + 1

    print(f"OK: {len(sources)} total sources ({len(enabled)} enabled, {len(disabled)} opt-in disabled)")
    print(f"    By entity_type (enabled): {by_type}")
    print(f"    By lane (enabled):        {by_lane}")
    print(f"    Registered adapters:      {', '.join(list_adapters())}")
    print(f"    Impact rules loaded:      {len(rules.get('impact_rules') or {})}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    sources = load_sources(Path(args.config_dir) / "sources.yaml")
    rows = []
    for s in sources:
        if not args.all and not s.enabled:
            continue
        if args.lane and s.lane != args.lane:
            continue
        if args.entity_type and s.entity_type != args.entity_type:
            continue
        rows.append(s)

    print(f"{'ID':<32} {'TYPE':<12} {'LANE':<13} {'ADAPTER':<16} {'CADENCE':<8} {'STATUS':<8} ENTITY / NAME")
    print("-" * 120)
    for s in rows:
        st = "enabled" if s.enabled else "opt-in"
        print(
            f"{s.id:<32} {s.entity_type:<12} {s.lane:<13} {s.adapter:<16} "
            f"{str(s.interval_minutes) + 'm':<8} {st:<8} {s.entity} — {s.name}"
        )
    print(f"\nTotal shown: {len(rows)}")
    return 0


def discover_endpoints(url: str, http: ResilientHttpClient | None = None) -> dict[str, object]:
    """Probe a person/org URL for RSS/Atom feeds, llms.txt, sitemaps, and conditional GET headers."""
    client = http or ResilientHttpClient(timeout=12, max_retries=1)
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    discovered: list[dict[str, object]] = []
    seen_urls: set[str] = set()

    def check_candidate(cand_url: str, kind_hint: str) -> None:
        if cand_url in seen_urls:
            return
        seen_urls.add(cand_url)
        r = client.get(cand_url, use_cache=False, timeout=10)
        if r.status_code != 200:
            return
        ctype = (r.headers.get("Content-Type") or "").lower()
        head = r.text[:600].lstrip().lower()
        detected = ""
        if "<rss" in head or "<feed" in head or "<rdf:rdf" in head or "xml" in ctype and ("<channel" in head or "<entry" in head):
            detected = "rss"
        elif "<urlset" in head or "<sitemapindex" in head:
            detected = "sitemap"
        elif kind_hint == "llms_index" or cand_url.endswith("llms.txt"):
            if "http" in r.text or "](" in r.text:
                detected = "llms_index"
        elif cand_url.endswith(".md") or "text/markdown" in ctype:
            detected = "doc_diff"

        if detected:
            discovered.append({
                "adapter": detected,
                "url": r.final_url or cand_url,
                "status": r.status_code,
                "content_type": ctype.split(";")[0],
                "cors": r.headers.get("Access-Control-Allow-Origin", ""),
                "etag": bool(r.etag),
                "last_modified": bool(r.last_modified),
                "bytes": len(r.content),
            })

    # 1. Check the URL directly first
    root_resp = client.get(url, use_cache=False, timeout=12)
    root_head = root_resp.text[:600].lstrip().lower() if root_resp.status_code == 200 else ""
    if root_resp.status_code == 200:
        if "<rss" in root_head or "<feed" in root_head or "<rdf:rdf" in root_head:
            check_candidate(url, "rss")
        elif "<urlset" in root_head or "<sitemapindex" in root_head:
            check_candidate(url, "sitemap")
        elif url.endswith("llms.txt"):
            check_candidate(url, "llms_index")
        elif url.endswith(".md") or "text/markdown" in (root_resp.headers.get("Content-Type") or "").lower():
            check_candidate(url, "doc_diff")
        else:
            # Parse HTML <link rel="alternate"> feed tags
            soup = BeautifulSoup(root_resp.text, "html.parser")
            for link in soup.find_all("link", attrs={"rel": lambda v: v and "alternate" in str(v).lower()}):
                ltype = (link.get("type") or "").lower()
                href = (link.get("href") or "").strip()
                if href and any(t in ltype for t in ("rss", "atom", "xml")):
                    check_candidate(urljoin(root_resp.final_url or url, href), "rss")

    # 2. Probe standard machine-readable endpoints
    for path, hint in (
        ("/feed", "rss"),
        ("/feed/", "rss"),
        ("/feed.xml", "rss"),
        ("/rss.xml", "rss"),
        ("/atom.xml", "rss"),
        ("/index.xml", "rss"),
        ("/llms.txt", "llms_index"),
        ("/sitemap.xml", "sitemap"),
    ):
        check_candidate(origin + path, hint)

    return {
        "input_url": url,
        "root_status": root_resp.status_code,
        "discovered": discovered,
    }


def cmd_probe(args: argparse.Namespace) -> int:
    result = discover_endpoints(args.url)
    print(f"Probed: {result['input_url']} (root HTTP {result['root_status']})")
    found = result["discovered"]
    if not found:
        print("\nNo standard RSS, Atom, llms.txt, .md, or sitemap.xml endpoint found.")
        print("This site may require a bespoke adapter in crawler/adapters/ (see docs/ADDING_SOURCES.md).")
        return 0

    print("\nDiscovered machine-readable endpoints:")
    for idx, ep in enumerate(found, 1):
        print(
            f"  [{idx}] adapter={ep['adapter']:<11} HTTP {ep['status']}  "
            f"bytes={ep['bytes']:<7} ETag={ep['etag']} CORS={ep['cors'] or 'no'}  {ep['url']}"
        )

    best = found[0]
    host_slug = _slugify(urlparse(str(best["url"])).netloc.replace("www.", "").split(".")[0])
    entity_label = args.entity or args.name or host_slug.title()
    id_slug = _slugify(args.entity or args.name) if (args.entity or args.name) else host_slug
    print("\nSuggested config/sources.yaml snippet:")
    snippet = {
        "id": f"voice_{id_slug}" if args.entity_type == "person" else f"org_{id_slug}",
        "name": args.name or entity_label,
        "entity": entity_label,
        "entity_type": args.entity_type,
        "tier": "1B" if args.entity_type == "person" else "official_lab",
        "lane": "voices" if args.entity_type == "person" else "models_labs",
        "adapter": best["adapter"],
        "url": best["url"],
        "interval_minutes": 240 if args.entity_type == "person" else 60,
    }
    print(yaml.safe_dump([snippet], sort_keys=False))
    return 0


def add_source_to_yaml(
    sources_yaml_path: Path,
    entry: dict[str, object],
) -> None:
    """Append a validated source entry to config/sources.yaml cleanly."""
    # Validate against existing sources first
    existing = load_sources(sources_yaml_path)
    if any(s.id == entry["id"] for s in existing):
        raise ConfigValidationError(f"Source id {entry['id']!r} already exists in {sources_yaml_path}")

    raw_text = sources_yaml_path.read_text(encoding="utf-8")
    entry_yaml = yaml.safe_dump([entry], sort_keys=False, allow_unicode=True)
    # Indent by 2 spaces to align under top-level `sources:`
    indented = "\n".join("  " + ln if ln.strip() else "" for ln in entry_yaml.splitlines())
    updated = raw_text.rstrip() + "\n\n" + indented + "\n"

    # Write to a temp check first via load_sources on temp file so invalid YAML is never persisted
    with tempfile.TemporaryDirectory() as td:
        check_path = Path(td) / "sources.yaml"
        check_path.write_text(updated, encoding="utf-8")
        load_sources(check_path)

    sources_yaml_path.write_text(updated, encoding="utf-8", newline="\n")


def cmd_add_source(args: argparse.Namespace) -> int:
    sources_path = Path(args.config_dir) / "sources.yaml"
    sid = args.id or f"{'voice' if args.entity_type == 'person' else 'org'}_{_slugify(args.entity)}"

    entry: dict[str, object] = {
        "id": sid,
        "name": args.name or args.entity,
        "entity": args.entity,
        "entity_type": args.entity_type,
        "lane": args.lane,
        "adapter": args.adapter,
        "interval_minutes": args.interval,
    }
    if args.tier:
        entry["tier"] = args.tier
    if args.url:
        entry["url"] = args.url
    if args.disabled:
        entry["enabled"] = False
    if args.tags:
        entry["tags"] = list(args.tags)

    filt: dict[str, object] = {}
    if args.filter_mode and args.filter_mode != "pass_all":
        filt["mode"] = args.filter_mode
    if args.title_regex:
        filt["title_regex"] = args.title_regex
    if args.include_category:
        filt.setdefault("mode", "category_include")
        filt["include_categories"] = list(args.include_category)
    if filt:
        entry["filter"] = filt

    opts: dict[str, object] = {}
    if args.org:
        opts["org"] = args.org
    if args.repo:
        opts["repo"] = args.repo
    if args.path_regex:
        opts["path_regex"] = args.path_regex
    if args.substack or (args.url and ".substack.com" in args.url.lower()):
        opts["is_substack"] = True
    if args.escalate_cve:
        opts["escalate_cve_to_critical"] = True
    if opts:
        entry["options"] = opts

    try:
        add_source_to_yaml(sources_path, entry)
    except ConfigValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Added source '{sid}' ({args.entity}, {args.entity_type}, lane={args.lane}) to {sources_path}")
    return 0


def cmd_toggle(args: argparse.Namespace, enable: bool) -> int:
    """Toggle a source's enabled flag in-place while preserving YAML comments and formatting."""
    sources_path = Path(args.config_dir) / "sources.yaml"
    raw_text = sources_path.read_text(encoding="utf-8")
    lines = raw_text.splitlines()
    target_id = args.source_id

    block_start = -1
    block_end = len(lines)
    id_re = re.compile(rf"^(\s*)-\s+id:\s*['\"]?{re.escape(target_id)}['\"]?\s*(?:#.*)?$")
    next_item_re = re.compile(r"^\s*-\s+id:\s*")

    for i, ln in enumerate(lines):
        if id_re.match(ln):
            block_start = i
            for j in range(i + 1, len(lines)):
                if next_item_re.match(lines[j]):
                    block_end = j
                    break
            break

    if block_start < 0:
        print(f"Source id {target_id!r} not found", file=sys.stderr)
        return 1

    indent_match = re.match(r"^(\s*)-\s+", lines[block_start])
    field_indent = (indent_match.group(1) if indent_match else "  ") + "  "
    bool_str = "true" if enable else "false"
    enabled_re = re.compile(r"^(\s*)enabled:\s*(?:true|false)\b(.*)$", re.I)

    replaced = False
    for k in range(block_start + 1, block_end):
        m = enabled_re.match(lines[k])
        if m and m.group(1) == field_indent:
            lines[k] = f"{m.group(1)}enabled: {bool_str}{m.group(2)}"
            replaced = True
            break

    if not replaced:
        lines.insert(block_start + 1, f"{field_indent}enabled: {bool_str}")

    updated = "\n".join(lines) + "\n"
    with tempfile.TemporaryDirectory() as td:
        check_path = Path(td) / "sources.yaml"
        check_path.write_text(updated, encoding="utf-8")
        load_sources(check_path)

    sources_path.write_text(updated, encoding="utf-8", newline="\n")
    print(f"{'Enabled' if enable else 'Disabled'} source '{target_id}'")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    config_dir = Path(args.config_dir)
    sources = load_sources(config_dir / "sources.yaml")
    rules = load_rules(config_dir / "rules.yaml")
    src = next((s for s in sources if s.id == args.source_id), None)
    if src is None:
        print(f"Source id {args.source_id!r} not found", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory() as td:
        store = StateStore(Path(td))
        http = ResilientHttpClient(timeout=20, max_retries=2)
        ctx = AdapterContext(
            http=http,
            state=store,
            rules=rules,
            doc_differ=SemanticDocDiffer(rules),
            now_iso=isoformat_utc(),
            is_bootstrap=True,
        )
        adapter = get_adapter(src.adapter)
        res = adapter.fetch(src, ctx)

        print(f"Source: {src.id} ({src.name}) | adapter={src.adapter} | HTTP={res.http_status} | {res.latency_ms}ms")
        if res.error:
            print(f"Error:  {res.error}")
        print(f"Raw items fetched: {len(res.items)}")

        scorer = ScoringEngine(rules)
        accepted = []
        quarantined = []
        for it in res.items:
            scored = scorer.score_item(it, src)
            (quarantined if scored.quarantined else accepted).append(scored)

        print(f"\nAccepted ({len(accepted)}):")
        for it in accepted[:10]:
            rules_str = ", ".join(f"{h.rule}({h.delta:+d})" for h in it.score_breakdown)
            print(f"  [score={it.score:>3} lane={it.lane}] {it.published_at[:10]} | {it.title}")
            print(f"     url: {it.url}")
            print(f"     tags={it.tags} models={it.model_ids} rules=[{rules_str}]")

        if quarantined:
            print(f"\nQuarantined ({len(quarantined)}):")
            for it in quarantined[:10]:
                print(f"  [score={it.score:>3} reason={it.quarantine_reason}] {it.title}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Manage, discover, validate, and test followed people & organizations."
    )
    p.add_argument("--config-dir", default="config", help="Config directory (default: config)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("validate", help="Validate config/sources.yaml and config/rules.yaml")

    p_list = sub.add_parser("list", help="List configured people and organizations")
    p_list.add_argument("--lane", choices=VALID_LANES)
    p_list.add_argument("--entity-type", choices=VALID_ENTITY_TYPES)
    p_list.add_argument("--all", action="store_true", help="Include disabled opt-in sources")

    p_probe = sub.add_parser("probe", help="Auto-discover RSS/Atom/llms.txt/sitemap endpoints for a URL")
    p_probe.add_argument("url", help="Website, blog, or docs URL to inspect")
    p_probe.add_argument("--entity-type", choices=VALID_ENTITY_TYPES, default="person")
    p_probe.add_argument("--entity", default="")
    p_probe.add_argument("--name", default="")

    p_add = sub.add_parser("add-source", help="Add a new person or organization to config/sources.yaml")
    p_add.add_argument("--id", default="", help="Unique lowercase slug (auto-generated if omitted)")
    p_add.add_argument("--entity", required=True, help="Person or organization name (e.g., 'Ilya Sutskever')")
    p_add.add_argument("--name", default="", help="Source display name (defaults to entity)")
    p_add.add_argument("--entity-type", choices=VALID_ENTITY_TYPES, default="person")
    p_add.add_argument("--lane", choices=VALID_LANES, default="voices")
    p_add.add_argument("--adapter", choices=list_adapters(), default="rss")
    p_add.add_argument("--url", default="")
    p_add.add_argument("--tier", default="")
    p_add.add_argument("--interval", type=int, default=240)
    p_add.add_argument("--tag", dest="tags", action="append", default=[])
    p_add.add_argument("--filter-mode", choices=sorted(VALID_FILTER_MODES), default="pass_all")
    p_add.add_argument("--title-regex", default="")
    p_add.add_argument("--include-category", action="append", default=[])
    p_add.add_argument("--org", default="", help="Hugging Face org name (for adapter=hf_org)")
    p_add.add_argument("--repo", default="", help="GitHub owner/repo (for adapter=github_releases/commits)")
    p_add.add_argument("--path-regex", default="", help="Path regex (for adapter=sitemap/llms_index)")
    p_add.add_argument("--substack", action="store_true")
    p_add.add_argument("--escalate-cve", action="store_true")
    p_add.add_argument("--disabled", action="store_true")

    p_en = sub.add_parser("enable", help="Enable a disabled/opt-in source")
    p_en.add_argument("source_id")

    p_dis = sub.add_parser("disable", help="Disable an active source")
    p_dis.add_argument("source_id")

    p_test = sub.add_parser("test", help="Dry-run fetch & score a single source live")
    p_test.add_argument("source_id")

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "validate":
        return cmd_validate(args)
    if args.cmd == "list":
        return cmd_list(args)
    if args.cmd == "probe":
        return cmd_probe(args)
    if args.cmd == "add-source":
        return cmd_add_source(args)
    if args.cmd == "enable":
        return cmd_toggle(args, enable=True)
    if args.cmd == "disable":
        return cmd_toggle(args, enable=False)
    if args.cmd == "test":
        return cmd_test(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
