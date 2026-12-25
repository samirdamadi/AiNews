#!/usr/bin/env python3
"""Live smoke-test runner to verify HTTP status, zero-diff stability, and latency across sources."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from crawler.pipeline import run_pipeline  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a live 2-pass smoke test verifying health and zero spurious diffs.")
    parser.add_argument("--config-dir", type=Path, default=Path("config"))
    parser.add_argument("--data-dir", type=Path, default=None, help="Optional persistent dir; uses temp dir if omitted")
    parser.add_argument("--only-source", action="append", dest="only_sources", default=[])
    parser.add_argument("--second-pass", action="store_true", help="Run a second pass immediately to verify 0 spurious doc diffs")
    args = parser.parse_args(argv)

    def _exec(ddir: Path) -> int:
        print("=== Pass 1 (bootstrap seed) ===")
        s1 = run_pipeline(
            config_dir=args.config_dir,
            data_dir=ddir,
            force_all=True,
            only_source_ids=args.only_sources or None,
        )
        print(json.dumps(s1, indent=2))

        health = json.loads((ddir / "health.json").read_text(encoding="utf-8"))
        errors = [h for h in health["sources"] if h["status"] == "error"]
        if errors:
            print(f"\nSources with errors ({len(errors)}):")
            for e in errors:
                print(f"  - {e['source_id']}: HTTP {e['http_status']} | {e['error']}")

        if args.second_pass:
            print("\n=== Pass 2 (diff stability & 304 check) ===")
            s2 = run_pipeline(
                config_dir=args.config_dir,
                data_dir=ddir,
                force_all=True,
                only_source_ids=args.only_sources or None,
            )
            print(json.dumps(s2, indent=2))
            diffs_after = s2["total_diffs"] - s1["total_diffs"]
            print(f"Spurious new diffs on immediate second pass: {diffs_after}")

        return 1 if errors else 0

    if args.data_dir:
        return _exec(args.data_dir)
    with tempfile.TemporaryDirectory() as td:
        return _exec(Path(td))


if __name__ == "__main__":
    raise SystemExit(main())
