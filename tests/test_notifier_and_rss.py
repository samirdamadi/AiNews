"""Tests for Lane 1 Critical Notifier (bootstrap guard + idempotency) & RSS 2.0 export."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from crawler.models import DiffHunk, FeedItem
from crawler.notifier import (
    format_discord_payload,
    format_telegram_message,
    send_critical_notifications,
)
from crawler.rss_export import build_rss_xml


def _crit_item(item_id: str, lane: str = "critical") -> FeedItem:
    return FeedItem(
        id=item_id,
        title="OpenAI Prompt Caching Guide changed: Pricing and TTL",
        url="https://developers.openai.com/api/docs/guides/prompt-caching.md#pricing-and-ttl",
        canonical_url="https://developers.openai.com/api/docs/guides/prompt-caching",
        source_id="openai_docs_watch",
        source_name="OpenAI Docs",
        entity="OpenAI",
        entity_type="organization",
        lane=lane,
        published_at="2026-12-25T00:00:00Z",
        discovered_at="2026-12-25T00:00:00Z",
        summary="GPT-5.6 introduces 1.25x cache write surcharge.",
        tags=["COST_CACHE_BILLING"],
        score=170,
        diff_hunks=[
            DiffHunk(
                section="Pricing and TTL",
                anchor="pricing-and-ttl",
                unified_diff="- Cache writes have no fee.\n+ Cache writes incur a 1.25x surcharge (]]> safe).",
                triggers=["NUMERIC_RATE_TABLE"],
            )
        ],
    )


def test_notifier_bootstrap_guard_and_strict_idempotency():
    sent_requests: list[tuple[str, dict]] = []

    class FakeResp:
        status_code = 200
        text = "ok"

    class FakeSession:
        def post(self, url, json=None, timeout=15):
            sent_requests.append((url, json))
            return FakeResp()

    notified: set[str] = set()
    item1 = _crit_item("crit_1")
    lane2_item = _crit_item("lab_1", lane="models_labs")

    # 1. Bootstrap run MUST suppress webhooks and mark existing IDs seen
    r_boot = send_critical_notifications(
        [item1, lane2_item],
        notified,
        is_bootstrap=True,
        telegram_bot_token="tok",
        telegram_chat_id="123",
        discord_webhook_url="https://discord.example/hook",
        session=FakeSession(),
    )
    assert r_boot.skipped_bootstrap is True
    assert len(sent_requests) == 0
    assert "crit_1" in notified
    assert "lab_1" not in notified

    # 2. Normal run with same item1 + new item2 + Lane 2 item -> ONLY item2 fires!
    item2 = _crit_item("crit_2")
    r_run2 = send_critical_notifications(
        [item1, item2, lane2_item],
        notified,
        is_bootstrap=False,
        telegram_bot_token="tok",
        telegram_chat_id="123",
        discord_webhook_url="https://discord.example/hook",
        session=FakeSession(),
    )
    assert r_run2.sent_ids == ["crit_2"]
    assert len(sent_requests) == 2  # 1 Telegram + 1 Discord
    assert "1.25x surcharge" in sent_requests[0][1]["text"]
    assert sent_requests[1][1]["embeds"][0]["title"] == item2.title

    # 3. Third run with identical items -> ZERO duplicate alerts!
    r_run3 = send_critical_notifications(
        [item1, item2],
        notified,
        is_bootstrap=False,
        telegram_bot_token="tok",
        telegram_chat_id="123",
        discord_webhook_url="https://discord.example/hook",
        session=FakeSession(),
    )
    assert r_run3.sent_ids == []
    assert len(sent_requests) == 2


def test_notifier_formats_and_rss_xml_valid_with_cdata_escape():
    c = _crit_item("crit_99")
    assert "CRITICAL AI ALERT" in format_telegram_message(c)
    dc = format_discord_payload(c)
    assert dc["embeds"][0]["url"] == c.url

    xml_str = build_rss_xml(
        [c],
        title="Critical Feed",
        description="Lane 1 only",
        site_url="https://user.github.io/AiResearcher/",
        feed_url="https://user.github.io/AiResearcher/critical.xml",
    )
    # Must parse cleanly as strict XML even though diff contained `]]>`!
    root = ET.fromstring(xml_str)
    items = root.findall("./channel/item")
    assert len(items) == 1
    assert items[0].find("title").text == c.title
    assert "1.25x surcharge" in items[0].find("description").text


def test_notifier_partial_failure_does_not_double_spam_and_per_source_bootstrap():
    calls: list[str] = []
    discord_fail = {"fail": True}

    class FakeResp:
        def __init__(self, code: int):
            self.status_code = code
            self.text = "ok" if code < 300 else "server error"

    class FakeSession:
        def post(self, url, json=None, timeout=15):
            if "telegram" in url:
                calls.append("tg")
                return FakeResp(200)
            calls.append("dc")
            return FakeResp(500 if discord_fail["fail"] else 204)

    notified: set[str] = set()
    c_new = _crit_item("crit_partial")
    c_boot_src = _crit_item("crit_from_new_src")
    c_boot_src.source_id = "brand_new_security_blog"

    # Attempt 1: Telegram succeeds, Discord fails; brand_new_security_blog is silently bootstrapped
    r1 = send_critical_notifications(
        [c_new, c_boot_src],
        notified,
        is_bootstrap=False,
        bootstrap_source_ids={"brand_new_security_blog"},
        telegram_bot_token="tok",
        telegram_chat_id="123",
        discord_webhook_url="https://discord.example/hook",
        session=FakeSession(),
    )
    assert calls == ["tg", "dc"]
    assert len(r1.errors) == 1
    assert "crit_from_new_src" in notified
    assert "crit_partial" not in notified

    # Attempt 2: Discord recovers -> ONLY Discord fires, Telegram is NOT double-spammed!
    discord_fail["fail"] = False
    r2 = send_critical_notifications(
        [c_new, c_boot_src],
        notified,
        is_bootstrap=False,
        telegram_bot_token="tok",
        telegram_chat_id="123",
        discord_webhook_url="https://discord.example/hook",
        session=FakeSession(),
    )
    assert calls == ["tg", "dc", "dc"]
    assert r2.sent_ids == ["crit_partial"]
    assert "crit_partial" in notified

    # Discord payload must escape ``` inside diff hunks and RSS must strip illegal control chars
    c_fence = _crit_item("crit_fence")
    c_fence.title = "Alert\x0b with control char"
    c_fence.diff_hunks[0].unified_diff = "+ ```python\n+ x = 1\n+ ```"
    dc_payload = format_discord_payload(c_fence)
    desc = dc_payload["embeds"][0]["description"]
    assert desc.count("```") == 2  # Only outer ```diff ... ``` wrapper
    xml_out = build_rss_xml(
        [c_fence], title="Feed", description="Desc",
        site_url="https://example.com/", feed_url="https://raw.githubusercontent.com/u/r/data/feed.xml",
    )
    root = ET.fromstring(xml_out)
    assert "\x0b" not in (root.find("./channel/item/title").text or "")
