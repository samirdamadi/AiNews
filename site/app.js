import { buildDataUrls, resolveRepoConfig } from "./config.js";
import { canonicalizeUrlClient, runBrowserFastLane } from "./fastlane.js";

const STORAGE_KEYS = {
  READ: "ai_tracker_read_ids",
  BOOKMARKS: "ai_tracker_bookmarks",
  LAST_VISIT: "ai_tracker_last_visit",
  THEME: "ai_tracker_theme",
  SETTINGS: "ai_tracker_settings",
  PREFS: "ai_tracker_prefs",
};

const TAG_LABELS = {
  COST_CACHE_BILLING: "COST / CACHE",
  BREAKING_DEPRECATION: "BREAKING / DEPRECATION",
  SECURITY: "SECURITY",
  NEW_MODEL: "NEW MODEL",
  API_SDK: "API / SDK",
  OPEN_WEIGHTS: "OPEN WEIGHTS",
  EVAL_BENCHMARK: "EVAL",
  RESEARCH: "RESEARCH",
  POLICY: "POLICY",
  CHINA_AI: "CHINA AI",
  PAYWALLED_PREVIEW: "PAYWALLED PREVIEW",
  LIVE_FASTLANE: "LIVE FAST-LANE",
};

const TABS = [
  { id: "frontier", label: "Frontier Focus", lanes: ["critical", "models_labs"] },
  { id: "critical", label: "Critical & API", lanes: ["critical"], criticalStyle: true },
  { id: "models_labs", label: "Models & Labs", lanes: ["models_labs"] },
  { id: "voices", label: "Voices", lanes: ["voices"] },
  { id: "agents_infra", label: "Agents & Infra", lanes: ["agents_infra"] },
  { id: "community", label: "Community", lanes: ["community"] },
  { id: "papers", label: "Papers", lanes: ["papers"] },
  { id: "quarantine", label: "Filtered (Quarantine)", lanes: ["quarantine"] },
];

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function safeHref(url) {
  const raw = String(url ?? "").trim();
  if (!raw) return "#";
  try {
    const parsed = new URL(raw, "https://example.invalid");
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return escapeHtml(raw);
    }
  } catch {
    return "#";
  }
  return "#";
}

export function formatRelativeTime(isoStr, nowMs = Date.now()) {
  if (!isoStr) return "";
  const ts = Date.parse(isoStr);
  if (Number.isNaN(ts)) return isoStr;
  const diffSec = Math.max(0, Math.floor((nowMs - ts) / 1000));
  if (diffSec < 60) return "just now";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 48) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 30) return `${days}d ago`;
  return new Date(ts).toISOString().slice(0, 10);
}

export function renderUnifiedDiffHtml(unifiedDiff) {
  return String(unifiedDiff || "")
    .split("\n")
    .map((line) => {
      let cls = "diff-line";
      if (line.startsWith("+") && !line.startsWith("+++")) cls += " add";
      else if (line.startsWith("-") && !line.startsWith("---")) cls += " del";
      else if (line.startsWith("@@")) cls += " hdr";
      return `<span class="${cls}">${escapeHtml(line)}</span>`;
    })
    .join("");
}

