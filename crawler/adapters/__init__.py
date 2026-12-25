"""Pluggable source adapter framework and registry.

Adding a new bespoke source (person or organization with a custom website/API)
only requires creating an adapter subclass decorated with @register_adapter("name")
and importing it below.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

from crawler.doc_diff import SemanticDocDiffer
from crawler.http_client import ResilientHttpClient
from crawler.models import FeedItem, SourceConfig
from crawler.state import StateStore


@dataclass
class AdapterContext:
    http: ResilientHttpClient
    state: StateStore
    rules: dict[str, Any]
    doc_differ: SemanticDocDiffer
    now_iso: str
    is_bootstrap: bool = False
    dry_run: bool = False


@dataclass
class AdapterResult:
    items: list[FeedItem] = field(default_factory=list)
    http_status: int | None = None
    not_modified: bool = False
    latency_ms: int = 0
    error: str = ""
    target_statuses: list[dict[str, Any]] = field(default_factory=list)
    is_diff_source: bool = False


class BaseAdapter(ABC):
    name: str = ""

    @abstractmethod
    def fetch(self, source: SourceConfig, ctx: AdapterContext) -> AdapterResult:
        """Fetch and parse raw FeedItems for a configured source."""


ADAPTER_REGISTRY: dict[str, type[BaseAdapter]] = {}


def register_adapter(name: str) -> Callable[[type[BaseAdapter]], type[BaseAdapter]]:
    def decorator(cls: type[BaseAdapter]) -> type[BaseAdapter]:
        cls.name = name
        ADAPTER_REGISTRY[name] = cls
        return cls

    return decorator


def get_adapter(name: str) -> BaseAdapter:
    cls = ADAPTER_REGISTRY.get(name)
    if cls is None:
        raise KeyError(f"Unknown adapter {name!r}. Registered: {sorted(ADAPTER_REGISTRY)}")
    return cls()


def list_adapters() -> list[str]:
    return sorted(ADAPTER_REGISTRY.keys())


# Import built-in adapters so they self-register
from crawler.adapters import (  # noqa: E402, F401
    doc_diff_adapter,
    github_adapter,
    hn_algolia,
    html_changelog,
    huggingface,
    llms_index,
    pricing_oracles,
    rss,
    sitemap,
)
