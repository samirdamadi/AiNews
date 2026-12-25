/**
 * Browser Live Fast-Lane Overlay (F5 instant freshness for 1-30 min window).
 * Fetches ONLY lightweight, high-velocity, CORS-open endpoints in parallel.
 * Never hits low-cadence personal blogs or CORS-blocked vendor docs.
 */

const DEDICATED_AI_RE = /\b(openai|anthropic|claude|chatgpt|deepseek|qwen|z\.ai|zhipu|glm-\d|moonshot|kimi|minimax|mistral|xai|grok|cohere|openrouter|litellm|hugging\s*face|vllm|sglang|ollama|perplexity|cursor|codex|mcp)\b/i;
const MEGACORP_RE = /\b(meta|google|apple|microsoft|amazon|nvidia|facebook|alphabet|tesla)\b/i;
const AI_CONCEPT_RE = /\b(ai|llm|llms|gpt|claude|gemini|deepseek|qwen|glm|kimi|mistral|grok|llama|muse|agent|agents|agentic|prompt|caching|cache|inference|weights|training|rlhf|cuda|neural|diffusion|transformer|benchmark|eval|mcp|codex|bedrock|vertex|foundry|openrouter|vllm|sglang|ollama|token|context\s+window|reasoning\s+model)\b/i;
const BREAKOUT_PARAM_RE = /\b\d+(?:\.\d+)?[BM]\b/i;
const BREAKOUT_TECH_RE = /\b(reasoning|open[\s-]?weights?|weights|inference|llm|model|benchmark|sota|outperforms?|beats?|checkpoint|gguf|fp8|moe|released?)\b/i;

const SEC_TRIGGER_RE = /\b(CVE-\d{4}-\d{4,7}|0-day|zero[\s-]?day|rce|remote\s+code\s+execution|data\s+exfiltrat(?:es?|ed|ing|ion)|sandbox\s+escape|auth(?:entication)?\s+bypass|prompt\s+injection|exploit(?:s|ed|ing)?|vulnerabilit(?:y|ies))\b/i;
const PROD_STACK_RE = /\b(openai|chatgpt|codex|claude|anthropic|gemini|deepseek|qwen|glm|meta|grok|mistral|openrouter|mcp|litellm|vllm|ollama|cursor|copilot|bedrock|vertex)\b/i;

const OR_ALLOW_PREFIXES = [
  "openai/", "anthropic/", "google/", "deepseek/", "qwen/",
  "z-ai/", "zhipu/", "meta-llama/", "meta/", "x-ai/",
  "mistralai/", "moonshotai/", "minimax/", "cohere/",
];
const OR_STRIP_SUFFIXES = [":free", ":batch", ":nitro", ":tee", ":floor", ":exacto", ":extended", ":online"];
const QUANT_SUFFIX_RE = /(?:[-_](?:fp8|fp4|nvfp4|bf16|fp16|gguf|awq|gptq|exl2|mlx|int4|int8|w4a16|w8a8|4bit|8bit|onnx))+$/i;

const PROVIDER_ENTITY_MAP = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  google: "Google AI",
  deepseek: "DeepSeek",
  "deepseek-ai": "DeepSeek",
  qwen: "Qwen",
  "z-ai": "GLM / Z.ai",
  "zai-org": "GLM / Z.ai",
  zhipu: "GLM / Z.ai",
  meta: "Meta",
  "meta-llama": "Meta",
  "meta-models": "Meta",
  "x-ai": "xAI",
  xai: "xAI",
  mistralai: "Mistral AI",
  mistral: "Mistral AI",
  moonshotai: "Moonshot / Kimi",
  minimax: "MiniMax",
  cohere: "Cohere",
};

const MONTH_INDEX = {
  jan: 0, january: 0, feb: 1, february: 1, mar: 2, march: 2,
  apr: 3, april: 3, may: 4, jun: 5, june: 5, jul: 6, july: 6,
  aug: 7, august: 7, sep: 8, sept: 8, september: 8,
  oct: 9, october: 9, nov: 10, november: 10, dec: 11, december: 11,
};

