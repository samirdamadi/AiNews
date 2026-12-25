"""Lane 1 Critical-only Push Notifier (Telegram Bot & Discord Webhook).

Strictly idempotent via notified_ids.json and guarded against initial bootstrap spam.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import requests

from crawler.models import FeedItem
from crawler.text_utils import isoformat_utc, parse_datetime


@dataclass
class NotifyResult:
    sent_ids: list[str] = field(default_factory=list)
    skipped_bootstrap: bool = False
    skipped_unconfigured: bool = False
    errors: list[str] = field(default_factory=list)


def _format_diff_preview(item: FeedItem, max_chars: int = 700) -> str:
    if not item.diff_hunks:
        return ""
    lines: list[str] = []
    for hunk in item.diff_hunks[:2]:
        lines.append(f"[{hunk.section}]")
        for ln in hunk.unified_diff.splitlines():
            if ln.startswith(("+", "-")) and not ln.startswith(("+++", "---")):
                lines.append(ln)
    text = "\n".join(lines).strip()
    if len(text) > max_chars:
        text = text[: max_chars - 3].rstrip() + "..."
    return text


def format_telegram_message(item: FeedItem) -> str:
    tags = " ".join(f"#{t.lower()}" for t in item.tags[:4])
    parts = [
        f"🚨 CRITICAL AI ALERT — {item.entity}",
        f"{item.title}",
        "",
    ]
    if item.summary:
        parts.append(item.summary[:400])
    diff_prev = _format_diff_preview(item, max_chars=700)
    if diff_prev:
        parts.append("")
        parts.append(diff_prev)
    parts.append("")
    parts.append(f"Link: {item.url}")
    if tags:
        parts.append(tags)
    msg = "\n".join(parts)
    return msg[:3900]


def format_discord_payload(item: FeedItem) -> dict[str, Any]:
    diff_prev = _format_diff_preview(item, max_chars=900)
    desc = item.summary[:500] if item.summary else ""
    if diff_prev:
        safe_diff = diff_prev.replace("```", "` ` `")
        desc = f"{desc}\n\n```diff\n{safe_diff}\n```".strip()
    fields = [
        {"name": "Entity", "value": item.entity or "Unknown", "inline": True},
        {"name": "Tags", "value": ", ".join(item.tags) or "CRITICAL", "inline": True},
        {"name": "Score", "value": str(item.score), "inline": True},
    ]
    embed: dict[str, Any] = {
        "title": item.title[:250],
        "description": desc[:3800],
        "color": 15158332,  # crimson red
        "fields": fields,
    }
    if item.url and urlparse(item.url).scheme.lower() in ("http", "https"):
        embed["url"] = item.url
    pub_dt = parse_datetime(item.published_at)
    if pub_dt is not None:
        embed["timestamp"] = isoformat_utc(pub_dt)
    return {
        "content": f"🚨 **Critical AI Alert ({item.entity})**",
        "embeds": [embed],
    }


def send_critical_notifications(
    critical_items: list[FeedItem],
    notified_ids: set[str],
    *,
    is_bootstrap: bool,
    bootstrap_source_ids: set[str] | None = None,
    telegram_bot_token: str | None = None,
    telegram_chat_id: str | None = None,
    discord_webhook_url: str | None = None,
    session: requests.Session | None = None,
    dry_run: bool = False,
) -> NotifyResult:
    """Send Telegram / Discord push alerts for brand-new Lane 1 Critical items only."""
    result = NotifyResult()

    # Bootstrap guard: on initial snapshot seed, record all existing IDs without firing webhooks!
    if is_bootstrap:
        result.skipped_bootstrap = True
        for item in critical_items:
            if item.lane == "critical":
                notified_ids.add(item.id)
        return result

    # Per-source bootstrap guard: newly added sources seed baseline IDs silently on their first crawl
    boot_srcs = bootstrap_source_ids or set()
    if boot_srcs:
        for item in critical_items:
            if item.lane == "critical" and item.source_id in boot_srcs:
                notified_ids.add(item.id)

    tg_token = (telegram_bot_token if telegram_bot_token is not None else os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    tg_chat = (telegram_chat_id if telegram_chat_id is not None else os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    dc_url = (discord_webhook_url if discord_webhook_url is not None else os.environ.get("DISCORD_WEBHOOK_URL", "")).strip()

    has_tg = bool(tg_token and tg_chat)
    has_dc = bool(dc_url)

    pending = [it for it in critical_items if it.lane == "critical" and it.id not in notified_ids]
    if not pending:
        return result

    if not has_tg and not has_dc:
        result.skipped_unconfigured = True
        # Still mark IDs as seen so enabling webhooks later doesn't replay months-old backlog
        for item in pending:
            notified_ids.add(item.id)
        return result

    sess = session or requests.Session()

    for item in pending:
        tg_key = f"tg:{item.id}"
        dc_key = f"dc:{item.id}"
        tg_done = (not has_tg) or (tg_key in notified_ids)
        dc_done = (not has_dc) or (dc_key in notified_ids)

        if has_tg and not tg_done:
            if dry_run:
                tg_done = True
            else:
                try:
                    r = sess.post(
                        f"https://api.telegram.org/bot{tg_token}/sendMessage",
                        json={
                            "chat_id": tg_chat,
                            "text": format_telegram_message(item),
                            "disable_web_page_preview": True,
                        },
                        timeout=15,
                    )
                    if r.status_code < 300:
                        tg_done = True
                        notified_ids.add(tg_key)
                    else:
                        result.errors.append(f"Telegram HTTP {r.status_code} for {item.id}: {r.text[:200]}")
                except requests.RequestException as exc:
                    result.errors.append(f"Telegram error for {item.id}: {exc}")

        if has_dc and not dc_done:
            if dry_run:
                dc_done = True
            else:
                try:
                    r = sess.post(
                        dc_url,
                        json=format_discord_payload(item),
                        timeout=15,
                    )
                    if r.status_code < 300:
                        dc_done = True
                        notified_ids.add(dc_key)
                    else:
                        result.errors.append(f"Discord HTTP {r.status_code} for {item.id}: {r.text[:200]}")
                except requests.RequestException as exc:
                    result.errors.append(f"Discord error for {item.id}: {exc}")

        if tg_done and dc_done:
            notified_ids.discard(tg_key)
            notified_ids.discard(dc_key)
            notified_ids.add(item.id)
            result.sent_ids.append(item.id)

    return result
