"""Unit & golden fixture tests for RSS, Sitemap, HuggingFace, GitHub, llms_index & HTML changelog adapters."""

from __future__ import annotations

from pathlib import Path

import requests

from crawler.adapters import AdapterContext
from crawler.adapters.doc_diff_adapter import DocDiffAdapter
from crawler.adapters.github_adapter import parse_github_releases
from crawler.adapters.html_changelog import parse_aws_doc_history_html
from crawler.adapters.huggingface import parse_hf_org_models
from crawler.adapters.llms_index import LlmsIndexAdapter
from crawler.adapters.rss import parse_feed_xml
from crawler.adapters.sitemap import SitemapAdapter
from crawler.config_loader import load_rules, load_sources
from crawler.doc_diff import SemanticDocDiffer
from crawler.http_client import ResilientHttpClient
from crawler.models import DocTarget, HttpResponse, SourceConfig
from crawler.state import StateStore
from crawler.text_utils import parse_datetime

ROOT = Path(__file__).resolve().parent.parent
RULES = load_rules(ROOT / "config" / "rules.yaml")
SOURCES_BY_ID = {s.id: s for s in load_sources(ROOT / "config" / "sources.yaml")}


def test_rss_strips_bom_invalid_xml_chars_detects_paywall_and_audio_dupe():
    src = SOURCES_BY_ID["voice_nathan_lambert"]
    # UTF-8 BOM + illegal \x0b control char + Substack audio companion dupe + paywall trailing marker
    raw_xml = (
        "\ufeff"
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">'
        "<channel><title>Interconnects</title>"
        "<item>"
        "<title>DeepSeek V4.1 Post-Training\x0b Deep Dive</title>"
        "<link>https://www.interconnects.ai/p/deepseek-v41</link>"
        "<pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate>"
        "<content:encoded><![CDATA[<p>Detailed post-training breakdown.</p><div class=\"paywall\">This post is for paid subscribers</div>]]></content:encoded>"
        "</item>"
        "<item>"
        "<title>DeepSeek V4.1 Post-Training Deep Dive (Audio)</title>"
        "<link>https://www.interconnects.ai/p/deepseek-v41-audio</link>"
        "<pubDate>Sun, 20 Dec 2026 13:00:00 GMT</pubDate>"
        '<enclosure url="https://cdn.substack.com/ep.mp3" type="audio/mpeg" length="12345" />'
        "<description>Audio companion episode.</description>"
        "</item>"
        "<item>"
        "<title>FAQ</title>"
        "<link>https://www.interconnects.ai/faq</link>"
        "<pubDate>Mon, 01 Jan 0001 00:00:00 GMT</pubDate>"
        "<description>Undated Hugo sentinel</description>"
        "</item>"
        "</channel></rss>"
    ).encode("utf-8")

    items = parse_feed_xml(raw_xml, src, RULES, "2026-12-25T00:00:00Z")
    assert len(items) == 3

    written, audio_dupe, sentinel = items[0], items[1], items[2]
    assert written.is_paywalled is True
    assert written.is_audio_stub is False
    assert "\x0b" not in written.title

    assert audio_dupe.is_audio_stub is True
    assert sentinel.published_at.startswith("0001-")


