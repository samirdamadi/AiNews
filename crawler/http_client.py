"""Resilient HTTP client with conditional GETs, gzip, retries, size caps, and host throttling."""

from __future__ import annotations

import threading
import time
from urllib.parse import urlparse

import requests

from crawler.models import HttpResponse

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; AiResearcherTracker/1.0; "
    "+https://github.com/AiResearcher; deterministic-feed-crawler)"
)
MAX_RESPONSE_BYTES_DEFAULT = 10 * 1024 * 1024  # 10 MB XML/doc cap per plan


class ResilientHttpClient:
    """Thread-safe HTTP client with ETag + Last-Modified conditional GETs, retries, and host pacing."""

    def __init__(
        self,
        cache: dict[str, dict[str, str]] | None = None,
        timeout: int = 20,
        max_retries: int = 3,
        max_bytes: int = MAX_RESPONSE_BYTES_DEFAULT,
        substack_delay_seconds: float = 1.2,
        github_token: str = "",
        session: requests.Session | None = None,
    ) -> None:
        self.cache: dict[str, dict[str, str]] = cache if cache is not None else {}
        self.timeout = timeout
        self.max_retries = max_retries
        self.max_bytes = max_bytes
        self.substack_delay_seconds = substack_delay_seconds
        self.github_token = github_token
        self._last_host_hit: dict[str, float] = {}
        self._lock = threading.Lock()
        self._injected_session = session
        self._local = threading.local()

    def _get_session(self) -> requests.Session:
        if self._injected_session is not None:
            return self._injected_session
        sess = getattr(self._local, "session", None)
        if sess is None:
            sess = requests.Session()
            self._local.session = sess
        return sess

    def _pace_host(self, url: str, is_substack: bool = False) -> None:
        host = urlparse(url).netloc.lower()
        key = "substack_global" if (is_substack or host.endswith(".substack.com")) else host
        delay = self.substack_delay_seconds if key == "substack_global" else 0.15
        with self._lock:
            last = self._last_host_hit.get(key)
            now = time.monotonic()
            sleep_for = 0.0
            if last is not None and (now - last) < delay:
                sleep_for = delay - (now - last)
                self._last_host_hit[key] = now + sleep_for
            else:
                self._last_host_hit[key] = now
        if sleep_for > 0:
            time.sleep(sleep_for)

    def get(
        self,
        url: str,
        *,
        use_cache: bool = True,
        user_agent: str | None = None,
        extra_headers: dict[str, str] | None = None,
        max_bytes: int | None = None,
        is_substack: bool = False,
        github_auth: bool = False,
        timeout: int | None = None,
    ) -> HttpResponse:
        headers: dict[str, str] = {
            "User-Agent": user_agent or DEFAULT_USER_AGENT,
            "Accept-Encoding": "gzip, deflate",
            "Accept": "application/xml, application/rss+xml, application/atom+xml, application/json, text/markdown, text/plain, text/html;q=0.9, */*;q=0.8",
        }
        if github_auth:
            headers["Accept"] = "application/vnd.github+json"
            headers["X-GitHub-Api-Version"] = "2022-11-28"
            if self.github_token:
                headers["Authorization"] = f"Bearer {self.github_token}"
        if extra_headers:
            headers.update(extra_headers)

        with self._lock:
            cached = dict(self.cache.get(url, {})) if use_cache else {}
        if cached.get("etag"):
            headers["If-None-Match"] = cached["etag"]
        if cached.get("last_modified"):
            headers["If-Modified-Since"] = cached["last_modified"]

        limit = max_bytes if max_bytes is not None else self.max_bytes
        req_timeout = timeout or self.timeout
        last_error = ""
        start_total = time.monotonic()

        for attempt in range(1, self.max_retries + 1):
            self._pace_host(url, is_substack=is_substack)
            t0 = time.monotonic()
            try:
                resp = self._get_session().get(
                    url,
                    headers=headers,
                    timeout=req_timeout,
                    allow_redirects=True,
                    stream=True,
                )
            except requests.RequestException as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                return HttpResponse(
                    url=url,
                    final_url=url,
                    status_code=0,
                    latency_ms=int((time.monotonic() - start_total) * 1000),
                    error=last_error,
                )

            latency_ms = int((time.monotonic() - t0) * 1000)
            status = resp.status_code

            if status == 304:
                resp.close()
                return HttpResponse(
                    url=url,
                    final_url=str(resp.url or url),
                    status_code=304,
                    headers=dict(resp.headers),
                    etag=resp.headers.get("ETag", cached.get("etag", "")),
                    last_modified=resp.headers.get("Last-Modified", cached.get("last_modified", "")),
                    not_modified=True,
                    latency_ms=latency_ms,
                )

            # Retry on transient server/rate-limit errors
            if status in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                retry_after = resp.headers.get("Retry-After", "")
                resp.close()
                wait_s = min(2 ** attempt, 10)
                if retry_after.isdigit():
                    wait_s = min(int(retry_after), 15)
                last_error = f"HTTP {status}"
                time.sleep(wait_s)
                continue

            chunks: list[bytes] = []
            total_read = 0
            truncated = False
            stream_exc: requests.RequestException | None = None
            try:
                for chunk in resp.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    remaining = limit - total_read
                    if remaining <= 0:
                        truncated = True
                        break
                    if len(chunk) > remaining:
                        chunks.append(chunk[:remaining])
                        total_read += remaining
                        truncated = True
                        break
                    chunks.append(chunk)
                    total_read += len(chunk)
            except requests.RequestException as exc:
                stream_exc = exc
            finally:
                resp.close()

            if stream_exc is not None:
                last_error = f"{type(stream_exc).__name__}: {stream_exc}"
                if attempt < self.max_retries:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                return HttpResponse(
                    url=url,
                    final_url=str(resp.url or url),
                    status_code=0,
                    latency_ms=int((time.monotonic() - start_total) * 1000),
                    error=last_error,
                )

            raw_bytes = b"".join(chunks)
            ctype_hdr = (resp.headers.get("Content-Type") or "").lower()
            # Python `requests` defaults `text/*` without explicit charset= to ISO-8859-1,
            # which corrupts UTF-8 characters like `1.25×` and CJK text in Markdown/RSS feeds.
            if "charset=" in ctype_hdr and resp.encoding:
                encoding = resp.encoding
            else:
                encoding = "utf-8"
            try:
                text = raw_bytes.decode(encoding, errors="replace")
            except LookupError:
                text = raw_bytes.decode("utf-8", errors="replace")

            etag = resp.headers.get("ETag", "")
            last_modified = resp.headers.get("Last-Modified", "")
            if status == 200 and not truncated and use_cache and (etag or last_modified):
                with self._lock:
                    self.cache[url] = {
                        "etag": etag,
                        "last_modified": last_modified,
                    }

            err = ""
            if status >= 400:
                err = f"HTTP {status}"
            elif truncated:
                err = f"Response truncated at {limit} bytes"

            return HttpResponse(
                url=url,
                final_url=str(resp.url or url),
                status_code=status,
                content=raw_bytes,
                text=text,
                headers=dict(resp.headers),
                etag=etag,
                last_modified=last_modified,
                not_modified=False,
                latency_ms=latency_ms,
                error=err,
            )

        return HttpResponse(
            url=url,
            final_url=url,
            status_code=0,
            latency_ms=int((time.monotonic() - start_total) * 1000),
            error=last_error or "Unknown HTTP error",
        )
