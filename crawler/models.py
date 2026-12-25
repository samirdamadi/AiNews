"""Core data models for the deterministic AI news & API-change tracker."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


VALID_LANES = (
    "critical",
    "models_labs",
    "agents_infra",
    "voices",
    "community",
    "papers",
    "status",
)

VALID_ENTITY_TYPES = (
    "organization",
    "person",
    "collective",
    "community",
    "oracle",
)


@dataclass
class DocTarget:
    key: str
    label: str
    url: str
    format: str = "markdown"  # "markdown" or "html"
    extract_changelog_entries: bool = False
    changelog_lane: str = "models_labs"
    max_changelog_entries: int = 8
    year_aware_headings: bool = False


@dataclass
class SourceConfig:
    id: str
    name: str
    entity: str
    entity_type: str
    lane: str
    adapter: str
    enabled: bool = True
    tier: str = ""
    url: str = ""
    targets: list[DocTarget] = field(default_factory=list)
    interval_minutes: int = 30
    sla_hours: int | None = None
    tags: list[str] = field(default_factory=list)
    filter: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "entity": self.entity,
            "entity_type": self.entity_type,
            "tier": self.tier,
            "lane": self.lane,
            "adapter": self.adapter,
            "enabled": self.enabled,
            "url": self.url or (self.targets[0].url if self.targets else ""),
            "interval_minutes": self.interval_minutes,
            "sla_hours": self.sla_hours,
            "tags": list(self.tags),
        }


@dataclass
class RuleHit:
    rule: str
    delta: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DiffHunk:
    section: str
    anchor: str
    unified_diff: str
    triggers: list[str] = field(default_factory=list)
    added_lines: list[str] = field(default_factory=list)
    removed_lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CorroborationLink:
    source_id: str
    source_name: str
    entity: str
    title: str
    url: str
    lane: str
    kind: str = "corroboration"  # "corroboration" | "analysis"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FeedItem:
    id: str
    title: str
    url: str
    canonical_url: str
    source_id: str
    source_name: str
    entity: str
    entity_type: str
    lane: str
    published_at: str  # ISO-8601 UTC
    discovered_at: str  # ISO-8601 UTC
    summary: str = ""
    body_text: str = ""
    tier: str = ""
    original_lane: str = ""
    tags: list[str] = field(default_factory=list)
    model_ids: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    score: int = 0
    score_breakdown: list[RuleHit] = field(default_factory=list)
    diff_hunks: list[DiffHunk] = field(default_factory=list)
    corroborations: list[CorroborationLink] = field(default_factory=list)
    analysis_links: list[CorroborationLink] = field(default_factory=list)
    is_paywalled: bool = False
    is_audio_stub: bool = False
    quarantined: bool = False
    quarantine_reason: str = ""
    raw_metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.original_lane:
            self.original_lane = self.lane

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize item for feed.json / quarantine.json (excludes huge raw body_text)."""
        return {
            "id": self.id,
            "title": self.title,
            "url": self.url,
            "canonical_url": self.canonical_url,
            "source_id": self.source_id,
            "source_name": self.source_name,
            "entity": self.entity,
            "entity_type": self.entity_type,
            "tier": self.tier,
            "lane": self.lane,
            "original_lane": self.original_lane,
            "published_at": self.published_at,
            "discovered_at": self.discovered_at,
            "summary": self.summary,
            "tags": sorted(set(self.tags)),
            "model_ids": sorted(set(self.model_ids)),
            "categories": list(self.categories),
            "score": self.score,
            "score_breakdown": [h.to_dict() for h in self.score_breakdown],
            "diff_hunks": [d.to_dict() for d in self.diff_hunks],
            "corroborations": [c.to_dict() for c in self.corroborations],
            "analysis_links": [a.to_dict() for a in self.analysis_links],
            "is_paywalled": self.is_paywalled,
            "quarantined": self.quarantined,
            "quarantine_reason": self.quarantine_reason,
            "metadata": self.raw_metadata,
        }

    @classmethod
    def from_public_dict(cls, data: dict[str, Any]) -> "FeedItem":
        return cls(
            id=data["id"],
            title=data["title"],
            url=data["url"],
            canonical_url=data.get("canonical_url", data["url"]),
            source_id=data["source_id"],
            source_name=data.get("source_name", data["source_id"]),
            entity=data.get("entity", ""),
            entity_type=data.get("entity_type", "organization"),
            tier=data.get("tier", ""),
            lane=data["lane"],
            original_lane=data.get("original_lane", data["lane"]),
            published_at=data["published_at"],
            discovered_at=data.get("discovered_at", data["published_at"]),
            summary=data.get("summary", ""),
            tags=list(data.get("tags", [])),
            model_ids=list(data.get("model_ids", [])),
            categories=list(data.get("categories", [])),
            score=int(data.get("score", 0)),
            score_breakdown=[
                RuleHit(**h) for h in data.get("score_breakdown", [])
            ],
            diff_hunks=[
                DiffHunk(**d) for d in data.get("diff_hunks", [])
            ],
            corroborations=[
                CorroborationLink(**c) for c in data.get("corroborations", [])
            ],
            analysis_links=[
                CorroborationLink(**a) for a in data.get("analysis_links", [])
            ],
            is_paywalled=bool(data.get("is_paywalled", False)),
            quarantined=bool(data.get("quarantined", False)),
            quarantine_reason=data.get("quarantine_reason", ""),
            raw_metadata=dict(data.get("metadata", {})),
        )


@dataclass
class HealthEntry:
    source_id: str
    source_name: str
    entity: str
    entity_type: str
    lane: str
    adapter: str
    enabled: bool
    status: str = "ok"  # ok | not_modified | warn | error | skipped
    http_status: int | None = None
    items_fetched: int = 0
    items_accepted: int = 0
    items_quarantined: int = 0
    latency_ms: int = 0
    last_checked_at: str = ""
    last_success_at: str = ""
    last_item_at: str = ""
    sla_hours: int | None = None
    sla_breached: bool = False
    error: str = ""
    target_statuses: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HttpResponse:
    url: str
    final_url: str
    status_code: int
    content: bytes = b""
    text: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    etag: str = ""
    last_modified: str = ""
    not_modified: bool = False
    latency_ms: int = 0
    error: str = ""