def test_dario_amodei_sitemap_matches_post_and_essay_and_extracts_date_published(tmp_path: Path):
    src = SOURCES_BY_ID["voice_dario_amodei"]

    sitemap_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://darioamodei.com/</loc></url>
      <url><loc>https://darioamodei.com/essay/machines-of-loving-grace</loc></url>
      <url><loc>https://darioamodei.com/post/we-must-pace-the-frontier</loc></url>
    </urlset>"""

    essay_html = """<html><head>
      <title>Machines of Loving Grace</title>
      <script type="application/ld+json">{"@type":"Article","datePublished":"2026-10-11"}</script>
      <meta name="description" content="How AI could transform biology and science." />
    </head><body><article><h1>Machines of Loving Grace</h1><p>Long essay text.</p></article></body></html>"""

    post_html = """<html><head>
      <meta property="og:title" content="We Must Pace the Frontier" />
      <meta property="article:published_time" content="2026-11-30T00:00:00Z" />
    </head><body><main><p>Frontier AI pacing.</p></main></body></html>"""

    class FakeHttp:
        def get(self, url, **kwargs):
            if url.endswith("sitemap.xml"):
                return HttpResponse(url=url, final_url=url, status_code=200, text=sitemap_xml, content=sitemap_xml.encode())
            if "/essay/" in url:
                return HttpResponse(url=url, final_url=url, status_code=200, text=essay_html, content=essay_html.encode())
            if "/post/" in url:
                return HttpResponse(url=url, final_url=url, status_code=200, text=post_html, content=post_html.encode())
            return HttpResponse(url=url, final_url=url, status_code=404)

    ctx = AdapterContext(
        http=FakeHttp(),
        state=StateStore(tmp_path),
        rules=RULES,
        doc_differ=SemanticDocDiffer(RULES),
        now_iso="2026-12-25T00:00:00Z",
    )
    res = SitemapAdapter().fetch(src, ctx)
    assert res.error == ""
    assert len(res.items) == 2
    by_url = {it.url: it for it in res.items}
    assert by_url["https://darioamodei.com/essay/machines-of-loving-grace"].published_at == "2026-10-11T00:00:00Z"
    assert by_url["https://darioamodei.com/post/we-must-pace-the-frontier"].published_at == "2026-11-30T00:00:00Z"


def test_hf_org_drops_stale_touch_trap_and_dedups_quant_variants():
    src = SOURCES_BY_ID["hf_deepseek"]
    models_payload = [
        # Brand new model + 3 quant variants -> must collapse to 1 card!
        {
            "id": "deepseek-ai/DeepSeek-V4.1",
            "createdAt": "2026-12-20T08:00:00Z",
            "lastModified": "2026-12-20T08:00:00Z",
            "pipeline_tag": "text-generation",
            "likes": 850,
        },
        {
            "id": "deepseek-ai/DeepSeek-V4.1-FP8",
            "createdAt": "2026-12-20T09:00:00Z",
            "lastModified": "2026-12-20T09:00:00Z",
        },
        {
            "id": "deepseek-ai/DeepSeek-V4.1-GGUF",
            "createdAt": "2026-12-20T10:00:00Z",
            "lastModified": "2026-12-20T10:00:00Z",
        },
        {
            "id": "deepseek-ai/DeepSeek-V4.1-AWQ",
            "createdAt": "2026-12-20T11:00:00Z",
            "lastModified": "2026-12-20T11:00:00Z",
        },
        # Stale-touch trap: created 180 days ago, README edited yesterday -> MUST BE DROPPED!
        {
            "id": "deepseek-ai/DeepSeek-V2-Legacy",
            "createdAt": "2026-06-01T00:00:00Z",
            "lastModified": "2026-12-24T12:00:00Z",
        },
    ]

    items = parse_hf_org_models(models_payload, src, "2026-12-25T00:00:00Z", max_age_days=14)
    assert len(items) == 1
    assert items[0].url == "https://huggingface.co/deepseek-ai/DeepSeek-V4.1"
    assert sorted(items[0].raw_metadata["quant_variants"]) == ["AWQ", "FP8", "GGUF"]


def test_github_releases_blocks_codex_alpha_overflow_and_escalates_sdk_breaking():
    codex = SOURCES_BY_ID["gh_openai_codex"]
    # 15 alpha prereleases (which would overflow 10-item releases.atom!) + 1 stable release
    releases = [
        {
            "tag_name": f"rust-v0.99.0-alpha.{i}",
            "name": f"rust-v0.99.0-alpha.{i}",
            "prerelease": True,
            "draft": False,
            "html_url": f"https://github.com/openai/codex/releases/tag/rust-v0.99.0-alpha.{i}",
            "published_at": "2026-12-24T00:00:00Z",
            "body": "Nightly alpha build",
        }
        for i in range(15)
    ]
    releases.append({
        "tag_name": "rust-v0.98.0",
        "name": "Codex v0.98.0",
        "prerelease": False,
        "draft": False,
        "html_url": "https://github.com/openai/codex/releases/tag/rust-v0.98.0",
        "published_at": "2026-12-22T00:00:00Z",
        "body": "Stable release with sandbox improvements.",
    })
    out = parse_github_releases(releases, codex, "2026-12-25T00:00:00Z")
    assert len(out) == 1
    assert out[0].raw_metadata["tag"] == "rust-v0.98.0"

    # Official SDK breaking change escalates directly to Lane 1 critical
    sdk = SOURCES_BY_ID["gh_openai_python"]
    sdk_rel = [{
        "tag_name": "v3.0.0",
        "name": "v3.0.0",
        "prerelease": False,
        "draft": False,
        "html_url": "https://github.com/openai/openai-python/releases/tag/v3.0.0",
        "published_at": "2026-12-23T00:00:00Z",
        "body": "## Breaking Changes\nRemoved support for legacy completions endpoint.",
    }]
    sdk_out = parse_github_releases(sdk_rel, sdk, "2026-12-25T00:00:00Z")
    assert len(sdk_out) == 1
    assert sdk_out[0].lane == "critical"
    assert "BREAKING_DEPRECATION" in sdk_out[0].tags


def test_llms_index_detects_newly_added_glm54_pricing_doc(tmp_path: Path):
    src = SOURCES_BY_ID["zai_llms_index"]
    llms_v1 = "# Z.ai Docs\n- [Pricing](https://docs.z.ai/guides/overview/pricing.md)\n"
    llms_v2 = (
        "# Z.ai Docs\n"
        "- [Pricing](https://docs.z.ai/guides/overview/pricing.md)\n"
        "- [GLM-5.4 Migration & Pricing](/guides/overview/glm-5.4-pricing.md): New model pricing\n"
    )

    state = StateStore(tmp_path)
    body_holder = {"text": llms_v1}

    class FakeHttp:
        def get(self, url, **kwargs):
            txt = body_holder["text"]
            return HttpResponse(url=url, final_url=url, status_code=200, text=txt, content=txt.encode())

    ctx = AdapterContext(
        http=FakeHttp(),
        state=state,
        rules=RULES,
        doc_differ=SemanticDocDiffer(RULES),
        now_iso="2026-12-25T00:00:00Z",
    )
    # Pass 1: bootstrap baseline -> 0 false alerts
    r1 = LlmsIndexAdapter().fetch(src, ctx)
    assert r1.items == []

    # Pass 2: new GLM-5.4 pricing page added -> escalated to critical!
    body_holder["text"] = llms_v2
    r2 = LlmsIndexAdapter().fetch(src, ctx)
    assert len(r2.items) == 1
    assert r2.items[0].url == "https://docs.z.ai/guides/overview/glm-5.4-pricing.md"
    assert r2.items[0].lane == "critical"


def test_aws_bedrock_changelog_supports_both_html_and_markdown():
    src = SOURCES_BY_ID["aws_bedrock_changelog"]

    md_table = """# Document history