export function filterFeedItems(items, opts) {
  const q = (opts.search || "").trim().toLowerCase();
  return items.filter((item) => {
    if (opts.activeTab !== "quarantine") {
      const tabDef = TABS.find((t) => t.id === opts.activeTab) || TABS[0];
      if (!tabDef.lanes.includes(item.lane)) return false;
    }
    if (opts.selectedEntity && item.entity !== opts.selectedEntity) return false;
    if (opts.hidePaywalled && item.is_paywalled) return false;
    if (opts.hidePolicy && (item.tags || []).includes("POLICY") && item.lane !== "critical") {
      return false;
    }
    if (opts.unreadOnly && opts.readSet.has(item.id)) return false;
    if (opts.bookmarkedOnly && !opts.bookmarkSet.has(item.id)) return false;
    if (q) {
      const hay = [
        item.title,
        item.summary,
        item.entity,
        item.source_name,
        (item.tags || []).join(" "),
        (item.model_ids || []).join(" "),
        (item.diff_hunks || []).map((h) => `${h.section} ${h.unified_diff}`).join(" "),
        item.quarantine_reason || "",
      ]
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

// ---------------- Stateful Browser App ----------------

function loadJsonStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveJsonStorage(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota errors
  }
}

const state = {
  repoCfg: null,
  dataSha: "",
  dataUrls: null,
  feedMeta: {},
  items: [],
  fastLaneItems: [],
  quarantineItems: [],
  healthData: null,
  statusItems: [],
  activeTab: "frontier",
  selectedEntity: "",
  search: "",
  hidePaywalled: false,
  hidePolicy: false,
  unreadOnly: false,
  bookmarkedOnly: false,
  readSet: new Set(),
  bookmarkSet: new Set(),
  previousVisitIso: "",
  openPanels: new Set(),
  healthSearch: "",
  fastLaneStatus: "idle",
};

function initPrefs() {
  state.readSet = new Set(loadJsonStorage(STORAGE_KEYS.READ, []));
  state.bookmarkSet = new Set(loadJsonStorage(STORAGE_KEYS.BOOKMARKS, []));
  const prefs = loadJsonStorage(STORAGE_KEYS.PREFS, {});
  state.hidePaywalled = Boolean(prefs.hidePaywalled);
  state.hidePolicy = Boolean(prefs.hidePolicy);
  state.previousVisitIso = localStorage.getItem(STORAGE_KEYS.LAST_VISIT) || "";

  const theme = localStorage.getItem(STORAGE_KEYS.THEME) || "dark";
  document.documentElement.setAttribute("data-theme", theme);
}

function persistPrefs() {
  saveJsonStorage(STORAGE_KEYS.PREFS, {
    hidePaywalled: state.hidePaywalled,
    hidePolicy: state.hidePolicy,
  });
}

async function resolveLatestDataSha(cfg) {
  if (!cfg.hasGitHubRepo) return "";
  const url = `https://api.github.com/repos/${encodeURIComponent(cfg.owner)}/${encodeURIComponent(cfg.repo)}/commits/${encodeURIComponent(cfg.dataBranch)}`;
  const headers = { Accept: "application/vnd.github+json" };
  if (cfg.pat) headers.Authorization = `Bearer ${cfg.pat}`;
  try {
    const r = await fetch(url, { headers });
    if (!r.ok) return "";
    const json = await r.json();
    return typeof json.sha === "string" ? json.sha : "";
  } catch {
    return "";
  }
}

async function fetchJsonSafe(url) {
  try {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) return null;
    return await r.json();
  } catch {
    return null;
  }
}

async function loadAllData() {
  state.repoCfg = resolveRepoConfig(window.location, window.localStorage);
  setStatusBanner("Loading latest crawl snapshot...");

  // 1. Resolve SHA-pinned immutable raw.githubusercontent.com URL (bypasses CDN 10-min cache)
  state.dataSha = await resolveLatestDataSha(state.repoCfg);
  state.dataUrls = buildDataUrls(state.repoCfg, state.dataSha);

  let feed = await fetchJsonSafe(state.dataUrls.feed);
  // Automatic fallback: branch-ref raw URL -> local ./data/
  if (!feed && state.repoCfg.hasGitHubRepo && state.dataSha) {
    state.dataUrls = buildDataUrls(state.repoCfg, "");
    feed = await fetchJsonSafe(state.dataUrls.feed);
  }
  if (!feed) {
    state.dataUrls = buildDataUrls({ hasGitHubRepo: false }, "");
    feed = await fetchJsonSafe(state.dataUrls.feed);
  }

  const [quarantine, health, status] = await Promise.all([
    fetchJsonSafe(state.dataUrls.quarantine),
    fetchJsonSafe(state.dataUrls.health),
    fetchJsonSafe(state.dataUrls.status),
  ]);

  if (feed) {
    state.feedMeta = {
      generated_at: feed.generated_at || "",
      run_count: feed.run_count || 0,
      entities: feed.entities || [],
    };
    state.items = Array.isArray(feed.items) ? feed.items : [];
  } else {
    state.items = [];
  }

  state.quarantineItems = Array.isArray(quarantine?.items) ? quarantine.items : [];
  state.healthData = health;
  state.statusItems = Array.isArray(status?.items) ? status.items : [];

  updateRssLinks();
  renderAll();

  // 2. Run Browser Live Fast-Lane in parallel for 1-30 min instant overlay
  if (state.repoCfg.fastLaneEnabled) {
    state.fastLaneStatus = "checking";
    renderMetaBar();
    const existingUrls = new Set();
    for (const it of state.items) {
      if (it.canonical_url) existingUrls.add(it.canonical_url);
      if (it.url) existingUrls.add(canonicalizeUrlClient(it.url));
      for (const c of it.corroborations || []) {
        if (c.url) existingUrls.add(canonicalizeUrlClient(c.url));
      }
      for (const a of it.analysis_links || []) {
        if (a.url) existingUrls.add(canonicalizeUrlClient(a.url));
      }
    }
    try {
      const liveItems = await runBrowserFastLane(existingUrls);
      state.fastLaneItems = liveItems;
      state.fastLaneStatus = liveItems.length ? `live:+${liveItems.length}` : "live:0";
    } catch {
      state.fastLaneStatus = "offline";
    }
    renderAll();
  } else {
    state.fastLaneStatus = "disabled";
    renderMetaBar();
  }
}

function getCombinedItems() {
  const merged = [...state.fastLaneItems, ...state.items];
  merged.sort((a, b) => {
    const ta = a.published_at || "";
    const tb = b.published_at || "";
    if (ta !== tb) return tb.localeCompare(ta);
    return (b.score || 0) - (a.score || 0);
  });
  return merged;
}

function setStatusBanner(text) {
  const el = document.getElementById("meta-updated");
  if (el) el.textContent = text;
}

function updateRssLinks() {
  const allLink = document.getElementById("link-rss-all");
  const critLink = document.getElementById("link-rss-critical");
  if (allLink && state.dataUrls) allLink.href = state.dataUrls.rssAll;
  if (critLink && state.dataUrls) critLink.href = state.dataUrls.rssCritical;
}

function renderMetaBar() {
  const updatedEl = document.getElementById("meta-updated");
  if (updatedEl) {
    if (state.feedMeta.generated_at) {
      const rel = formatRelativeTime(state.feedMeta.generated_at);
      const shaTag = state.dataSha ? ` · SHA ${state.dataSha.slice(0, 7)}` : "";
      updatedEl.textContent = `Last crawl: ${rel} (${state.feedMeta.generated_at.replace("T", " ").replace("Z", " UTC")})${shaTag}`;
    } else {
      updatedEl.textContent = "No crawl snapshot loaded yet — run crawler or check Settings.";
    }
  }

  const flEl = document.getElementById("meta-fastlane");
  if (flEl) {
    if (state.fastLaneStatus === "checking") {
      flEl.textContent = "Live Fast-Lane: checking CORS feeds…";
    } else if (state.fastLaneStatus.startsWith("live:+")) {
      flEl.textContent = `Live Fast-Lane: ${state.fastLaneStatus.slice(5)} breaking items overlaid`;
    } else if (state.fastLaneStatus === "live:0") {
      flEl.textContent = "Live Fast-Lane: up to date";
    } else if (state.fastLaneStatus === "disabled") {
      flEl.textContent = "Live Fast-Lane: off";
    } else {
      flEl.textContent = "Live Fast-Lane: unavailable";
    }
  }

  // Health header pill
  const hBtn = document.getElementById("btn-health");
  if (hBtn && state.healthData) {
    const sum = state.healthData.summary || {};
    const ok = (sum.ok || 0) + (sum.not_modified || 0) + (sum.skipped || 0);
    const warn = sum.warn || 0;
    const err = sum.error || 0;
    const dotCls = err > 0 ? "error" : warn > 0 ? "warn" : "ok";
    hBtn.innerHTML = `<span class="status-dot ${dotCls}"></span> Health: ${ok} ok${warn ? ` · ${warn} warn` : ""}${err ? ` · ${err} err` : ""}`;
  }
}

function renderOutageStrip() {
  const el = document.getElementById("outage-strip");
  if (!el) return;
  const cutoff = Date.now() - 48 * 3600 * 1000;
  const recent = state.statusItems.filter((it) => {
    const ts = Date.parse(it.published_at || "");
    return !Number.isNaN(ts) && ts >= cutoff;
  });
  if (!recent.length) {
    el.classList.remove("visible");
    el.innerHTML = "";
    return;
  }
  el.classList.add("visible");
  el.innerHTML = `<strong>Provider Status (48h):</strong> ` + recent
    .slice(0, 4)
    .map(
      (it) =>
        `<a href="${safeHref(it.url)}" target="_blank" rel="noopener">[${escapeHtml(it.entity)}] ${escapeHtml(it.title)} (${escapeHtml(formatRelativeTime(it.published_at))})</a>`
    )
    .join(" · ");
}

function renderCriticalStrip(allItems) {
  const el = document.getElementById("critical-strip");
  if (!el) return;
  const criticals = allItems.filter((it) => it.lane === "critical").slice(0, 5);
  if (!criticals.length) {
    el.style.display = "none";
    return;
  }
  el.style.display = "block";
  el.innerHTML = `
    <div class="critical-strip-header">
      <div class="critical-strip-title">⚡ Lane 1 — Active Critical, Pricing, Cache & Security Alerts (${allItems.filter((i) => i.lane === "critical").length})</div>
      <button class="btn btn-sm" data-action="jump-critical">View all Critical & API →</button>
    </div>
    <div class="critical-list">
      ${criticals
        .map((it) => {
          const panelId = `strip_diff_${it.id}`;
          const isOpen = state.openPanels.has(panelId);
          const hasDiff = (it.diff_hunks || []).length > 0;
          return `
            <div class="critical-mini">
              <div class="critical-mini-top">
                <div>
                  <span class="entity-badge">${escapeHtml(it.entity)}</span>
                  <a class="critical-mini-title" href="${safeHref(it.url)}" target="_blank" rel="noopener">${escapeHtml(it.title)}</a>
                </div>
                <div style="display:flex;align-items:center;gap:6px;">
                  <span class="time-text">${escapeHtml(formatRelativeTime(it.published_at))}</span>
                  ${hasDiff ? `<button class="btn btn-sm" data-toggle-panel="${escapeHtml(panelId)}">${isOpen ? "Hide Diff" : "Inspect Diff"}</button>` : ""}
                </div>
              </div>
              ${hasDiff ? `<div class="expand-panel ${isOpen ? "open" : ""}" id="${escapeHtml(panelId)}">${renderDiffHunksHtml(it)}</div>` : ""}
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

function renderTabs(allItems) {
  const el = document.getElementById("tabs-bar");
  if (!el) return;
  el.innerHTML = TABS.map((tab) => {
    const count =
      tab.id === "quarantine"
        ? state.quarantineItems.length
        : allItems.filter((it) => tab.lanes.includes(it.lane)).length;
    const active = state.activeTab === tab.id ? "active" : "";
    const crit = tab.criticalStyle ? "tab-critical" : "";
    return `<button class="tab-btn ${active} ${crit}" data-tab="${tab.id}">${escapeHtml(tab.label)} <span class="tab-count">${count}</span></button>`;
  }).join("");
}

function renderEntityPills(sourceItems) {
  const el = document.getElementById("entity-pills");
  if (!el) return;
  const counts = new Map();
  const types = new Map();
  for (const it of sourceItems) {
    if (!it.entity) continue;
    counts.set(it.entity, (counts.get(it.entity) || 0) + 1);
    types.set(it.entity, it.entity_type || "organization");
  }
  const sorted = Array.from(counts.entries()).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));

  const allActive = !state.selectedEntity ? "active" : "";
  const pills = [
    `<button class="pill ${allActive}" data-entity="">All (${sourceItems.length})</button>`,
  ];
  for (const [ent, cnt] of sorted.slice(0, 35)) {
    const active = state.selectedEntity === ent ? "active" : "";
    const pCls = types.get(ent) === "person" ? "pill-person" : "";
    pills.push(
      `<button class="pill ${active} ${pCls}" data-entity="${escapeHtml(ent)}">${escapeHtml(ent)} (${cnt})</button>`
    );
  }
  el.innerHTML = pills.join("");
}

function renderDiffHunksHtml(item) {
  return (item.diff_hunks || [])
    .map((h) => {
      const trigs = (h.triggers || []).map((t) => `<span class="tag">${escapeHtml(t)}</span>`).join(" ");
      return `
        <div class="diff-block">
          <div class="diff-heading">
            <span>Section: ${escapeHtml(h.section)}</span>
            <span>${trigs}</span>
          </div>
          <pre class="diff-pre">${renderUnifiedDiffHtml(h.unified_diff)}</pre>
        </div>
      `;
    })
    .join("");
}

function renderScoreBreakdownHtml(item) {
  const rows = (item.score_breakdown || [])
    .map((h) => {
      const cls = h.delta > 0 ? "delta-pos" : h.delta < 0 ? "delta-neg" : "delta-zero";
      const sign = h.delta > 0 ? `+${h.delta}` : String(h.delta);
      return `<tr><td><code>${escapeHtml(h.rule)}</code></td><td class="${cls}">${sign}</td><td>${escapeHtml(h.reason)}</td></tr>`;
    })
    .join("");
  return `<table class="rules-table"><tbody>${rows}</tbody></table>`;
}

function renderCardHtml(item, isQuarantine) {
  const isRead = state.readSet.has(item.id);
  const isBookmarked = state.bookmarkSet.has(item.id);
  const diffPanelId = `diff_${item.id}`;
  const scorePanelId = `score_${item.id}`;
  const diffOpen = state.openPanels.has(diffPanelId);
  const scoreOpen = state.openPanels.has(scorePanelId);
  const hasDiff = (item.diff_hunks || []).length > 0;
  const typeClass = `type-${item.entity_type || "organization"}`;
  const entityPrefix = item.entity_type === "person" ? "👤 " : item.entity_type === "collective" ? "🔬 " : "";

  const tagsHtml = (item.tags || [])
    .map((t) => `<span class="tag tag-${escapeHtml(t)}">${escapeHtml(TAG_LABELS[t] || t)}</span>`)
    .join("");

  const modelsHtml = (item.model_ids || [])
    .slice(0, 4)
    .map((m) => `<span class="tag">${escapeHtml(m)}</span>`)
    .join("");

  const corrobs = item.corroborations || [];
  const analyses = item.analysis_links || [];
  let linksRowHtml = "";
  if (corrobs.length || analyses.length) {
    const parts = [];
    if (corrobs.length) {
      parts.push(
        `<span class="corrob-label">Corroborated:</span>` +
          corrobs
            .map(
              (c) =>
                `<a class="corrob-pill" href="${safeHref(c.url)}" target="_blank" rel="noopener" title="${escapeHtml(c.title)}">${escapeHtml(c.source_name || c.entity)}</a>`
            )
            .join("")
      );
    }
    if (analyses.length) {
      parts.push(
        `<span class="corrob-label">Analysis:</span>` +
          analyses
            .map(
              (a) =>
                `<a class="corrob-pill analysis" href="${safeHref(a.url)}" target="_blank" rel="noopener" title="${escapeHtml(a.title)}">👤 ${escapeHtml(a.entity)}</a>`
            )
            .join("")
      );
    }
    linksRowHtml = `<div class="corrob-row">${parts.join("")}</div>`;
  }

  return `
    <article class="card lane-${escapeHtml(item.lane)} ${isRead ? "is-read" : ""} ${isQuarantine ? "is-quarantined" : ""}">
      <div class="card-header">
        <div class="card-meta-left">
          <span class="entity-badge ${escapeHtml(typeClass)}">${entityPrefix}${escapeHtml(item.entity)}</span>
          <span class="time-text" title="${escapeHtml(item.published_at)}">${escapeHtml(formatRelativeTime(item.published_at))} · ${escapeHtml(item.source_name)}</span>
        </div>
        <div class="card-actions">
          ${hasDiff ? `<button class="btn btn-sm" data-toggle-panel="${escapeHtml(diffPanelId)}">${diffOpen ? "Hide Diff" : `Diff (${item.diff_hunks.length})`}</button>` : ""}
          <button class="score-pill" data-toggle-panel="${escapeHtml(scorePanelId)}" title="Click to inspect deterministic rule breakdown">score ${escapeHtml(item.score)}</button>
          <button class="icon-btn ${isBookmarked ? "active" : ""}" data-bookmark="${escapeHtml(item.id)}" title="Bookmark">${isBookmarked ? "★" : "☆"}</button>
          <button class="icon-btn" data-read="${escapeHtml(item.id)}" title="${isRead ? "Mark unread" : "Mark read"}">${isRead ? "↺" : "✓"}</button>
        </div>
      </div>

      <h3 class="card-title">
        <a href="${safeHref(item.url)}" target="_blank" rel="noopener" data-open-id="${escapeHtml(item.id)}">${escapeHtml(item.title)}</a>
      </h3>
      ${item.summary ? `<p class="card-summary">${escapeHtml(item.summary)}</p>` : ""}

      <div class="tags-row">
        ${tagsHtml}
        ${modelsHtml}
      </div>

      ${isQuarantine && item.quarantine_reason ? `<div class="quarantine-banner">Filtered reason: ${escapeHtml(item.quarantine_reason)}</div>` : ""}
      ${linksRowHtml}

      ${hasDiff ? `<div class="expand-panel ${diffOpen ? "open" : ""}" id="${escapeHtml(diffPanelId)}">${renderDiffHunksHtml(item)}</div>` : ""}
      <div class="expand-panel ${scoreOpen ? "open" : ""}" id="${escapeHtml(scorePanelId)}">${renderScoreBreakdownHtml(item)}</div>
    </article>
  `;
}

function renderFeedList(allItems) {
  const listEl = document.getElementById("feed-list");
  if (!listEl) return;

  const isQ = state.activeTab === "quarantine";
  const basePool = isQ ? state.quarantineItems : allItems;

  // Entity pills reflect current tab before entity filtering
  const tabPool = isQ
    ? state.quarantineItems
    : allItems.filter((it) => {
        const t = TABS.find((x) => x.id === state.activeTab) || TABS[0];
        return t.lanes.includes(it.lane);
      });
  renderEntityPills(tabPool);

  const visible = filterFeedItems(basePool, {
    activeTab: state.activeTab,
    selectedEntity: state.selectedEntity,
    search: state.search,
    hidePaywalled: state.hidePaywalled,
    hidePolicy: state.hidePolicy,
    unreadOnly: state.unreadOnly,
    bookmarkedOnly: state.bookmarkedOnly,
    readSet: state.readSet,
    bookmarkSet: state.bookmarkSet,
  });

  if (!visible.length) {
    listEl.innerHTML = `<div class="empty-state">No items match the current tab & filters.</div>`;
    return;
  }

  const prevTs = state.previousVisitIso ? Date.parse(state.previousVisitIso) : NaN;
  let dividerInserted = false;
  const htmlParts = [];

  for (const item of visible) {
    const itemTs = Date.parse(item.discovered_at || item.published_at || "");
    if (
      !isQ &&
      !dividerInserted &&
      !Number.isNaN(prevTs) &&
      !Number.isNaN(itemTs) &&
      itemTs <= prevTs &&
      htmlParts.length > 0
    ) {
      dividerInserted = true;
      htmlParts.push(
        `<div class="visit-divider">Seen before your last visit (${escapeHtml(formatRelativeTime(state.previousVisitIso))})</div>`
      );
    }
    htmlParts.push(renderCardHtml(item, isQ));
  }

  listEl.innerHTML = htmlParts.join("");
}

function renderToggleStates() {
  document.getElementById("toggle-paywalled")?.classList.toggle("btn-active", state.hidePaywalled);
  document.getElementById("toggle-policy")?.classList.toggle("btn-active", state.hidePolicy);
  document.getElementById("toggle-unread")?.classList.toggle("btn-active", state.unreadOnly);
  document.getElementById("toggle-bookmarks")?.classList.toggle("btn-active", state.bookmarkedOnly);
}

function renderHealthTableRows() {
  const tbody = document.getElementById("health-table-body");
  const countEl = document.getElementById("health-count");
  if (!tbody || !state.healthData) return;

  const q = state.healthSearch.trim().toLowerCase();
  const rows = (state.healthData.sources || []).filter((s) => {
    if (!q) return true;
    return `${s.source_id} ${s.source_name} ${s.entity} ${s.lane} ${s.adapter} ${s.status} ${s.error}`
      .toLowerCase()
      .includes(q);
  });

  if (countEl) countEl.textContent = `${rows.length} sources`;
  tbody.innerHTML = rows
    .map((s) => {
      const dot =
        s.status === "error"
          ? "error"
          : s.status === "warn"
          ? "warn"
          : s.status === "ok" || s.status === "not_modified"
          ? "ok"
          : "";
      const detail =
        s.error ||
        (s.sla_breached
          ? `SLA breached (>${s.sla_hours}h)`
          : s.last_checked_at
          ? formatRelativeTime(s.last_checked_at)
          : "—");
      return `
        <tr>
          <td>${dot ? `<span class="status-dot ${dot}"></span> ` : ""}${escapeHtml(s.status)}</td>
          <td><strong>${escapeHtml(s.entity)}</strong><br><span class="time-text">${escapeHtml(s.source_name)}</span></td>
          <td>${escapeHtml(s.lane)}</td>
          <td><code>${escapeHtml(s.adapter)}</code></td>
          <td>${escapeHtml(s.http_status ?? "—")}</td>
          <td>${s.items_accepted} / ${s.items_quarantined}</td>
          <td>${s.latency_ms ? `${s.latency_ms}ms` : "—"}</td>
          <td class="time-text">${escapeHtml(detail)}</td>
        </tr>
      `;
    })
    .join("");
}

function renderHealthModal() {
  const body = document.getElementById("health-modal-body");
  if (!body) return;
  if (!state.healthData) {
    body.innerHTML = `<p class="help-note">No health.json loaded yet.</p>`;
    return;
  }

  // Only build the modal shell once so typing into #health-search-input NEVER loses focus!
  if (!document.getElementById("health-search-input")) {
    body.innerHTML = `
      <div style="margin-bottom:10px;display:flex;gap:8px;align-items:center;">
        <input class="search-input" id="health-search-input" placeholder="Filter sources by name, entity, status, or error..." value="${escapeHtml(state.healthSearch)}" />
        <span class="time-text" id="health-count"></span>
      </div>
      <table class="health-table">
        <thead>
          <tr>
            <th>Status</th>
            <th>Entity / Source</th>
            <th>Lane</th>
            <th>Adapter</th>
            <th>HTTP</th>
            <th>Acc / Quar</th>
            <th>Latency</th>
            <th>Details</th>
          </tr>
        </thead>
        <tbody id="health-table-body"></tbody>
      </table>
    `;
    document.getElementById("health-search-input")?.addEventListener("input", (e) => {
      state.healthSearch = e.target.value;
      renderHealthTableRows();
    });
  } else {
    document.getElementById("health-search-input").value = state.healthSearch;
  }

  renderHealthTableRows();
}

function renderAll() {
  const combined = getCombinedItems();
  renderMetaBar();
  renderOutageStrip();
  renderCriticalStrip(combined);
  renderTabs(combined);
  renderToggleStates();
  renderFeedList(combined);
}

async function triggerForceCrawl() {
  const cfg = resolveRepoConfig(window.location, window.localStorage);
  if (!cfg.hasGitHubRepo || !cfg.pat) {
    openModal("settings-modal");
    const msg = document.getElementById("settings-msg");
    if (msg) {
      msg.textContent = "To trigger Force Full Crawl from the browser, save your GitHub repo and a fine-grained PAT (Actions: Read & Write) below. It stays strictly in your browser localStorage.";
    }
    return;
  }

  const btn = document.getElementById("btn-force-crawl");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Triggering crawl…";
  }
  try {
    const res = await fetch(
      `https://api.github.com/repos/${encodeURIComponent(cfg.owner)}/${encodeURIComponent(cfg.repo)}/actions/workflows/crawl.yml/dispatches`,
      {
        method: "POST",
        headers: {
          Accept: "application/vnd.github+json",
          Authorization: `Bearer ${cfg.pat}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ ref: "main", inputs: { force_all: "true" } }),
      }
    );
    if (res.status === 204 || res.ok) {
      if (btn) btn.textContent = "Crawl running (~35s)…";
      setTimeout(() => {
        if (btn) {
          btn.disabled = false;
          btn.textContent = "⚡ Force Full Crawl";
        }
        loadAllData();
      }, 35000);
    } else {
      const txt = await res.text();
      alert(`GitHub Actions dispatch failed (HTTP ${res.status}): ${txt.slice(0, 200)}`);
      if (btn) {
        btn.disabled = false;
        btn.textContent = "⚡ Force Full Crawl";
      }
    }
  } catch (err) {
    alert(`Network error dispatching workflow: ${err.message}`);
    if (btn) {
      btn.disabled = false;
      btn.textContent = "⚡ Force Full Crawl";
    }
  }
}

function openModal(id) {
  document.getElementById(id)?.classList.add("open");
}
function closeModal(id) {
  document.getElementById(id)?.classList.remove("open");
}

function bindEvents() {
  document.getElementById("tabs-bar")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tab]");
    if (!btn) return;
    state.activeTab = btn.dataset.tab;
    state.selectedEntity = "";
    renderAll();
  });

  document.getElementById("entity-pills")?.addEventListener("click", (e) => {
    const pill = e.target.closest("[data-entity]");
    if (!pill) return;
    state.selectedEntity = pill.dataset.entity;
    renderFeedList(getCombinedItems());
  });

  document.getElementById("search-input")?.addEventListener("input", (e) => {
    state.search = e.target.value;
    renderFeedList(getCombinedItems());
  });

  document.getElementById("toggle-paywalled")?.addEventListener("click", () => {
    state.hidePaywalled = !state.hidePaywalled;
    persistPrefs();
    renderAll();
  });

  document.getElementById("toggle-policy")?.addEventListener("click", () => {
    state.hidePolicy = !state.hidePolicy;
    persistPrefs();
    renderAll();
  });

  document.getElementById("toggle-unread")?.addEventListener("click", () => {
    state.unreadOnly = !state.unreadOnly;
    renderAll();
  });

  document.getElementById("toggle-bookmarks")?.addEventListener("click", () => {
    state.bookmarkedOnly = !state.bookmarkedOnly;
    renderAll();
  });

  document.getElementById("btn-mark-visit")?.addEventListener("click", () => {
    const nowIso = new Date().toISOString();
    localStorage.setItem(STORAGE_KEYS.LAST_VISIT, nowIso);
    state.previousVisitIso = nowIso;
    renderAll();
  });

  document.getElementById("btn-mark-all-read")?.addEventListener("click", () => {
    for (const it of getCombinedItems()) state.readSet.add(it.id);
    saveJsonStorage(STORAGE_KEYS.READ, Array.from(state.readSet).slice(-2000));
    renderAll();
  });

  document.getElementById("btn-refresh")?.addEventListener("click", () => loadAllData());
  document.getElementById("btn-force-crawl")?.addEventListener("click", () => triggerForceCrawl());

  document.getElementById("btn-theme")?.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(STORAGE_KEYS.THEME, next);
  });

  document.getElementById("btn-health")?.addEventListener("click", () => {
    renderHealthModal();
    openModal("health-modal");
  });

  document.getElementById("btn-settings")?.addEventListener("click", () => {
    const saved = loadJsonStorage(STORAGE_KEYS.SETTINGS, {});
    const cfg = resolveRepoConfig(window.location, window.localStorage);
    document.getElementById("cfg-owner").value = saved.owner || cfg.owner || "";
    document.getElementById("cfg-repo").value = saved.repo || cfg.repo || "";
    document.getElementById("cfg-branch").value = saved.dataBranch || "data";
    document.getElementById("cfg-pat").value = saved.pat || "";
    document.getElementById("cfg-fastlane").checked = saved.fastLaneEnabled !== false;
    openModal("settings-modal");
  });

  document.getElementById("settings-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    saveJsonStorage(STORAGE_KEYS.SETTINGS, {
      owner: document.getElementById("cfg-owner").value.trim(),
      repo: document.getElementById("cfg-repo").value.trim(),
      dataBranch: document.getElementById("cfg-branch").value.trim() || "data",
      pat: document.getElementById("cfg-pat").value.trim(),
      fastLaneEnabled: document.getElementById("cfg-fastlane").checked,
    });
    closeModal("settings-modal");
    loadAllData();
  });

  // Delegated card & modal actions
  document.addEventListener("click", (e) => {
    const closeBtn = e.target.closest("[data-close-modal]");
    if (closeBtn) {
      closeModal(closeBtn.dataset.closeModal);
      return;
    }
    if (e.target.classList.contains("modal-backdrop")) {
      e.target.classList.remove("open");
      return;
    }
    const jumpCrit = e.target.closest('[data-action="jump-critical"]');
    if (jumpCrit) {
      state.activeTab = "critical";
      state.selectedEntity = "";
      renderAll();
      return;
    }
    const togglePanel = e.target.closest("[data-toggle-panel]");
    if (togglePanel) {
      const pid = togglePanel.dataset.togglePanel;
      if (state.openPanels.has(pid)) state.openPanels.delete(pid);
      else state.openPanels.add(pid);
      renderAll();
      return;
    }
    const bm = e.target.closest("[data-bookmark]");
    if (bm) {
      const id = bm.dataset.bookmark;
      if (state.bookmarkSet.has(id)) state.bookmarkSet.delete(id);
      else state.bookmarkSet.add(id);
      saveJsonStorage(STORAGE_KEYS.BOOKMARKS, Array.from(state.bookmarkSet));
      renderFeedList(getCombinedItems());
      return;
    }
    const rd = e.target.closest("[data-read]");
    if (rd) {
      const id = rd.dataset.read;
      if (state.readSet.has(id)) state.readSet.delete(id);
      else state.readSet.add(id);
      saveJsonStorage(STORAGE_KEYS.READ, Array.from(state.readSet).slice(-2000));
      renderFeedList(getCombinedItems());
      return;
    }
    const openLink = e.target.closest("[data-open-id]");
    if (openLink) {
      state.readSet.add(openLink.dataset.openId);
      saveJsonStorage(STORAGE_KEYS.READ, Array.from(state.readSet).slice(-2000));
      openLink.closest(".card")?.classList.add("is-read");
    }
  });

  // Close modals on Escape key
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeModal("health-modal");
      closeModal("settings-modal");
    }
  });

  // Persist current visit timestamp when leaving/hiding tab so next session's "Since Last Visit" is accurate
  const recordVisitExit = () => {
    try {
      localStorage.setItem(STORAGE_KEYS.LAST_VISIT, new Date().toISOString());
    } catch {
      // Ignore storage errors
    }
  };
  window.addEventListener("pagehide", recordVisitExit);
  window.addEventListener("beforeunload", recordVisitExit);
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", () => {
    initPrefs();
    bindEvents();
    loadAllData();
  });
}
