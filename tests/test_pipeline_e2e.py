"""Full end-to-end 3-run pipeline test: bootstrap -> 304/tiered skip -> GPT-5.6 multi-layer incident."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from crawler.models import HttpResponse
from crawler.pipeline import run_pipeline

ROOT = Path(__file__).resolve().parent.parent


class StatefulMockHttp:
    def __init__(self, routes: dict[str, dict]):
        self.routes = routes
        self.cache: dict[str, dict[str, str]] = {}
        self.calls: list[str] = []

    def get(self, url: str, **kwargs) -> HttpResponse:
        self.calls.append(url)
        route = self.routes.get(url)
        if route is None:
            return HttpResponse(url=url, final_url=url, status_code=404, error="HTTP 404")
        if route.get("not_modified"):
            return HttpResponse(url=url, final_url=url, status_code=304, not_modified=True)
        text = route["text"]
        return HttpResponse(
            url=url,
            final_url=url,
            status_code=200,
            text=text,
            content=text.encode("utf-8"),
            headers={"Content-Type": route.get("ct", "text/plain")},
            etag=route.get("etag", ""),
        )


def test_e2e_three_runs_bootstrap_tiered_skip_and_gpt56_alert_clustering(tmp_path: Path):
    cfg = tmp_path / "config"
    data_dir = tmp_path / "data"
    shutil.copytree(ROOT / "config", cfg)

    only = [
        "openai_docs_watch",
        "oracle_genai_prices",
        "voice_sebastian_raschka",
        "comm_hn_algolia",
    ]

    t0 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)

    caching_v1 = """# Prompt caching

## Pricing and TTL

Cache writes have no additional surcharge. Default TTL is 5 minutes.
"""
    caching_v2 = """# Prompt caching

## Pricing and TTL

