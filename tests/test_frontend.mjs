import assert from "node:assert/strict";
import test from "node:test";

import { buildDataUrls, resolveRepoConfig } from "../site/config.js";
import {
  canonicalizeUrlClient,
  extractTextSafelyFromHtml,
  filterWillisonAtomEntries,
  isSentinelDateClient,
  mapRehbergerEntries,
  parseOpenAiChangelogMd,
  parseOpenRouterFastLane,
  parseXmlFeedBrowser,
  passesFastLaneCommunityGate,
  stripXmlHazardsClient,
} from "../site/fastlane.js";
import {
  escapeHtml,
  filterFeedItems,
  formatRelativeTime,
  renderUnifiedDiffHtml,
  safeHref,
} from "../site/app.js";

test("resolveRepoConfig auto-detects GitHub Pages owner/repo and builds SHA-pinned JSON + live-branch RSS URLs", () => {
  const cfg = resolveRepoConfig(
    { hostname: "alice.github.io", pathname: "/AiResearcher/" },
    { getItem: () => null }
  );
  assert.equal(cfg.owner, "alice");
  assert.equal(cfg.repo, "AiResearcher");
  assert.equal(cfg.hasGitHubRepo, true);

  const urls = buildDataUrls(cfg, "abcdef123456");
  assert.equal(
    urls.feed,
    "https://raw.githubusercontent.com/alice/AiResearcher/abcdef123456/feed.json"
  );
  // RSS subscriptions must ALWAYS point to the moving data branch, NEVER a frozen SHA!
  assert.equal(
    urls.rssCritical,
    "https://raw.githubusercontent.com/alice/AiResearcher/data/critical.xml"
  );
  assert.equal(
    urls.rssAll,
    "https://raw.githubusercontent.com/alice/AiResearcher/data/feed.xml"
  );

  // Local dev fallback
  const localCfg = resolveRepoConfig({ hostname: "localhost", pathname: "/" }, { getItem: () => null });
  assert.equal(localCfg.hasGitHubRepo, false);
  assert.equal(buildDataUrls(localCfg).feed, "./data/feed.json");

  // User/org-site GitHub Pages (both "/" and "/index.html") + project-site "/AiResearcher/index.html"
  const userRoot = resolveRepoConfig({ hostname: "Alice.github.io", pathname: "/" }, { getItem: () => null });
  assert.equal(userRoot.owner, "alice");
  assert.equal(userRoot.repo, "alice.github.io");

  const userIndex = resolveRepoConfig({ hostname: "alice.github.io", pathname: "/index.html" }, { getItem: () => null });
  assert.equal(userIndex.owner, "alice");
  assert.equal(userIndex.repo, "alice.github.io");

  const projIndex = resolveRepoConfig(
    { hostname: "alice.github.io", pathname: "/AiResearcher/index.html" },
    { getItem: () => null }
  );
  assert.equal(projIndex.owner, "alice");
  assert.equal(projIndex.repo, "AiResearcher");
});

test("fastlane community gate blocks megacorp hardware noise and passes unknown-lab breakout", () => {
  assert.equal(passesFastLaneCommunityGate("Meta glasses banned in exam halls"), false);
  assert.equal(passesFastLaneCommunityGate("Apple updates MacBook trackpad"), false);
  assert.equal(passesFastLaneCommunityGate("Meta releases Muse Spark open-weight LLM"), true);
  assert.equal(
    passesFastLaneCommunityGate("Neutrino-2 70B open-weights reasoning model beats frontier baselines"),
    true
  );
  assert.equal(passesFastLaneCommunityGate("OpenAI GPT-5.6 prompt caching surcharge"), true);
});

