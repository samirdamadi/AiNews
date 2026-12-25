"""Tests for config/sources.yaml, config/rules.yaml, and scripts/manage_sources.py."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from crawler.adapters import list_adapters
from crawler.config_loader import ConfigValidationError, load_rules, load_sources
from crawler.models import HttpResponse
from scripts.manage_sources import add_source_to_yaml, discover_endpoints, main as manage_main

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"


def test_production_configs_validate_cleanly():
    sources = load_sources(CONFIG_DIR / "sources.yaml")
    rules = load_rules(CONFIG_DIR / "rules.yaml")

    assert len(sources) >= 100
    registered = set(list_adapters())
    for s in sources:
        assert s.adapter in registered, f"Adapter {s.adapter} for {s.id} is not registered"

    entity_types = {s.entity_type for s in sources if s.enabled}
    assert {"organization", "person", "collective", "community", "oracle"} <= entity_types
    assert "impact_rules" in rules
    assert "doc_diff" in rules
    assert "body_ai_gate" in rules


def test_add_new_person_and_organization_and_toggle(tmp_path: Path):
    cfg = tmp_path / "config"
    shutil.copytree(CONFIG_DIR, cfg)

    # Add a new person via CLI
    rc = manage_main([
        "--config-dir", str(cfg),
        "add-source",
        "--entity", "Ilya Sutskever",
        "--entity-type", "person",
        "--lane", "voices",
        "--tier", "1A",
        "--adapter", "rss",
        "--url", "https://example.org/ilya/feed.xml",
        "--interval", "360",
    ])
    assert rc == 0

    # Add a new organization via CLI
    rc2 = manage_main([
        "--config-dir", str(cfg),
        "add-source",
        "--id", "hf_new_frontier_lab",
        "--entity", "New Frontier Lab",
        "--name", "Hugging Face — new-frontier-lab",
        "--entity-type", "organization",
        "--lane", "models_labs",
        "--adapter", "hf_org",
        "--org", "new-frontier-lab",
        "--interval", "60",
        "--tag", "OPEN_WEIGHTS",
    ])
    assert rc2 == 0

    sources = load_sources(cfg / "sources.yaml")
    by_id = {s.id: s for s in sources}
    assert "voice_ilya_sutskever" in by_id
    assert by_id["voice_ilya_sutskever"].entity_type == "person"
    assert by_id["voice_ilya_sutskever"].lane == "voices"
    assert "hf_new_frontier_lab" in by_id
    assert by_id["hf_new_frontier_lab"].options["org"] == "new-frontier-lab"

    # Reject duplicate ID
    with pytest.raises(ConfigValidationError, match="already exists"):
        add_source_to_yaml(
            cfg / "sources.yaml",
            {
                "id": "voice_ilya_sutskever",
                "name": "Duplicate",
                "entity": "Ilya",
                "entity_type": "person",
                "lane": "voices",
                "adapter": "rss",
                "url": "https://example.org/feed.xml",
            },
        )

    # Toggle opt-in source on and off (MUST preserve YAML comments!)
    assert manage_main(["--config-dir", str(cfg), "enable", "optin_semianalysis"]) == 0
    assert next(s for s in load_sources(cfg / "sources.yaml") if s.id == "optin_semianalysis").enabled is True
    assert "# LAYER A" in (cfg / "sources.yaml").read_text(encoding="utf-8")
    assert manage_main(["--config-dir", str(cfg), "disable", "optin_semianalysis"]) == 0
    assert next(s for s in load_sources(cfg / "sources.yaml") if s.id == "optin_semianalysis").enabled is False
    assert "# LAYER A" in (cfg / "sources.yaml").read_text(encoding="utf-8")


def test_dynamic_custom_adapter_plugin_passes_validation(tmp_path: Path):
    """Single-file @register_adapter plugins must validate cleanly without editing KNOWN_ADAPTERS."""
    from crawler.adapters import ADAPTER_REGISTRY, AdapterResult, BaseAdapter, register_adapter

    @register_adapter("test_custom_plugin_xyz")
    class _DummyPlugin(BaseAdapter):
        def fetch(self, source, ctx):
            return AdapterResult()

    try:
        yml = tmp_path / "sources.yaml"
        yml.write_text(
            "sources:\n"
            "  - id: custom_demo\n"
            "    name: Custom Demo\n"
            "    entity: Custom Org\n"
            "    entity_type: organization\n"
            "    lane: models_labs\n"
            "    adapter: test_custom_plugin_xyz\n"
            "    url: https://example.com/api\n",
            encoding="utf-8",
        )
        loaded = load_sources(yml)
        assert len(loaded) == 1
        assert loaded[0].adapter == "test_custom_plugin_xyz"
    finally:
        ADAPTER_REGISTRY.pop("test_custom_plugin_xyz", None)


def test_probe_discovers_alternate_rss_and_llms_txt():
    class FakeHttp:
        def get(self, url, **kwargs):
            if url == "https://researcher.example.com":
                html = '<html><head><link rel="alternate" type="application/rss+xml" href="/blog/rss.xml"></head><body>Hi</body></html>'
                return HttpResponse(url=url, final_url=url, status_code=200, text=html, content=html.encode(), headers={"Content-Type": "text/html"})
            if url == "https://researcher.example.com/blog/rss.xml":
                xml = '<?xml version="1.0"?><rss version="2.0"><channel><title>Blog</title></channel></rss>'
                return HttpResponse(url=url, final_url=url, status_code=200, text=xml, content=xml.encode(), headers={"Content-Type": "application/rss+xml", "Access-Control-Allow-Origin": "*"}, etag='"abc"')
            if url == "https://researcher.example.com/llms.txt":
                txt = "# Docs\n- [Pricing](https://researcher.example.com/pricing.md)\n"
                return HttpResponse(url=url, final_url=url, status_code=200, text=txt, content=txt.encode(), headers={"Content-Type": "text/plain"})
            return HttpResponse(url=url, final_url=url, status_code=404)

    res = discover_endpoints("https://researcher.example.com", http=FakeHttp())
    adapters = {ep["adapter"]: ep["url"] for ep in res["discovered"]}
    assert adapters["rss"] == "https://researcher.example.com/blog/rss.xml"
    assert adapters["llms_index"] == "https://researcher.example.com/llms.txt"


def test_config_validation_rejects_invalid_filter_mode_regexes_and_target_fields(tmp_path: Path):
    bad_yaml = tmp_path / "sources.yaml"
    bad_yaml.write_text(
        "sources:\n"
        "  - id: bad_rss\n"
        "    name: Bad RSS\n"
        "    entity: Bad Org\n"
        "    entity_type: person\n"
        "    lane: voices\n"
        "    adapter: rss\n"
        "    url: https://example.com/feed.xml\n"
        "    filter:\n"
        "      mode: body_ai_gatte\n"
        "      fallback_title_regex: '[unclosed'\n"
        "  - id: bad_sitemap\n"
        "    name: Bad Sitemap\n"
        "    entity: Bad Org\n"
        "    entity_type: organization\n"
        "    lane: models_labs\n"
        "    adapter: sitemap\n"
        "    url: https://example.com/sitemap.xml\n"
        "    options:\n"
        "      child_sitemap_regex: '(unclosed'\n"
        "  - id: bad_doc\n"
        "    name: Bad Doc\n"
        "    entity: Bad Org\n"
        "    entity_type: organization\n"
        "    lane: critical\n"
        "    adapter: doc_diff\n"
        "    targets:\n"
        "      - key: p\n"
        "        label: Pricing\n"
        "        url: https://example.com/pricing\n"
        "        format: pdf\n"
        "        changelog_lane: unknown_lane\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigValidationError) as exc_info:
        load_sources(bad_yaml)
    msg = str(exc_info.value)
    assert "invalid filter.mode" in msg
    assert "fallback_title_regex" in msg
    assert "child_sitemap_regex" in msg
    assert "invalid format" in msg
    assert "invalid changelog_lane" in msg


def test_cmd_probe_uses_entity_for_suggested_id_and_name(monkeypatch, capsys):
    from scripts import manage_sources

    monkeypatch.setattr(
        manage_sources,
        "discover_endpoints",
        lambda url: {
            "input_url": url,
            "root_status": 200,
            "discovered": [{
                "adapter": "rss",
                "url": "https://blog.example.com/feed.xml",
                "status": 200,
                "content_type": "application/rss+xml",
                "cors": "*",
                "etag": True,
                "last_modified": False,
                "bytes": 1024,
            }],
        },
    )
    rc = manage_main(["probe", "https://blog.example.com", "--entity-type", "person", "--entity", "Jane Researcher"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "id: voice_jane_researcher" in out
    assert "name: Jane Researcher" in out
    assert "entity: Jane Researcher" in out
