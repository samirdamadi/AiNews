# AI Signal Tracker — Deterministic Frontier AI News & Silent API-Change Monitor

A **$0, 100% deterministic (zero-LLM)** AI news, silent pricing/prompt-caching doc-diff, and high-signal voices aggregator hosted for free on **GitHub Pages + GitHub Actions**.

Built specifically to eliminate both **$\beta$ errors** (never again missing silent API/cost changes like GPT-5.6's `1.25×`/`2.5×` prompt-cache write surcharge or GPT-6.2's `instructions` cache-breakpoint billing trap) and **$\alpha$ errors** (PR fluff, webinars, podcast audio dupes, megacorp hardware noise, and short linkblog chatter).

## Architecture at a Glance

- **4 Complementary Free Source Layers (`config/sources.yaml`, 121 active + 7 opt-in sources)**:
  - **Layer A — Structured Pricing & Deprecation Oracles**: `pydantic/genai-prices` v3, OpenRouter Models API, allowlisted LiteLLM registry.
  - **Layer B — First-Party `.md` Docs & `llms.txt` Semantic Diff Watchlists**: OpenAI, Anthropic, Google AI / Gemini, DeepSeek, Qwen (Alibaba Model Studio 6 SSR pages), GLM / Z.ai, Meta Model API, xAI / Grok, Mistral AI, Moonshot (Kimi), MiniMax, Cohere.
  - **Layer C — Official Newsrooms, Cloud AI, Open Weights, SDKs/CLIs & Frontier Eval Collectives**: Lab RSS/sitemaps, AWS Bedrock / Azure AI Foundry / GCP Gemini, 10 Hugging Face orgs (`createdAt` + quant dedup), official OpenAPI/SDK/CLI GitHub releases, METR / ARC Prize / Transformer Circuits / Epoch AI / Thinking Machines / Redwood / AI Futures, plus provider status strip.
  - **Layer D1 & D2 — High-Impact Individual Voices & Community Early Warning**: 45 individual researchers, founders, analysts, security researchers (with automatic production-stack CVE escalation to Lane 1), and coding-agent practitioners + Hacker News (>150 pts), Latent Space `[AINews]`, AI Changelog, Lobste.rs AI, and HF Daily Papers.
- **Deterministic Signal-vs-Noise Engine (`config/rules.yaml`, `crawler/`)**:
  - **Strict Lane Separation**: `Critical & API` (Zero-$\beta$ safety net — noise penalties can NEVER suppress it), `Models & Labs`, `Voices`, `Agents & Infra`, `Community`, `Papers`, and `Filtered (Quarantine)`.
  - **Heading-Scoped Semantic Doc-Diff Engine**: Strips volatile wrappers, diffs per section, and alerts only on deterministic numeric/rate/table, API surface, or behavioral/billing prose triggers — attaching exact unified before/after diff hunks.
  - **Explainable Scoring & 3-Tier Deduplication**: Transparent per-card rule breakdown, non-suppressive `Voices`/eval analysis pills on official release cards, Substack audio-dupe & paywall detection, megacorp disambiguation, and unknown-lab breakout detection.
- **Single-Refresh Instant Freshness (`site/`, `.github/workflows/`)**:
  - Tiered GitHub Actions crawler (`17,47 * * * *`) commits JSON/snapshots to an orphan `data` branch (no 48×/day Pages redeploys).
  - Browser loads SHA-pinned `raw.githubusercontent.com/{owner}/{repo}/{sha}/feed.json` (zero 10-min CDN staleness) + overlays a parallel **Browser Live Fast-Lane** on F5 (HN, OpenAI `changelog.md`, OpenRouter, HF, Simon Willison, Johann Rehberger).
  - Optional **Force Full Crawl** button (`workflow_dispatch` via browser-local fine-grained PAT) and optional **Telegram Bot / Discord Webhook** Lane 1 critical push alerts (bootstrap-guarded & strictly idempotent via `notified_ids.json`).

---

## 2-Minute GitHub Setup ($0 Hosting)

1. **Push this repository to a Public GitHub repo** (public repos get unlimited free GitHub Actions minutes + free GitHub Pages).
2. **Enable GitHub Pages**:
   - Go to **Settings → Pages → Build and deployment → Source → GitHub Actions**.
   - Go to **Actions → Deploy Static SPA to GitHub Pages → Run workflow** (or push any edit to `site/`).
3. **Seed the initial snapshot**:
   - Go to **Actions → Deterministic AI News & Doc-Diff Crawler → Run workflow** (`force_all: true`).
   - This creates the orphan `data` branch, seeds baseline doc/pricing snapshots cleanly (bootstrap-guarded so zero spam notifications fire), and populates your live feed.
   - Thereafter, the crawler runs automatically every 30 minutes (`17,47 * * * *`).
4. **(Optional) Enable Lane 1 Critical Push Alerts (Telegram / Discord)**:
   - Go to **Settings → Secrets and variables → Actions → New repository secret**:
     - For Telegram: add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
     - For Discord: add `DISCORD_WEBHOOK_URL`.
   - Leave unset to skip webhooks silently; `feed.xml` and `critical.xml` RSS feeds are always generated automatically.
5. **(Optional) Enable Browser "Force Full Crawl" Button**:
   - Create a GitHub fine-grained Personal Access Token scoped **only** to this repository with **Actions: Read and write**.
   - Click **⚙ Settings** in the web UI and paste the PAT (saved exclusively in your browser's `localStorage`).

---

## Local Development & Running Tests

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements-dev.txt

# Validate configs
python scripts/manage_sources.py validate

# Run full golden regression & unit test suite
pytest -v
node --test tests/test_frontend.mjs

# Run a local crawl into site/data/ and preview locally
python -m crawler --config-dir config --data-dir site/data --force-all
python -m http.server 8000 --directory site
```

---

## Following New People or Organizations

See **[docs/ADDING_SOURCES.md](docs/ADDING_SOURCES.md)** for the full guide:
- **Probe any URL automatically**: `python scripts/manage_sources.py probe https://blog.example.com --entity-type person`
- **Add a person/org in 1 command**: `python scripts/manage_sources.py add-source --entity "..." --url "..."`
- **Live dry-run test 1 source**: `python scripts/manage_sources.py test <source_id>`
- **Need a bespoke scraper?** Drop a single `@register_adapter(...)` file into `crawler/adapters/` (documented in `docs/ADDING_SOURCES.md`).
