"""Persistent state store for the orphan `data` branch / local data directory."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from crawler.models import FeedItem


def _safe_slug(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_\-\.]", "_", name)


class StateStore:
    """Manages snapshots, HTTP conditional-GET cache, crawl state, notifications, and output JSON."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.snapshots_dir = self.data_dir / "snapshots"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)

    def _read_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError):
            return default

    def _write_json(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False, sort_keys=False)
            fh.write("\n")
        tmp.replace(path)

    # --- HTTP conditional GET cache ---
    def load_http_cache(self) -> dict[str, dict[str, str]]:
        return self._read_json(self.data_dir / "http_cache.json", {})

    def save_http_cache(self, cache: dict[str, dict[str, str]]) -> None:
        self._write_json(self.data_dir / "http_cache.json", cache)

    # --- Crawl state (cadence tracking & bootstrap flag) ---
    def load_crawl_state(self) -> dict[str, Any]:
        return self._read_json(
            self.data_dir / "crawl_state.json",
            {"bootstrap_completed": False, "run_count": 0, "sources": {}},
        )

    def save_crawl_state(self, state: dict[str, Any]) -> None:
        self._write_json(self.data_dir / "crawl_state.json", state)

    # --- Notified IDs (strictly idempotent Telegram/Discord push alerts) ---
    def load_notified_ids(self) -> set[str]:
        raw = self._read_json(self.data_dir / "notified_ids.json", {"ids": []})
        if isinstance(raw, list):
            return set(str(x) for x in raw)
        return set(str(x) for x in (raw.get("ids") or []))

    def save_notified_ids(self, ids: set[str], updated_at: str) -> None:
        self._write_json(
            self.data_dir / "notified_ids.json",
            {"updated_at": updated_at, "ids": sorted(ids)},
        )

    # --- Doc-diff Markdown snapshots ---
    def load_doc_snapshot(self, source_id: str, target_key: str) -> str | None:
        path = self.snapshots_dir / "doc_diff" / _safe_slug(source_id) / f"{_safe_slug(target_key)}.md"
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def save_doc_snapshot(self, source_id: str, target_key: str, normalized_text: str) -> None:
        path = self.snapshots_dir / "doc_diff" / _safe_slug(source_id) / f"{_safe_slug(target_key)}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(normalized_text, encoding="utf-8", newline="\n")

    # --- Generic JSON snapshots (pricing oracles, llms_index, sitemap cache) ---
    def load_json_snapshot(self, namespace: str, key: str) -> Any:
        path = self.snapshots_dir / _safe_slug(namespace) / f"{_safe_slug(key)}.json"
        return self._read_json(path, None)

    def save_json_snapshot(self, namespace: str, key: str, data: Any) -> None:
        path = self.snapshots_dir / _safe_slug(namespace) / f"{_safe_slug(key)}.json"
        self._write_json(path, data)

    # --- Previous published/quarantined items for tiered retention ---
    def load_accepted_pool(self) -> list[FeedItem]:
        """Load pre-dedup accepted items so corroborating sources survive 304/tiered skips."""
        pool_path = self.snapshots_dir / "accepted_pool.json"
        if pool_path.exists():
            raw = self._read_json(pool_path, {})
            items = raw.get("items") if isinstance(raw, dict) else []
            out: list[FeedItem] = []
            for entry in items or []:
                try:
                    out.append(FeedItem.from_public_dict(entry))
                except (KeyError, TypeError, ValueError):
                    continue
            return out
        return self.load_previous_feed_items()

    def save_accepted_pool(self, items: list[FeedItem], updated_at: str) -> None:
        self._write_json(
            self.snapshots_dir / "accepted_pool.json",
            {
                "schema_version": 1,
                "updated_at": updated_at,
                "items": [it.to_public_dict() for it in items],
            },
        )

    def load_previous_feed_items(self) -> list[FeedItem]:
        raw = self._read_json(self.data_dir / "feed.json", {})
        items = raw.get("items") if isinstance(raw, dict) else []
        out: list[FeedItem] = []
        for entry in items or []:
            try:
                out.append(FeedItem.from_public_dict(entry))
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def load_previous_quarantine_items(self) -> list[FeedItem]:
        raw = self._read_json(self.data_dir / "quarantine.json", {})
        items = raw.get("items") if isinstance(raw, dict) else []
        out: list[FeedItem] = []
        for entry in items or []:
            try:
                out.append(FeedItem.from_public_dict(entry))
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def load_previous_status_items(self) -> list[FeedItem]:
        raw = self._read_json(self.data_dir / "status.json", {})
        items = raw.get("items") if isinstance(raw, dict) else []
        out: list[FeedItem] = []
        for entry in items or []:
            try:
                out.append(FeedItem.from_public_dict(entry))
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def load_previous_health(self) -> dict[str, dict[str, Any]]:
        raw = self._read_json(self.data_dir / "health.json", {})
        entries = raw.get("sources") if isinstance(raw, dict) else []
        return {e["source_id"]: e for e in (entries or []) if isinstance(e, dict) and "source_id" in e}

    # --- Output artifacts ---
    def save_feed(self, payload: dict[str, Any]) -> None:
        self._write_json(self.data_dir / "feed.json", payload)

    def save_diffs(self, payload: dict[str, Any]) -> None:
        self._write_json(self.data_dir / "diffs.json", payload)

    def save_quarantine(self, payload: dict[str, Any]) -> None:
        self._write_json(self.data_dir / "quarantine.json", payload)

    def save_health(self, payload: dict[str, Any]) -> None:
        self._write_json(self.data_dir / "health.json", payload)

    def save_status(self, payload: dict[str, Any]) -> None:
        self._write_json(self.data_dir / "status.json", payload)

    def save_text_artifact(self, filename: str, content: str) -> None:
        path = self.data_dir / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