Starting with GPT-5.6, cache writes incur a 1.25× surcharge for 30m TTL and 2.5× for 12h TTL.
Set `prompt_cache_options.mode: explicit`.
"""
    prices_v1 = json.dumps({
        "units": {},
        "providers": [{
            "id": "openai",
            "name": "OpenAI",
            "pricing_urls": ["https://developers.openai.com/api/docs/pricing"],
            "models": [{
                "id": "gpt-5.6",
                "name": "GPT-5.6",
                "context_window": 400000,
                "prices": {"input_mtok": 2.0, "output_mtok": 10.0},
            }],
        }],
    })
    prices_v2 = json.dumps({
        "units": {},
        "providers": [{
            "id": "openai",
            "name": "OpenAI",
            "pricing_urls": ["https://developers.openai.com/api/docs/pricing"],
            "models": [{
                "id": "gpt-5.6",
                "name": "GPT-5.6",
                "context_window": 400000,
                "price_comments": "1.25x cache write surcharge.",
                "prices": {"input_mtok": 2.0, "output_mtok": 10.0, "cache_write_mtok": 2.5},
            }],
        }],
    })
    raschka_rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Raschka</title>
      <item>
        <title>Understanding GPT-5.6 Prompt Caching &amp; Architecture</title>
        <link>https://sebastianraschka.com/blog/2026/gpt-56.html</link>
        <pubDate>Sun, 20 Dec 2026 11:00:00 GMT</pubDate>
        <description>Deep technical analysis of GPT-5.6 caching and KV attention.</description>
      </item>
    </channel></rss>"""

    hn_v1 = json.dumps({
        "hits": [
            {
                "objectID": "101",
                "title": "Meta glasses banned in exam rooms",
                "url": "https://news.example/meta-glasses",
                "points": 300,
                "num_comments": 120,
                "created_at": "2026-12-20T09:00:00Z",
            }
        ]
    })
    hn_v2 = json.dumps({
        "hits": [
            {
                "objectID": "101",
                "title": "Meta glasses banned in exam rooms",
                "url": "https://news.example/meta-glasses",
                "points": 300,
                "num_comments": 120,
                "created_at": "2026-12-20T09:00:00Z",
            },
            {
                "objectID": "202",
                "title": "GPT-5.6 prompt caching now bills a 1.25x write surcharge",
                "url": "https://news.ycombinator.com/item?id=202",
                "points": 420,
                "num_comments": 210,
                "created_at": "2026-12-20T12:15:00Z",
            },
        ]
    })

    def make_routes(caching_txt, prices_txt, hn_txt, raschka_not_mod=False):
        return {
            "https://developers.openai.com/api/docs/changelog.md": {"text": "# Updates\n\n## Dec 19, 2026\nMinor SDK docs polish.\n"},
            "https://developers.openai.com/api/docs/guides/prompt-caching.md": {"text": caching_txt},
            "https://developers.openai.com/api/docs/pricing.md": {"text": "# Pricing\nBase rates."},
            "https://developers.openai.com/api/docs/deprecations.md": {"text": "# Deprecations\nNone."},
            "https://raw.githubusercontent.com/pydantic/genai-prices/main/prices/new_data/v3/data.json": {"text": prices_txt},
            "https://sebastianraschka.com/rss_feed.xml": {"text": raschka_rss, "not_modified": raschka_not_mod},
        }

    # Inject dynamic HN URL matcher
    class HnAwareHttp(StatefulMockHttp):
        def __init__(self, routes, hn_payload):
            super().__init__(routes)
            self.hn_payload = hn_payload

        def get(self, url: str, **kwargs) -> HttpResponse:
            if "hn.algolia.com" in url:
                self.calls.append(url)
                return HttpResponse(url=url, final_url=url, status_code=200, text=self.hn_payload, content=self.hn_payload.encode())
            return super().get(url, **kwargs)

    # --- RUN 1: Bootstrap ---
    http1 = HnAwareHttp(make_routes(caching_v1, prices_v1, hn_v1), hn_v1)
    s1 = run_pipeline(
        config_dir=cfg,
        data_dir=data_dir,
        only_source_ids=only,
        max_workers=1,
        http_client=http1,
        now_dt=t0,
    )
    assert s1["is_bootstrap"] is True
    assert s1["notifications_skipped_bootstrap"] is True
    assert s1["total_diffs"] == 0  # Baseline seed -> ZERO false diffs!
    assert (data_dir / "feed.json").exists()
    assert (data_dir / "diffs.json").exists()
    assert (data_dir / "quarantine.json").exists()
    assert (data_dir / "health.json").exists()
    assert (data_dir / "feed.xml").exists()
    assert (data_dir / "critical.xml").exists()

    # Meta glasses must be in quarantine.json, NOT feed.json!
    q1 = json.loads((data_dir / "quarantine.json").read_text(encoding="utf-8"))
    assert any("Meta glasses" in it["title"] for it in q1["items"])
    f1 = json.loads((data_dir / "feed.json").read_text(encoding="utf-8"))
    assert any(it["entity"] == "Sebastian Raschka" for it in f1["items"])
    raschka_score_run1 = next(it["score"] for it in f1["items"] if it["entity"] == "Sebastian Raschka")

    # --- RUN 2: 30 minutes later, no changes, Raschka returns 304 Not Modified ---
    t1 = t0 + timedelta(minutes=30)
    http2 = HnAwareHttp(make_routes(caching_v1, prices_v1, hn_v1, raschka_not_mod=True), hn_v1)
    s2 = run_pipeline(
        config_dir=cfg,
        data_dir=data_dir,
        only_source_ids=only,
        max_workers=1,
        http_client=http2,
        now_dt=t1,
    )
    assert s2["is_bootstrap"] is False
    assert s2["total_diffs"] == 0
    f2 = json.loads((data_dir / "feed.json").read_text(encoding="utf-8"))
    # Retained Raschka post stays intact with identical score (no inflation!)
    raschka_run2 = next(it for it in f2["items"] if it["entity"] == "Sebastian Raschka")
    assert raschka_run2["score"] == raschka_score_run1

    # --- RUN 3: GPT-5.6 1.25x cache write surcharge drops across docs + genai-prices + HN! ---
    t2 = t0 + timedelta(hours=3)
    http3 = HnAwareHttp(make_routes(caching_v2, prices_v2, hn_v2, raschka_not_mod=True), hn_v2)
    s3 = run_pipeline(
        config_dir=cfg,
        data_dir=data_dir,
        only_source_ids=only,
        max_workers=1,
        http_client=http3,
        now_dt=t2,
    )
    assert s3["counts_by_lane"]["critical"] == 1
    assert s3["total_diffs"] == 1

    f3 = json.loads((data_dir / "feed.json").read_text(encoding="utf-8"))
    crit_cards = [it for it in f3["items"] if it["lane"] == "critical"]
    assert len(crit_cards) == 1
    card = crit_cards[0]

    # Single merged Lane 1 Critical card combines doc diff + genai-prices + HN corroboration!
    assert len(card["diff_hunks"]) == 2
    corrob_sources = {c["source_id"] for c in card["corroborations"]}
    assert "oracle_genai_prices" in corrob_sources
    assert "comm_hn_algolia" in corrob_sources

    # Raschka attaches as non-suppressive analysis pill on critical card AND stays standalone in Voices!
    assert any(a["entity"] == "Sebastian Raschka" for a in card["analysis_links"])
    assert any(it["lane"] == "voices" and it["entity"] == "Sebastian Raschka" for it in f3["items"])

    # --- RUN 4: 30 minutes later, all sources 304 / unchanged -> corroborations & score MUST NOT FLICKER! ---
    t3 = t2 + timedelta(minutes=30)
    routes_r4 = make_routes(caching_v2, prices_v2, hn_v2, raschka_not_mod=True)
    routes_r4["https://raw.githubusercontent.com/pydantic/genai-prices/main/prices/new_data/v3/data.json"]["not_modified"] = True
    http4 = HnAwareHttp(routes_r4, hn_v2)
    s4 = run_pipeline(
        config_dir=cfg,
        data_dir=data_dir,
        only_source_ids=only,
        max_workers=1,
        http_client=http4,
        now_dt=t3,
    )
    assert s4["counts_by_lane"]["critical"] == 1
    f4 = json.loads((data_dir / "feed.json").read_text(encoding="utf-8"))
    card4 = next(it for it in f4["items"] if it["lane"] == "critical")
    assert {c["source_id"] for c in card4["corroborations"]} == corrob_sources
    assert card4["score"] == card["score"]
    assert any(a["entity"] == "Sebastian Raschka" for a in card4["analysis_links"])

    # --- RUN 5 (dry_run=True): pending GPT-6.2 instructions diff must NOT overwrite snapshots on disk ---
    caching_v3 = caching_v2 + "\n## Request structure\n\nStarting with GPT-6.2, top-level `instructions` are billed uncached.\n"
    t4 = t3 + timedelta(minutes=30)
    http5_dry = HnAwareHttp(make_routes(caching_v3, prices_v2, hn_v2, raschka_not_mod=True), hn_v2)
    s5_dry = run_pipeline(
        config_dir=cfg,
        data_dir=data_dir,
        only_source_ids=only,
        dry_run=True,
        max_workers=1,
        http_client=http5_dry,
        now_dt=t4,
    )
    assert s5_dry["counts_by_lane"]["critical"] == 2  # Sees both GPT-5.6 and GPT-6.2 diffs in dry-run!

    # Now run for real -> GPT-6.2 diff is STILL detected because dry-run didn't overwrite the snapshot!
    http5_real = HnAwareHttp(make_routes(caching_v3, prices_v2, hn_v2, raschka_not_mod=True), hn_v2)
    s5_real = run_pipeline(
        config_dir=cfg,
        data_dir=data_dir,
        only_source_ids=only,
        dry_run=False,
        max_workers=1,
        http_client=http5_real,
        now_dt=t4,
    )
    assert s5_real["counts_by_lane"]["critical"] == 2
