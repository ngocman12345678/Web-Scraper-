"""Pydantic data models for scraper configuration, jobs, templates, and API DTOs."""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator

ScrapeMode = Literal["static", "dynamic", "auto"]
JobStatus = Literal["pending", "running", "completed", "failed", "cancelled"]
ExportFormat = Literal["json", "csv", "xlsx"]


class FieldRule(BaseModel):
    """Extraction rule for a single output field."""

    name: str = Field(..., min_length=1, description="Output field name")
    selector: str = Field(
        default="",
        description="CSS selector relative to item container (empty targets container itself)",
    )
    attr: str | None = Field(
        default=None,
        description="None or 'text' -> text, 'html' -> inner HTML, else HTML attribute",
    )
    multiple: bool = Field(default=False, description="Extract all matching elements as a list")
    regex: str | None = Field(default=None, description="Optional regex to post-process extracted value")
    default: str | None = Field(default=None, description="Fallback value if element or regex not matched")
    resolve_url: bool = Field(
        default=True,
        description="Resolve relative URLs for href/src/data-src/action attributes",
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field name must not be empty")
        return stripped


class PaginationConfig(BaseModel):
    """Pagination settings across multiple pages."""

    next_selector: str | None = Field(
        default=None,
        description="CSS selector for the 'next page' anchor element",
    )
    max_pages: int = Field(default=1, ge=1, le=100)
    delay_ms: int = Field(default=500, ge=0, le=30000)


class DynamicOptions(BaseModel):
    """Browser rendering options for Playwright dynamic scraping."""

    wait_for_selector: str | None = Field(
        default=None,
        description="CSS selector to wait for before extracting HTML",
    )
    wait_until: Literal["load", "domcontentloaded", "networkidle"] = "networkidle"
    extra_wait_ms: int = Field(default=500, ge=0, le=30000)
    scroll_to_bottom: bool = False
    scroll_steps: int = Field(default=3, ge=1, le=20)


def _validate_http_url(value: str) -> str:
    stripped = value.strip()
    parsed = urlparse(stripped)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be a valid http:// or https:// URL")
    return stripped


class ScrapeConfig(BaseModel):
    """Complete configuration for a scraping run."""

    url: str = Field(..., min_length=1)
    mode: ScrapeMode = "auto"
    item_selector: str | None = Field(
        default=None,
        description="CSS selector for repeated item containers; None scrapes page as a single item",
    )
    fields: list[FieldRule] = Field(
        default_factory=list,
        description="Extraction rules; when empty, runs Default Auto-Discovery (images, product links, API/JSON)",
    )
    pagination: PaginationConfig = Field(default_factory=PaginationConfig)
    dynamic: DynamicOptions = Field(default_factory=DynamicOptions)
    headers: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    respect_robots: bool = True

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        return _validate_http_url(v)


class JobLogEntry(BaseModel):
    """Single structured log entry recorded during job execution."""

    timestamp: str
    level: str
    message: str


class JobCreate(BaseModel):
    """Request payload for creating and launching a scrape job."""

    name: str = Field(default="", max_length=200)
    config: ScrapeConfig

    @model_validator(mode="after")
    def default_job_name(self) -> JobCreate:
        stripped = self.name.strip()
        if not stripped:
            netloc = urlparse(self.config.url).netloc or "website"
            self.name = f"Auto Scrape - {netloc}"
        else:
            self.name = stripped
        return self


class JobSummary(BaseModel):
    """Summary representation of a scrape job."""

    id: str
    name: str
    url: str
    mode: ScrapeMode
    status: JobStatus
    items_count: int = 0
    pages_crawled: int = 0
    error_message: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None


class JobDetail(JobSummary):
    """Detailed job representation including config and execution logs."""

    config: ScrapeConfig
    logs: list[JobLogEntry] = Field(default_factory=list)


class TemplateCreate(BaseModel):
    """Request payload for saving a reusable scraper template."""

    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    config: ScrapeConfig

    @field_validator("name")
    @classmethod
    def validate_template_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Template name must not be empty")
        return stripped


class TemplateRecord(BaseModel):
    """Stored scraper configuration template."""

    id: str
    name: str
    description: str = ""
    config: ScrapeConfig
    created_at: str


class PreviewRequest(BaseModel):
    """Request payload for single-page live preview."""

    config: ScrapeConfig
    limit: int = Field(default=5, ge=1, le=100)


class FollowLinkRequest(BaseModel):
    """Request payload for creating a follow-up scrape job from a discovered link."""

    url: str = Field(..., min_length=1)
    title: str = ""
    parent_job_id: str | None = None
    mode: ScrapeMode | None = None
    respect_robots: bool | None = None
    inherit_fields: bool = False

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        return _validate_http_url(v)


class PreviewResponse(BaseModel):
    """Response payload for single-page live preview."""

    mode_used: str
    total_found: int
    items: list[dict[str, Any]]
    next_page_url: str | None = None
    final_url: str = ""
    html: str = ""
    html_truncated: bool = False
    elapsed_ms: int
    logs: list[JobLogEntry] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Multi-Genre Discovery, Intersection & Local Multi-Tag Filtering Models
# ---------------------------------------------------------------------------


class GenreItem(BaseModel):
    """Single discovered or user-provided genre/category link."""

    name: str = Field(..., min_length=1, max_length=120)
    url: str = Field(..., min_length=1)

    @field_validator("url")
    @classmethod
    def validate_genre_url(cls, v: str) -> str:
        return _validate_http_url(v)


class GenreDiscoverRequest(BaseModel):
    """Request payload to auto-discover genre/category links from a site URL."""

    url: str = Field(..., min_length=1)
    mode: ScrapeMode = "auto"
    respect_robots: bool = True
    headers: dict[str, str] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def validate_discover_url(cls, v: str) -> str:
        return _validate_http_url(v)


class GenreDiscoverResponse(BaseModel):
    """Response payload containing discovered genre links."""

    url: str
    mode_used: str
    genres: list[GenreItem]
    elapsed_ms: int


class GenreCrawlStat(BaseModel):
    """Per-genre crawl summary during multi-genre intersection."""

    name: str
    url: str
    role: Literal["include", "exclude"] = "include"
    pages_crawled: int = 0
    items_found: int = 0


class GenreIntersectRequest(BaseModel):
    """Request payload to crawl multiple genres and intersect matching stories/items."""

    genres: list[GenreItem] = Field(..., min_length=1, max_length=12)
    exclude_genres: list[GenreItem] = Field(default_factory=list, max_length=12)
    match_mode: Literal["all", "any"] = "all"
    max_pages_per_genre: int = Field(default=2, ge=1, le=20)
    mode: ScrapeMode = "auto"
    respect_robots: bool = True
    keyword: str = ""
    save_as_job: bool = True
    headers: dict[str, str] = Field(default_factory=dict)


class GenreIntersectResponse(BaseModel):
    """Response payload for multi-genre intersection search."""

    match_mode: Literal["all", "any"]
    mode_used: str
    total_matched: int
    items: list[dict[str, Any]]
    stats: list[GenreCrawlStat]
    job_id: str | None = None
    elapsed_ms: int


class TagStat(BaseModel):
    """Aggregated tag/genre count in local saved library."""

    name: str
    count: int


class LibraryTagsResponse(BaseModel):
    """Available tags/genres extracted from stored job items."""

    total_items: int
    tags: list[TagStat]


class LibraryFilterRequest(BaseModel):
    """Request payload for filtering stored items by multiple tags/genres."""

    job_id: str | None = None
    include_tags: list[str] = Field(default_factory=list)
    exclude_tags: list[str] = Field(default_factory=list)
    match_mode: Literal["all", "any"] = "all"
    keyword: str = ""
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=24, ge=1, le=1000)


class LibraryFilterResponse(BaseModel):
    """Response payload for local multi-tag filtering."""

    total: int
    offset: int = 0
    limit: int = 24
    items: list[dict[str, Any]]
