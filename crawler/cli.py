"""CLI entrypoint for running the deterministic AI news & doc-diff crawler."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from crawler.pipeline import run_pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic AI News & Silent API-Change Tracker crawler."
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=Path("config"),
        help="Directory containing sources.yaml and rules.yaml (default: config)",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Directory for snapshots, state, and output JSON/RSS files (default: data)",
    )
    parser.add_argument(
        "--force-all",
        action="store_true",
        help="Ignore tiered interval_minutes cadences and crawl all enabled sources.",
    )
    parser.add_argument(
        "--only-source",
        action="append",
        dest="only_sources",
        default=[],
        help="Run only the specified source ID(s). Can be repeated.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch, score, and print summary without writing state/output files or firing webhooks.",
    )
    parser.add_argument(
        "--site-url",
        default="",
        help="Public site URL for RSS channel <link> (e.g., https://user.github.io/repo/).",
    )
    parser.add_argument(
        "--feed-base-url",
        default="",
        help="Base URL where feed.xml/critical.xml are served (e.g., https://raw.githubusercontent.com/user/repo/data).",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=8,
        help="Concurrent workers for non-Substack sources (default: 8).",
    )

    args = parser.parse_args(argv)
    summary = run_pipeline(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
        force_all=args.force_all,
        only_source_ids=args.only_sources or None,
        dry_run=args.dry_run,
        site_url=args.site_url,
        feed_base_url=args.feed_base_url,
        max_workers=args.max_workers,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
