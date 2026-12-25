# Adding a New Person or Organization to Follow

The tracker is designed so that **90% of people and organizations** can be added declaratively in under 1 minute (with zero code changes and zero UI changes — new entities appear automatically in filter pills, cards, Quarantine, and the Source Health Dashboard). For unusual sites that lack RSS, sitemaps, or `.md` docs, the pluggable adapter architecture makes adding a bespoke scraper self-contained in a single file.

---

## Path 1 — Standard Sources (RSS, Atom, Substack, Sitemap, `.md` Docs, `llms.txt`, GitHub, Hugging Face)

### Step 1: Auto-discover machine-readable endpoints

```bash
python scripts/manage_sources.py probe https://example.com --entity-type person --entity "Jane Researcher"
```

This checks HTML `<link rel="alternate">` tags, `/feed`, `/rss.xml`, `/atom.xml`, `/index.xml`, `/llms.txt`, and `/sitemap.xml`, verifies HTTP 200 / ETag / CORS, and prints a ready-to-use YAML block.

### Step 2: Add via CLI (or edit `config/sources.yaml` directly)

**Example A — Follow a new individual researcher (RSS / Substack):**
```bash
python scripts/manage_sources.py add-source \
  --entity "Jane Researcher" \
  --entity-type person \
  --lane voices \
  --tier 1B \
  --adapter rss \
  --url "https://janeresearcher.substack.com/feed" \
  --interval 240 \
  --filter-mode body_ai_gate
```

> **Choosing `filter-mode` for an individual:**
> - `pass_all` (default): Use for focused AI researchers/labs where every post is relevant.
> - `body_ai_gate`: Use for mixed-topic writers (e.g., history/tech/personal + AI). Passes only if `>= 1` strong AI term OR `>= 2` medium AI terms match after stripping Substack footers.
> - `category_include`: Use when the feed exposes clean `<category>` tags (e.g., `--include-category AI`).
> - `title_summary_ai_gate`: Stricter than `body_ai_gate` — requires AI terms in the title or summary.

**Example B — Follow a new organization's Hugging Face open-weight releases:**
```bash
python scripts/manage_sources.py add-source \
  --id hf_acme_ai \
  --entity "Acme AI" \
  --name "Hugging Face — acme-ai" \
  --entity-type organization \
  --lane models_labs \
  --tier official_lab \
  --adapter hf_org \
  --org "acme-ai" \
  --interval 60 \
  --tag OPEN_WEIGHTS
```

**Example C — Follow a new GitHub SDK / Agent CLI repo:**
```bash
python scripts/manage_sources.py add-source \
  --id gh_acme_cli \
  --entity "Acme AI" \
  --name "Acme Agent CLI" \
  --entity-type organization \
  --lane agents_infra \
  --tier official_lab \
  --adapter github_releases \
  --repo "acme-ai/acme-cli" \
  --interval 60
```

**Example D — Watch an extra production API doc for silent pricing/caching diffs:**
Simply add 2 lines under an existing provider's `targets:` in `config/sources.yaml`:
```yaml
      - key: batch_pricing
        label: Batch API Guide
        url: https://developers.openai.com/api/docs/guides/batch.md
```
Or add a new `adapter: doc_diff` entry for a brand-new organization (works for both native `format: markdown` and SSR `format: html` pages!).

**Example E — Enable one of the pre-configured opt-in sources:**
```bash
python scripts/manage_sources.py list --all
python scripts/manage_sources.py enable optin_semianalysis
```

### Step 3: Validate and live-test the new source

```bash
python scripts/manage_sources.py validate
python scripts/manage_sources.py test voice_jane_researcher
```

`test` runs a live dry-run fetch + scoring pass and prints every accepted and quarantined item with its exact rule breakdown before you commit.

---

## Path 2 — Bespoke Sources Requiring a Custom Adapter (For Developers / AI Agents)

Some people or organizations publish exclusively via custom JSON APIs, non-standard HTML layouts, or paginated endpoints without RSS/Atom/sitemaps. To add support cleanly without touching pipeline, diffing, scoring, dedup, or frontend code:

1. **Create a new adapter file** under `crawler/adapters/my_custom_adapter.py`:
   ```python
   from crawler.adapters import AdapterContext, AdapterResult, BaseAdapter, register_adapter
   from crawler.models import FeedItem, SourceConfig
   from crawler.text_utils import canonicalize_url, isoformat_utc, make_item_id

   @register_adapter("my_custom_adapter")
   class MyCustomAdapter(BaseAdapter):
       def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
           resp = ctx.http.get(source.url, use_cache=True)
           if resp.not_modified:
               return AdapterResult(http_status=304, not_modified=True, latency_ms=resp.latency_ms)
           if resp.status_code != 200 or resp.error:
               return AdapterResult(http_status=resp.status_code, latency_ms=resp.latency_ms, error=resp.error)

           # Parse response into FeedItem objects...
           items = []
           return AdapterResult(items=items, http_status=200, latency_ms=resp.latency_ms)
   ```
2. **Import the module** at the bottom of `crawler/adapters/__init__.py` so `@register_adapter` runs automatically (`config_loader.py` and `manage_sources.py` automatically discover registered adapters).
3. **Add the source entry** in `config/sources.yaml` referencing `adapter: my_custom_adapter`.
4. **Add a regression fixture test** in `tests/test_adapters.py`, then run:
   ```bash
   python scripts/manage_sources.py validate
   python scripts/manage_sources.py test <new_source_id>
   pytest -v
   ```