function mapEntityName(rawKey) {
  const k = String(rawKey || "").toLowerCase();
  return PROVIDER_ENTITY_MAP[k] || rawKey;
}

function isSafeHttpUrl(url) {
  if (!url) return false;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:";
  } catch {
    return false;
  }
}

function parseUtcHeadingDate(rawDate, fallbackYear) {
  const iso = rawDate.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
  if (iso) {
    return Date.UTC(Number(iso[1]), Number(iso[2]) - 1, Number(iso[3]));
  }
  const mdy = rawDate.match(/^([A-Za-z]+)\.?\s+(\d{1,2})(?:,\s*(\d{4}))?$/);
  if (mdy) {
    const mIdx = MONTH_INDEX[mdy[1].toLowerCase()];
    if (mIdx !== undefined) {
      const yr = mdy[3] ? Number(mdy[3]) : fallbackYear;
      return Date.UTC(yr, mIdx, Number(mdy[2]));
    }
  }
  return NaN;
}

export function stripXmlHazardsClient(xmlText) {
  return String(xmlText || "")
    .replace(/^\uFEFF/, "")
    .replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, "");
}

export function extractTextSafelyFromHtml(rawHtml) {
  const str = String(rawHtml || "");
  if (!str) return "";
  if (typeof DOMParser !== "undefined") {
    // Parse inside an inert HTML document (never executes inline onerror/onload or fetches <img>!)
    const htmlDoc = new DOMParser().parseFromString(str, "text/html");
    return (htmlDoc.body?.textContent || "").replace(/\s+/g, " ").trim();
  }
  return str.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

export function canonicalizeUrlClient(url) {
  if (!url) return "";
  try {
    const u = new URL(url);
    const host = u.hostname.toLowerCase().replace(/^www\./, "");
    let path = u.pathname.replace(/\/{2,}/g, "/");
    if (path.endsWith(".md")) path = path.slice(0, -3);
    if (path.endsWith(".html")) path = path.slice(0, -5);
    if (path.length > 1 && path.endsWith("/")) path = path.slice(0, -1);
    const kept = [];
    for (const [k, v] of u.searchParams.entries()) {
      const kl = k.toLowerCase();
      if (!kl.startsWith("utm_") && !["ref", "fbclid", "gclid", "source"].includes(kl)) {
        kept.push([k, v]);
      }
    }
    kept.sort((a, b) => a[0].localeCompare(b[0]));
    const q = kept.length ? "?" + new URLSearchParams(kept).toString() : "";
    return `https://${host}${path}${q}`;
  } catch {
    return url.trim();
  }
}

export function passesFastLaneCommunityGate(title) {
  if (!title) return false;
  if (DEDICATED_AI_RE.test(title)) return true;
  if (BREAKOUT_PARAM_RE.test(title) && BREAKOUT_TECH_RE.test(title)) return true;
  if (MEGACORP_RE.test(title)) {
    return AI_CONCEPT_RE.test(title);
  }
  return /\b(llms?|large\s+language\s+model|prompt\s+caching|coding\s+agent|open[\s-]?weight|reasoning\s+model|ai\s+model|ai\s+benchmark|swe-bench|arc-agi)\b/i.test(title);
}

export function parseOpenAiChangelogMd(mdText, nowIso, { maxAgeDays = null } = {}) {
  const items = [];
  const lines = (mdText || "").split(/\r?\n/);
  const nowMs = Date.parse(nowIso) || Date.now();
  const yearMatch = (mdText || "").match(/\b(20\d{2})\b/);
  let currentYear = yearMatch ? Number(yearMatch[1]) : new Date(nowMs).getUTCFullYear();
  const dateHeadingRe = /^#{2,3}\s+((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:,\s*\d{4})?|\d{4}-\d{2}-\d{2})(.*)$/i;
  const seenSlugs = new Map();

  for (let i = 0; i < lines.length && items.length < 4; i++) {
    const line = lines[i].trim();
    const yrOnly = line.match(/^#{1,2}\s+(20\d{2})\s*$/);
    if (yrOnly) {
      currentYear = Number(yrOnly[1]);
      continue;
    }
    const m = line.match(dateHeadingRe);
    if (!m) continue;
    const rawDate = m[1];
    let parsedDate = parseUtcHeadingDate(rawDate, currentYear);
    if (Number.isNaN(parsedDate)) continue;
    if (!/\b20\d{2}\b/.test(rawDate) && parsedDate > nowMs + 2 * 86400 * 1000) {
      parsedDate = parseUtcHeadingDate(rawDate, currentYear - 1);
    }
    if (maxAgeDays !== null && nowMs - parsedDate > maxAgeDays * 86400 * 1000) {
      continue;
    }
    // Collect first non-empty bullet/paragraph line under this date heading
    let summary = "";
    for (let j = i + 1; j < Math.min(lines.length, i + 12); j++) {
      const sub = lines[j].trim();
      if (/^#{1,3}\s+/.test(sub)) break;
      if (sub) {
        summary = sub.replace(/^[-*•]\s+/, "").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
        break;
      }
    }
    const title = (m[2] || "").replace(/^[\s:\-–—]+/, "").trim() || summary.slice(0, 110);
    if (!title) continue;
    const baseSlug = rawDate.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    const occ = seenSlugs.get(baseSlug) || 0;
    seenSlugs.set(baseSlug, occ + 1);
    const slug = occ > 0 ? `${baseSlug}-${occ}` : baseSlug;
    const url = `https://developers.openai.com/api/docs/changelog#${slug}`;
    items.push({
      id: `fastlane_openai_${slug}_${title.slice(0, 20).replace(/\W+/g, "")}`,
      title: `OpenAI: ${title}`,
      url,
      // Preserve #slug anchor so multiple entries don't collapse AND match backend canonical_url!
      canonical_url: `${canonicalizeUrlClient(url)}#${slug}`,
      source_id: "openai_docs_watch",
      source_name: "OpenAI Changelog (Live)",
      entity: "OpenAI",
      entity_type: "organization",
      tier: "first_party_doc",
      lane: /pric|cach|deprecat|retir|surcharge|breaking/i.test(`${title} ${summary}`) ? "critical" : "models_labs",
      published_at: new Date(parsedDate).toISOString(),
      discovered_at: nowIso,
      summary: summary.slice(0, 280),
      tags: ["API_SDK", "LIVE_FASTLANE"],
      model_ids: [],
      score: 85,
      score_breakdown: [{ rule: "fastlane:openai_changelog", delta: 85, reason: "Live browser check (CORS=*)" }],
      diff_hunks: [],
      corroborations: [],
      analysis_links: [],
      is_paywalled: false,
      _fastlane: true,
    });
  }
  return items;
}

export function parseOpenRouterFastLane(json, nowMs) {
  const cutoffSec = Math.floor(nowMs / 1000) - 48 * 3600;
  const nowIso = new Date(nowMs).toISOString();
  const out = [];
  for (const m of json?.data || []) {
    const id = String(m.id || "");
    if (!id || OR_STRIP_SUFFIXES.some((s) => id.toLowerCase().endsWith(s))) continue;
    if (!OR_ALLOW_PREFIXES.some((p) => id.toLowerCase().startsWith(p))) continue;
    if (!m.created || Number(m.created) < cutoffSec) continue;
    const provider = id.split("/")[0];
    const url = `https://openrouter.ai/${id}`;
    const promptM = m.pricing?.prompt ? (Number(m.pricing.prompt) * 1e6).toFixed(2) : "?";
    const compM = m.pricing?.completion ? (Number(m.pricing.completion) * 1e6).toFixed(2) : "?";
    const cwM = m.pricing?.input_cache_write ? `, cache_write $${(Number(m.pricing.input_cache_write) * 1e6).toFixed(2)}/M` : "";
    out.push({
      id: `fastlane_or_${id.replace(/[^a-z0-9]/gi, "_")}`,
      title: `New model live on OpenRouter: ${m.name || id}`,
      url,
      canonical_url: canonicalizeUrlClient(url),
      source_id: "oracle_openrouter_models",
      source_name: "OpenRouter API (Live)",
      entity: mapEntityName(provider),
      entity_type: "organization",
      tier: "oracle",
      lane: "critical",
      published_at: new Date(Number(m.created) * 1000).toISOString(),
      discovered_at: nowIso,
      summary: `Context: ${m.context_length || "?"} · Input $${promptM}/M · Output $${compM}/M${cwM}`,
      tags: ["NEW_MODEL", "COST_CACHE_BILLING", "LIVE_FASTLANE"],
      model_ids: [id.split("/").pop().toLowerCase()],
      score: 120,
      score_breakdown: [{ rule: "fastlane:openrouter", delta: 120, reason: "Detected live on OpenRouter within 48h" }],
      diff_hunks: [],
      corroborations: [],
      analysis_links: [],
      is_paywalled: false,
      _fastlane: true,
    });
  }
  return out;
}

export function filterWillisonAtomEntries(entries, nowIso) {
  const out = [];
  for (const e of entries) {
    const title = (e.title || "").trim();
    if (!title || /^quoting\s/i.test(title)) continue;
    const isEntry = (e.url || "").toLowerCase().includes("/entries/");
    const bodyLen = (e.bodyText || "").length;
    if (!isEntry && bodyLen < 1800) continue;
    out.push({
      id: `fastlane_willison_${canonicalizeUrlClient(e.url).slice(-24)}`,
      title,
      url: e.url,
      canonical_url: canonicalizeUrlClient(e.url),
      source_id: "voice_simon_willison",
      source_name: "Simon Willison (Live)",
      entity: "Simon Willison",
      entity_type: "person",
      tier: "1B",
      lane: "voices",
      published_at: e.publishedAt || nowIso,
      discovered_at: nowIso,
      summary: (e.bodyText || "").slice(0, 280),
      tags: ["LIVE_FASTLANE"],
      model_ids: [],
      score: 60,
      score_breakdown: [{ rule: "fastlane:willison_ai", delta: 60, reason: isEntry ? "Full /entries/ post" : `Long note (${bodyLen}c)` }],
      diff_hunks: [],
      corroborations: [],
      analysis_links: [],
      is_paywalled: false,
      _fastlane: true,
    });
  }
  return out;
}

export function isSentinelDateClient(rawDate) {
  const s = String(rawDate || "").trim();
  if (!s) return true;
  // Guard Hugo/CMS 4-digit years < 1900 BEFORE Date.parse() because V8 maps "0001" -> 2001!
  if (/^(?:0\d{3}|1[0-8]\d{2})[-/]/.test(s)) return true;
  if (/\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(?:0\d{3}|1[0-8]\d{2})\b/i.test(s)) return true;
  if (/\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?:0\d{3}|1[0-8]\d{2})\b/i.test(s)) return true;
  const ts = Date.parse(s);
  if (Number.isNaN(ts)) return true;
  return new Date(ts).getUTCFullYear() < 2000;
}

export function mapRehbergerEntries(entries, nowIso) {
  return (entries || []).map((e) => {
    const text = `${e.title || ""} ${e.bodyText || ""}`;
    const escalate = SEC_TRIGGER_RE.test(text) && PROD_STACK_RE.test(text);
    return {
      id: `fastlane_rehberger_${canonicalizeUrlClient(e.url).slice(-24)}`,
      title: e.title,
      url: e.url,
      canonical_url: canonicalizeUrlClient(e.url),
      source_id: "voice_johann_rehberger",
      source_name: "Johann Rehberger (Live)",
      entity: "Johann Rehberger",
      entity_type: "person",
      tier: "1B",
      lane: escalate ? "critical" : "voices",
      published_at: e.publishedAt || nowIso,
      discovered_at: nowIso,
      summary: (e.bodyText || "").slice(0, 280),
      tags: ["SECURITY", "LIVE_FASTLANE"],
      model_ids: [],
      score: escalate ? 135 : 70,
      score_breakdown: [{
        rule: escalate ? "fastlane:cve_escalation" : "fastlane:rehberger",
        delta: escalate ? 135 : 70,
        reason: escalate ? "Production-stack CVE escalated live" : "Live security blog post",
      }],
      diff_hunks: [],
      corroborations: [],
      analysis_links: [],
      is_paywalled: false,
      _fastlane: true,
    };
  });
}

export function parseXmlFeedBrowser(xmlText, baseUrl = "") {
  if (typeof DOMParser === "undefined") return [];
  const cleaned = stripXmlHazardsClient(xmlText).trim();
  if (!cleaned) return [];
  const doc = new DOMParser().parseFromString(cleaned, "application/xml");
  if (doc.querySelector("parsererror")) return [];
  const isAtom = doc.documentElement?.localName === "feed";
  const nodes = isAtom ? Array.from(doc.querySelectorAll("entry")) : Array.from(doc.querySelectorAll("item"));
  const out = [];
  for (const n of nodes.slice(0, 12)) {
    const title = extractTextSafelyFromHtml(n.querySelector("title")?.textContent || "");
    let rawUrl = "";
    if (isAtom) {
      const alt = n.querySelector('link[rel="alternate"]') || n.querySelector("link");
      rawUrl = alt?.getAttribute("href") || alt?.textContent?.trim() || "";
    } else {
      rawUrl = n.querySelector("link")?.textContent?.trim() || "";
    }
    if (!rawUrl) continue;
    let url = "";
    try {
      url = baseUrl ? new URL(rawUrl, baseUrl).href : rawUrl;
    } catch {
      url = "";
    }
    if (!title || !isSafeHttpUrl(url)) continue;

    const pub = n.querySelector("published, updated, pubDate")?.textContent?.trim() || "";
    if (isSentinelDateClient(pub)) {
      continue; // Drop undated or Hugo/CMS sentinel-date items
    }
    const parsedTs = Date.parse(pub);
    const rawHtml = n.querySelector("content, summary, description")?.textContent || "";
    const bodyText = extractTextSafelyFromHtml(rawHtml);
    out.push({
      title,
      url,
      publishedAt: new Date(parsedTs).toISOString(),
      bodyText,
    });
  }
  return out;
}

async function fetchJsonTimeout(url, timeoutMs = 6000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(url, { signal: ctrl.signal });
    if (!r.ok) return null;
    return await r.json();
  } catch {
    return null;
  } finally {
    clearTimeout(t);
  }
}

async function fetchTextTimeout(url, timeoutMs = 6000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(url, { signal: ctrl.signal });
    if (!r.ok) return null;
    return await r.text();
  } catch {
    return null;
  } finally {
    clearTimeout(t);
  }
}

