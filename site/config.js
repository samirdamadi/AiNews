/**
 * Runtime configuration & GitHub Pages repo auto-detection.
 * Works out-of-the-box on https://{owner}.github.io/{repo}/, custom domains,
 * or local static servers (falling back cleanly to ./data/).
 */
export function resolveRepoConfig(locationObj = globalThis.location, storage = globalThis.localStorage) {
  let saved = {};
  try {
    const raw = storage?.getItem("ai_tracker_settings");
    if (raw) saved = JSON.parse(raw);
  } catch {
    saved = {};
  }

  let owner = (saved.owner || "").trim();
  let repo = (saved.repo || "").trim();
  const dataBranch = (saved.dataBranch || "data").trim();
  const pat = (saved.pat || "").trim();

  if ((!owner || !repo) && locationObj) {
    const host = (locationObj.hostname || "").toLowerCase();
    const pathParts = (locationObj.pathname || "/").split("/").filter(Boolean);
    if (host.endsWith(".github.io")) {
      owner = owner || host.replace(/\.github\.io$/, "");
      const firstSeg = pathParts[0] && !/\.html?$/i.test(pathParts[0]) ? pathParts[0] : "";
      repo = repo || firstSeg || `${owner}.github.io`;
    }
  }

  return {
    owner,
    repo,
    dataBranch,
    pat,
    hasGitHubRepo: Boolean(owner && repo),
    fastLaneEnabled: saved.fastLaneEnabled !== false,
  };
}

export function buildDataUrls(cfg, sha = "") {
  if (cfg.hasGitHubRepo) {
    const branch = cfg.dataBranch || "data";
    const ref = sha || branch;
    const encOwner = encodeURIComponent(cfg.owner);
    const encRepo = encodeURIComponent(cfg.repo);
    const base = `https://raw.githubusercontent.com/${encOwner}/${encRepo}/${encodeURIComponent(ref)}`;
    // RSS subscriptions MUST always point to the moving branch ref, never a frozen commit SHA!
    const liveBranchBase = `https://raw.githubusercontent.com/${encOwner}/${encRepo}/${encodeURIComponent(branch)}`;
    return {
      base,
      feed: `${base}/feed.json`,
      diffs: `${base}/diffs.json`,
      quarantine: `${base}/quarantine.json`,
      health: `${base}/health.json`,
      status: `${base}/status.json`,
      rssAll: `${liveBranchBase}/feed.xml`,
      rssCritical: `${liveBranchBase}/critical.xml`,
    };
  }
  return {
    base: "./data",
    feed: "./data/feed.json",
    diffs: "./data/diffs.json",
    quarantine: "./data/quarantine.json",
    health: "./data/health.json",
    status: "./data/status.json",
    rssAll: "./data/feed.xml",
    rssCritical: "./data/critical.xml",
  };
}