| Change | Description | Date |
| --- | --- | --- |
| [New model: Claude Opus 5.6](https://docs.aws.amazon.com/bedrock/models) | Added support for Claude Opus 5.6 | December 23, 2026 |
"""
    md_items = parse_aws_doc_history_html(md_table, src, "2026-12-25T00:00:00Z", src.url)
    assert len(md_items) == 1
    assert "Claude Opus 5.6" in md_items[0].title
    assert md_items[0].published_at == "2026-12-23T00:00:00Z"

    html_table = """<html><body><table>
      <tr><th>Change</th><th>Description</th><th>Date</th></tr>
      <tr><td><a href="models.html">New model: GPT-6.2 Cyber</a></td><td>Added Amazon Bedrock support.</td><td>December 21, 2026</td></tr>
    </table></body></html>"""
    html_items = parse_aws_doc_history_html(html_table, src, "2026-12-25T00:00:00Z", src.url)
    assert len(html_items) == 1
    assert "GPT-6.2 Cyber" in html_items[0].title
    assert html_items[0].published_at == "2026-12-21T00:00:00Z"


def test_parse_datetime_handles_rfc2822_numeric_timezones_and_hugo_sentinels():
    """Regression: RFC-2822 numeric timezone offsets (+0000, -0600, -0800, +0800) must NEVER trigger low-year guard!"""
    cases = [
        ("Wed, 30 Sep 2026 20:01:45 +0000", 2026, 9, 30),
        ("Thu, 24 Dec 2026 10:30:00 -0600", 2026, 12, 24),
        ("Thu, 24 Dec 2026 10:30:00 -0700", 2026, 12, 24),
        ("Thu, 24 Dec 2026 10:30:00 -0800", 2026, 12, 24),
        ("Thu, 24 Dec 2026 10:30:00 +0800", 2026, 12, 24),
        ("Thu, 24 Dec 2026 10:30:00 +1000", 2026, 12, 24),
        ("Dec. 3, 2026", 2026, 12, 3),
        ("Oct. 28, 2025", 2025, 10, 28),
    ]
    for raw, yr, mo, dy in cases:
        dt = parse_datetime(raw)
        assert dt is not None, f"Failed to parse {raw!r}"
        assert (dt.year, dt.month, dt.day) == (yr, mo, dy), f"Bad parse for {raw!r}: {dt}"

    # Hugo / CMS sentinel dates MUST still resolve to year < 2000 so Stage 3 quarantines them
    for sent in ("Mon, 01 Jan 0001 00:00:00 GMT", "Mon, 01 Jan 0001 00:00:00 +0000", "0001-01-01T00:00:00Z"):
        dt = parse_datetime(sent)
        assert dt is not None and dt.year == 1, f"Expected year 1 sentinel for {sent!r}, got {dt}"


def test_rss_preserves_anchor_permalinks_and_blocks_javascript_urls():
    """Regression: feeds like GCP Gemini release notes using #anchor permalinks must not collapse to 1 item."""
    src = SOURCES_BY_ID["gcp_gemini_release_notes"]
    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Gemini Release Notes</title>
      <entry>
        <id>tag:cloud.google.com,2026:nov-26</id>
        <title>November 26, 2026</title>
        <link rel="alternate" href="https://docs.cloud.google.com/gemini/docs/release-notes#November_26_2026" />
        <updated>2026-11-26T08:00:00Z</updated>
        <summary>Release A</summary>
      </entry>
      <entry>
        <id>tag:cloud.google.com,2026:nov-19</id>
        <title>November 19, 2026</title>
        <link rel="alternate" href="https://docs.cloud.google.com/gemini/docs/release-notes#November_19_2026" />
        <updated>2026-11-19T08:00:00Z</updated>
        <summary>Release B</summary>
      </entry>
      <entry>
        <id>tag:cloud.google.com,2026:xss</id>
        <title>Malicious Link Test</title>
        <link rel="alternate" href="javascript:alert(1)" />
        <updated>2026-11-18T08:00:00Z</updated>
        <summary>Unsafe scheme</summary>
      </entry>
    </feed>"""
    items = parse_feed_xml(atom_xml, src, RULES, "2026-12-25T00:00:00Z")
    assert len(items) == 3
    assert len({it.id for it in items}) == 3
    assert len({it.canonical_url for it in items}) == 3
    assert items[0].canonical_url.endswith("#November_26_2026")
    assert items[1].canonical_url.endswith("#November_19_2026")
    assert not items[2].url.lower().startswith("javascript:")


def test_doc_diff_adapter_content_type_awareness_waf_guard_and_dry_run(tmp_path: Path):
    src = SourceConfig(
        id="test_docs",
        name="Test Docs",
        entity="TestLab",
        entity_type="organization",
        lane="critical",
        adapter="doc_diff",
        targets=[
            DocTarget(key="html_md", label="Pricing", url="https://example.com/pricing", format="html"),
            DocTarget(key="md_doc", label="Caching", url="https://example.com/caching.md", format="markdown"),
        ],
    )
    responses = {
        "https://example.com/pricing": HttpResponse(
            url="https://example.com/pricing",
            final_url="https://example.com/pricing",
            status_code=200,
            text="# Pricing\n\n| Model | Input |\n| --- | --- |\n| m1 | $2.00 |\n",
            headers={"Content-Type": "text/markdown; charset=utf-8"},
        ),
        "https://example.com/caching.md": HttpResponse(
            url="https://example.com/caching.md",
            final_url="https://example.com/caching.md",
            status_code=200,
            text="# Caching\n\nDefault TTL is 5m.\n",
            headers={"Content-Type": "text/markdown"},
        ),
    }

    class FakeHttp:
        def get(self, url, **kwargs):
            return responses[url]

    state = StateStore(tmp_path)
    # 1. dry_run=True must NOT create snapshots on disk
    ctx_dry = AdapterContext(
        http=FakeHttp(), state=state, rules=RULES, doc_differ=SemanticDocDiffer(RULES),
        now_iso="2026-12-25T00:00:00Z", dry_run=True,
    )
    DocDiffAdapter().fetch(src, ctx_dry)
    assert state.load_doc_snapshot("test_docs", "html_md") is None
    assert state.load_doc_snapshot("test_docs", "md_doc") is None

    # 2. Real baseline run saves Markdown cleanly even on format='html' target returning text/markdown
    ctx_real = AdapterContext(
        http=FakeHttp(), state=state, rules=RULES, doc_differ=SemanticDocDiffer(RULES),
        now_iso="2026-12-25T00:00:00Z", dry_run=False,
    )
    DocDiffAdapter().fetch(src, ctx_real)
    saved_md = state.load_doc_snapshot("test_docs", "html_md")
    assert saved_md is not None and "| m1 | $2.00 |" in saved_md

    # 3. WAF/Cloudflare HTML error page on Markdown target must error and NOT overwrite snapshot!
    responses["https://example.com/caching.md"] = HttpResponse(
        url="https://example.com/caching.md",
        final_url="https://example.com/caching.md",
        status_code=200,
        text="<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>Cloudflare</body></html>",
        headers={"Content-Type": "text/html"},
    )
    res_waf = DocDiffAdapter().fetch(src, ctx_real)
    assert "Unexpected HTML/WAF" in res_waf.error
    assert res_waf.items == []
    assert "Default TTL is 5m." in (state.load_doc_snapshot("test_docs", "md_doc") or "")


def test_http_client_retries_and_handles_mid_stream_request_exception(monkeypatch):
    monkeypatch.setattr("crawler.http_client.time.sleep", lambda _s: None)

    class FailingStreamResp:
        status_code = 200
        url = "https://example.com/doc.md"
        headers = {"Content-Type": "text/markdown"}
        encoding = "utf-8"

        def __init__(self, fail: bool):
            self.fail = fail
            self.closed = False

        def iter_content(self, chunk_size=65536):
            yield b"# Hello"
            if self.fail:
                raise requests.exceptions.ChunkedEncodingError("connection reset mid-stream")

        def close(self):
            self.closed = True

    class FlakySession:
        def __init__(self, fail_times: int):
            self.fail_times = fail_times
            self.calls = 0
            self.resps: list[FailingStreamResp] = []

        def get(self, *args, **kwargs):
            self.calls += 1
            r = FailingStreamResp(fail=self.calls <= self.fail_times)
            self.resps.append(r)
            return r

    # 1. Transient mid-stream failure recovers cleanly on retry
    sess_ok = FlakySession(fail_times=1)
    cli_ok = ResilientHttpClient(max_retries=2, session=sess_ok)
    res_ok = cli_ok.get("https://example.com/doc.md")
    assert sess_ok.calls == 2
    assert res_ok.status_code == 200
    assert res_ok.text == "# Hello"
    assert res_ok.error == ""
    assert all(r.closed for r in sess_ok.resps)

    # 2. Persistent mid-stream failure returns HttpResponse(status_code=0, error=...) without raising
    sess_err = FlakySession(fail_times=5)
    cli_err = ResilientHttpClient(max_retries=2, session=sess_err)
    res_err = cli_err.get("https://example.com/doc.md")
    assert sess_err.calls == 2
    assert res_err.status_code == 0
    assert "ChunkedEncodingError" in res_err.error
    assert all(r.closed for r in sess_err.resps)