test("fastlane parses OpenAI changelog.md, OpenRouter models (stripping :free & canonical entities), and Willison filter", () => {
  const md = `# Updates\n## 2026\n### Jul 9\n- Added explicit prompt caching controls with 1.25x write surcharge.\n### Jul 8\n- Released minor SDK update.\n`;
  const cl = parseOpenAiChangelogMd(md, "2026-12-25T00:00:00Z");
  assert.equal(cl.length, 2);
  assert.equal(cl[0].lane, "critical");
  assert.notEqual(cl[0].canonical_url, cl[1].canonical_url);
  assert.match(cl[0].canonical_url, /#jul-9$/);
  // maxAgeDays=7 filters out older July entries during live overlay
  assert.equal(parseOpenAiChangelogMd(md, "2026-12-25T00:00:00Z", { maxAgeDays: 7 }).length, 0);

  const nowMs = Date.parse("2026-12-25T00:00:00Z");
  const orItems = parseOpenRouterFastLane(
    {
      data: [
        {
          id: "openai/gpt-6.3-astra",
          name: "OpenAI: GPT-6.3 Astra",
          created: Math.floor(nowMs / 1000) - 3600,
          context_length: 1000000,
          pricing: { prompt: "0.000005", completion: "0.00002", input_cache_write: "0.00000625" },
        },
        {
          id: "openai/gpt-6.3-astra:free",
          name: "OpenAI: GPT-6.3 Astra (free)",
          created: Math.floor(nowMs / 1000) - 3600,
          pricing: { prompt: "0", completion: "0" },
        },
      ],
    },
    nowMs
  );
  assert.equal(orItems.length, 1);
  assert.equal(orItems[0].model_ids[0], "gpt-6.3-astra");
  assert.equal(orItems[0].entity, "OpenAI");

  const willison = filterWillisonAtomEntries(
    [
      { title: "Quoting Sam Altman", url: "https://simonwillison.net/2026/Dec/24/q/", bodyText: "x".repeat(3000) },
      { title: "Short link", url: "https://simonwillison.net/2026/Dec/24/s/", bodyText: "tiny" },
      { title: "GPT-6.3 Astra review", url: "https://simonwillison.net/entries/2026/Dec/24/gpt/", bodyText: "good" },
    ],
    "2026-12-25T00:00:00Z"
  );
  assert.equal(willison.length, 1);
  assert.equal(willison[0].title, "GPT-6.3 Astra review");
});

test("UI helpers escape XSS safely, block javascript: URLs, highlight unified diffs, and filter lanes/toggles", () => {
  assert.equal(escapeHtml('<script>alert("x")</script>'), "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;");
  assert.equal(safeHref("javascript:alert(1)"), "#");
  assert.equal(safeHref("data:text/html,<script>x</script>"), "#");
  assert.equal(safeHref("https://openai.com/index/a?x=1&y=2"), "https://openai.com/index/a?x=1&amp;y=2");
  assert.equal(stripXmlHazardsClient("\uFEFF<rss>\x0bhi</rss>"), "<rss>hi</rss>");
  assert.equal(extractTextSafelyFromHtml('<p>Hello <img src=x onerror="alert(1)"> world</p>'), "Hello world");
  const diffHtml = renderUnifiedDiffHtml("@@ -1 +1 @@\n-old\n+new <tag>");
  assert.match(diffHtml, /class="diff-line hdr"/);
  assert.match(diffHtml, /class="diff-line del"/);
  assert.match(diffHtml, /class="diff-line add"/);
  assert.doesNotMatch(diffHtml, /<tag>/);

  const items = [
    { id: "1", lane: "critical", entity: "OpenAI", title: "GPT-5.6 cache surcharge", tags: ["COST_CACHE_BILLING"], is_paywalled: false },
    { id: "2", lane: "voices", entity: "Nathan Lambert", title: "DeepSeek analysis", tags: ["PAYWALLED_PREVIEW"], is_paywalled: true },
    { id: "3", lane: "voices", entity: "Dean Ball", title: "AI executive order", tags: ["POLICY"], is_paywalled: false },
  ];

  const frontier = filterFeedItems(items, {
    activeTab: "frontier",
    selectedEntity: "",
    search: "",
    hidePaywalled: false,
    hidePolicy: false,
    unreadOnly: false,
    bookmarkedOnly: false,
    readSet: new Set(),
    bookmarkSet: new Set(),
  });
  assert.deepEqual(frontier.map((i) => i.id), ["1"]);

  const voicesFiltered = filterFeedItems(items, {
    activeTab: "voices",
    selectedEntity: "",
    search: "",
    hidePaywalled: true,
    hidePolicy: true,
    unreadOnly: false,
    bookmarkedOnly: false,
    readSet: new Set(),
    bookmarkSet: new Set(),
  });
  assert.deepEqual(voicesFiltered, []);

  assert.equal(
    canonicalizeUrlClient("https://www.developers.openai.com/api/docs/pricing.md?utm_source=x"),
    "https://developers.openai.com/api/docs/pricing"
  );
  assert.equal(formatRelativeTime("2026-12-25T00:00:00Z", Date.parse("2026-12-25T02:00:00Z")), "2h ago");
});

test("fastlane Rehberger CVE/exfiltration escalation, tag parity, sentinel date guard, and XML parser hygiene", () => {
  const nowIso = "2026-12-25T00:00:00Z";
  const mapped = mapRehbergerEntries(
    [
      {
        title: "Claude MCP data exfiltration via tool poisoning",
        url: "https://embracethered.com/blog/posts/2026/claude-mcp-exfil/",
        publishedAt: "2026-12-24T12:00:00Z",
        bodyText: "Demonstrating silent data exfiltration in Anthropic Claude MCP servers.",
      },
      {
        title: "OpenAI Codex sandbox bug exploited in the wild",
        url: "https://embracethered.com/blog/posts/2026/codex-exploit/",
        publishedAt: "2026-12-24T14:00:00Z",
        bodyText: "Details of the exploited command flow.",
      },
      {
        title: "Notes on defensive threat modeling",
        url: "https://embracethered.com/blog/posts/2026/threat-modeling/",
        publishedAt: "2026-12-24T16:00:00Z",
        bodyText: "General architecture hygiene for engineering teams.",
      },
    ],
    nowIso
  );

  assert.equal(mapped.length, 3);
  assert.equal(mapped[0].lane, "critical");
  assert.equal(mapped[0].score, 135);
  assert.deepEqual(mapped[0].tags, ["SECURITY", "LIVE_FASTLANE"]);

  assert.equal(mapped[1].lane, "critical");
  assert.equal(mapped[1].score, 135);
  assert.deepEqual(mapped[1].tags, ["SECURITY", "LIVE_FASTLANE"]);

  assert.equal(mapped[2].lane, "voices");
  assert.equal(mapped[2].score, 70);
  assert.deepEqual(mapped[2].tags, ["SECURITY", "LIVE_FASTLANE"]);

  // Hugo 0001 sentinels (which V8 Date.parse turns into 2001!) and empty/invalid dates must be rejected
  assert.equal(isSentinelDateClient("Mon, 01 Jan 0001 00:00:00 +0000"), true);
  assert.equal(isSentinelDateClient("Mon, 01 Jan 0001 00:00:00 GMT"), true);
  assert.equal(isSentinelDateClient("0001-01-01T00:00:00Z"), true);
  assert.equal(isSentinelDateClient(""), true);
  assert.equal(isSentinelDateClient("not-a-date"), true);
  // Valid RFC-2822 with numeric timezone offsets (+0000, -0800) must NOT trip sentinel guard
  assert.equal(isSentinelDateClient("Thu, 24 Dec 2026 10:30:00 +0000"), false);
  assert.equal(isSentinelDateClient("Thu, 24 Dec 2026 10:30:00 -0800"), false);
  assert.equal(isSentinelDateClient("2026-12-24T10:30:00Z"), false);

  // Exercise parseXmlFeedBrowser directly via a lightweight DOMParser stub
  const prevDomParser = globalThis.DOMParser;
  const makeNode = (fields) => ({
    querySelector: (sel) => {
      for (const part of sel.split(",").map((s) => s.trim())) {
        if (Object.prototype.hasOwnProperty.call(fields, part) && fields[part] !== undefined) {
          return { textContent: fields[part], getAttribute: () => null };
        }
      }
      return null;
    },
  });
  const stubItems = [
    makeNode({ title: "Missing Link", link: "", pubDate: "Thu, 24 Dec 2026 10:00:00 +0000", description: "drop" }),
    makeNode({ title: "Hugo Sentinel", link: "https://embracethered.com/faq/", pubDate: "Mon, 01 Jan 0001 00:00:00 +0000", description: "drop" }),
    makeNode({ title: "Undated Page", link: "https://embracethered.com/about/", pubDate: "", description: "drop" }),
    makeNode({ title: "Valid Security Post", link: "/blog/posts/2026/valid/", pubDate: "Thu, 24 Dec 2026 12:00:00 +0000", description: "Real CVE details" }),
  ];
  globalThis.DOMParser = class {
    parseFromString(str, mime) {
      if (mime === "text/html") {
        return { body: { textContent: str.replace(/<[^>]+>/g, " ") } };
      }
      return {
        documentElement: { localName: "rss" },
        querySelector: () => null,
        querySelectorAll: (sel) => (sel === "item" ? stubItems : []),
      };
    }
  };
  try {
    const parsed = parseXmlFeedBrowser("<rss></rss>", "https://embracethered.com/blog/index.xml");
    assert.equal(parsed.length, 1);
    assert.equal(parsed[0].title, "Valid Security Post");
    assert.equal(parsed[0].url, "https://embracethered.com/blog/posts/2026/valid/");
    assert.equal(parsed[0].publishedAt, "2026-12-24T12:00:00.000Z");
  } finally {
    globalThis.DOMParser = prevDomParser;
  }
});