export async function runBrowserFastLane(existingCanonicalUrls = new Set()) {
  const nowMs = Date.now();
  const nowIso = new Date(nowMs).toISOString();
  const since24h = Math.floor(nowMs / 1000) - 24 * 3600;
  const cutoff48hMs = nowMs - 48 * 3600 * 1000;

  const tasks = [
    // 1. HN Algolia (>150 pts, last 24h)
    fetchJsonTimeout(
      `https://hn.algolia.com/api/v1/search_by_date?tags=story&numericFilters=points>150,created_at_i>${since24h}&hitsPerPage=40`
    ).then((d) => {
      if (!d?.hits) return [];
      return d.hits
        .filter((h) => passesFastLaneCommunityGate(h.title))
        .map((h) => {
          const url = h.url || `https://news.ycombinator.com/item?id=${h.objectID}`;
          return {
            id: `fastlane_hn_${h.objectID}`,
            title: h.title,
            url,
            canonical_url: canonicalizeUrlClient(url),
            source_id: "comm_hn_algolia",
            source_name: "Hacker News (Live)",
            entity: "Hacker News",
            entity_type: "community",
            lane: "community",
            published_at: h.created_at || nowIso,
            discovered_at: nowIso,
            summary: `Hacker News (${h.points} pts, ${h.num_comments || 0} comments) — https://news.ycombinator.com/item?id=${h.objectID}`,
            tags: ["LIVE_FASTLANE"],
            model_ids: [],
            score: 48 + Math.min(Math.floor((h.points || 0) / 50) * 3, 24),
            score_breakdown: [{ rule: "fastlane:hn_algolia", delta: 48, reason: `Live HN (${h.points} pts)` }],
            diff_hunks: [],
            corroborations: [],
            analysis_links: [],
            is_paywalled: false,
            _fastlane: true,
          };
        });
    }),

    // 2. OpenAI changelog.md (CORS=*, recent 7d only for live overlay)
    fetchTextTimeout("https://developers.openai.com/api/docs/changelog.md").then((txt) =>
      txt ? parseOpenAiChangelogMd(txt, nowIso, { maxAgeDays: 7 }) : []
    ),

    // 3. OpenRouter models API (CORS=*)
    fetchJsonTimeout("https://openrouter.ai/api/v1/models").then((d) =>
      d ? parseOpenRouterFastLane(d, nowMs) : []
    ),

    // 4. Hugging Face recent org launches (createdAt <= 48h, quant dedup)
    Promise.all(
      ["deepseek-ai", "Qwen", "zai-org", "meta-models", "mistralai"].map(async (org) => {
        const list = await fetchJsonTimeout(
          `https://huggingface.co/api/models?author=${encodeURIComponent(org)}&sort=createdAt&direction=-1&limit=10`
        );
        if (!Array.isArray(list)) return [];
        const seenBase = new Set();
        const out = [];
        for (const m of list) {
          const ts = Date.parse(m.createdAt || "");
          if (Number.isNaN(ts) || ts < cutoff48hMs) continue;
          const repoName = (m.id || "").split("/").pop();
          const base = repoName.replace(QUANT_SUFFIX_RE, "");
          if (seenBase.has(base.toLowerCase())) continue;
          seenBase.add(base.toLowerCase());
          const url = `https://huggingface.co/${m.id}`;
          const entityName = mapEntityName(org);
          out.push({
            id: `fastlane_hf_${org}_${base.toLowerCase()}`,
            title: `${entityName} open-weight release: ${base}`,
            url,
            canonical_url: canonicalizeUrlClient(url),
            source_id: `hf_${org.toLowerCase()}`,
            source_name: `Hugging Face — ${org} (Live)`,
            entity: entityName,
            entity_type: "organization",
            lane: "models_labs",
            published_at: new Date(ts).toISOString(),
            discovered_at: nowIso,
            summary: `New Hugging Face model repo \`${m.id}\` discovered via live fast-lane.`,
            tags: ["OPEN_WEIGHTS", "NEW_MODEL", "LIVE_FASTLANE"],
            model_ids: [],
            score: 80,
            score_breakdown: [{ rule: "fastlane:hf_createdAt", delta: 80, reason: "Created within 48h on HF" }],
            diff_hunks: [],
            corroborations: [],
            analysis_links: [],
            is_paywalled: false,
            _fastlane: true,
          });
        }
        return out;
      })
    ).then((arrs) => arrs.flat()),

    // 5. Simon Willison AI Atom (CORS=*)
    fetchTextTimeout("https://simonwillison.net/tags/ai.atom").then((xml) =>
      xml
        ? filterWillisonAtomEntries(
            parseXmlFeedBrowser(xml, "https://simonwillison.net/tags/ai.atom").filter(
              (e) => Date.parse(e.publishedAt) >= cutoff48hMs
            ),
            nowIso
          )
        : []
    ),

    // 6. Johann Rehberger / Embrace The Red RSS (CORS=* + CVE escalation)
    fetchTextTimeout("https://embracethered.com/blog/index.xml").then((xml) => {
      if (!xml) return [];
      const entries = parseXmlFeedBrowser(xml, "https://embracethered.com/blog/index.xml").filter(
        (e) => Date.parse(e.publishedAt) >= cutoff48hMs
      );
      return mapRehbergerEntries(entries, nowIso);
    }),
  ];

  const settled = await Promise.allSettled(tasks);
  const fresh = [];
  const seenCanon = new Set(existingCanonicalUrls);

  for (const res of settled) {
    if (res.status !== "fulfilled" || !Array.isArray(res.value)) continue;
    for (const item of res.value) {
      const canon = item.canonical_url || canonicalizeUrlClient(item.url);
      if (seenCanon.has(canon)) continue;
      seenCanon.add(canon);
      fresh.push(item);
    }
  }
  return fresh;
}
