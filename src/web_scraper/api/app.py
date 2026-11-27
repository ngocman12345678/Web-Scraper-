"""FastAPI REST API and static Web Dashboard server."""

from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from OAT.lab import OAT_SCENARIOS, run_all_oat_scenarios, run_oat_scenario
from web_scraper.core.engine import ScrapeEngine
from web_scraper.core.genres import (
    MultiGenreEngine,
    aggregate_library_tags,
    filter_library_items,
)
from web_scraper.core.runner import JobManager
from web_scraper.exporters.exporter import export_items
from web_scraper.models import (
    ExportFormat,
    FollowLinkRequest,
    GenreDiscoverRequest,
    GenreDiscoverResponse,
    GenreIntersectRequest,
    GenreIntersectResponse,
    JobCreate,
    JobDetail,
    JobStatus,
    JobSummary,
    LibraryFilterRequest,
    LibraryFilterResponse,
    LibraryTagsResponse,
    PreviewRequest,
    PreviewResponse,
    ScrapeConfig,
    TemplateCreate,
    TemplateRecord,
)
from web_scraper.storage.db import ScraperDB

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def _default_db_path() -> Path:
    env_path = os.environ.get("SCRAPER_DB_PATH")
    if env_path:
        return Path(env_path)
    return Path.cwd() / "data" / "scraper.db"


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_").lower()
    return slug[:40] or "export"


def create_app(db_path: Path | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_db_path = db_path or _default_db_path()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = ScraperDB(resolved_db_path)
        db.seed_default_templates()
        manager = JobManager(db=db, max_concurrent=3)
        app.state.db = db
        app.state.manager = manager
        try:
            yield
        finally:
            await manager.shutdown()
            db.close()

    app = FastAPI(
        title="Web Scraper Studio",
        version="0.1.0",
        description="General-purpose web scraping REST API & Dashboard",
        lifespan=lifespan,
    )

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/stats")
    async def stats(request: Request) -> dict[str, int]:
        db: ScraperDB = request.app.state.db
        return db.get_stats()

    @app.post("/api/preview", response_model=PreviewResponse)
    async def preview(payload: PreviewRequest) -> PreviewResponse:
        engine = ScrapeEngine()
        try:
            return await engine.preview(payload.config, limit=payload.limit)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/jobs", response_model=list[JobSummary])
    async def list_jobs(
        request: Request,
        status: JobStatus | None = Query(default=None),
    ) -> list[JobSummary]:
        db: ScraperDB = request.app.state.db
        return db.list_jobs(status=status)

    @app.post("/api/jobs", response_model=JobDetail, status_code=201)
    async def create_job(request: Request, payload: JobCreate) -> JobDetail:
        db: ScraperDB = request.app.state.db
        manager: JobManager = request.app.state.manager
        job = db.create_job(name=payload.name, config=payload.config)
        manager.submit_job(job.id)
        return job

    @app.post("/api/jobs/follow", response_model=JobDetail, status_code=201)
    async def follow_link_job(request: Request, payload: FollowLinkRequest) -> JobDetail:
        db: ScraperDB = request.app.state.db
        manager: JobManager = request.app.state.manager

        parent = db.get_job(payload.parent_job_id) if payload.parent_job_id else None
        if parent is not None:
            parent_cfg = parent.config
            config = ScrapeConfig(
                url=payload.url,
                mode=payload.mode if payload.mode is not None else parent_cfg.mode,
                item_selector=parent_cfg.item_selector if payload.inherit_fields else None,
                fields=list(parent_cfg.fields) if payload.inherit_fields else [],
                dynamic=parent_cfg.dynamic.model_copy(deep=True),
                headers=dict(parent_cfg.headers),
                timeout_seconds=parent_cfg.timeout_seconds,
                max_retries=parent_cfg.max_retries,
                respect_robots=(
                    payload.respect_robots
                    if payload.respect_robots is not None
                    else parent_cfg.respect_robots
                ),
            )
        else:
            config = ScrapeConfig(
                url=payload.url,
                mode=payload.mode if payload.mode is not None else "auto",
                item_selector=None,
                fields=[],
                respect_robots=(
                    payload.respect_robots if payload.respect_robots is not None else True
                ),
            )

        clean_title = " ".join(payload.title.split())
        if clean_title:
            job_name = f"Cào tiếp: {clean_title[:80]}"
        else:
            parsed = urlparse(payload.url)
            job_name = f"Cào tiếp: {parsed.netloc}{parsed.path[:40]}"

        job = db.create_job(name=job_name, config=config)
        manager.submit_job(job.id)
        return job

    @app.get("/api/jobs/{job_id}", response_model=JobDetail)
    async def get_job(request: Request, job_id: str) -> JobDetail:
        db: ScraperDB = request.app.state.db
        job = db.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.get("/api/jobs/{job_id}/items")
    async def get_job_items(
        request: Request,
        job_id: str,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=500),
        search: str = Query(default=""),
    ) -> JSONResponse:
        db: ScraperDB = request.app.state.db
        if db.get_job(job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        total, items = db.get_job_items(job_id, offset=offset, limit=limit, search=search)
        return JSONResponse({"total": total, "items": items})

    @app.post("/api/jobs/{job_id}/rerun", response_model=JobDetail, status_code=201)
    async def rerun_job(request: Request, job_id: str) -> JobDetail:
        db: ScraperDB = request.app.state.db
        manager: JobManager = request.app.state.manager
        existing = db.get_job(job_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="Job not found")
        new_job = db.create_job(name=existing.name, config=existing.config)
        manager.submit_job(new_job.id)
        return new_job

    @app.post("/api/jobs/{job_id}/cancel")
    async def cancel_job(request: Request, job_id: str) -> dict[str, object]:
        db: ScraperDB = request.app.state.db
        manager: JobManager = request.app.state.manager
        if db.get_job(job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        cancelled = manager.cancel_job(job_id)
        return {"cancelled": cancelled, "job_id": job_id}

    @app.delete("/api/jobs/{job_id}")
    async def delete_job(request: Request, job_id: str) -> dict[str, object]:
        db: ScraperDB = request.app.state.db
        manager: JobManager = request.app.state.manager
        if db.get_job(job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        manager.cancel_job(job_id)
        deleted = db.delete_job(job_id)
        return {"deleted": deleted, "job_id": job_id}

    @app.get("/api/jobs/{job_id}/export")
    async def export_job(
        request: Request,
        job_id: str,
        format: ExportFormat = Query(default="csv"),
    ) -> Response:
        db: ScraperDB = request.app.state.db
        job = db.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        items = db.get_all_job_items(job_id)
        content, media_type, ext = export_items(items, format)
        filename = f"{_slugify(job.name)}_{job.id[:8]}.{ext}"
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/templates", response_model=list[TemplateRecord])
    async def list_templates(request: Request) -> list[TemplateRecord]:
        db: ScraperDB = request.app.state.db
        return db.list_templates()

    @app.post("/api/templates", response_model=TemplateRecord, status_code=201)
    async def create_template(
        request: Request, payload: TemplateCreate
    ) -> TemplateRecord:
        db: ScraperDB = request.app.state.db
        return db.create_template(
            name=payload.name,
            description=payload.description,
            config=payload.config,
        )

    @app.delete("/api/templates/{template_id}")
    async def delete_template(request: Request, template_id: str) -> dict[str, object]:
        db: ScraperDB = request.app.state.db
        deleted = db.delete_template(template_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Template not found")
        return {"deleted": True, "template_id": template_id}

    # ------------------------------------------------------------------
    # Multi-Genre Discovery, Intersection & Local Multi-Tag Library API
    # ------------------------------------------------------------------
    @app.post("/api/genres/discover", response_model=GenreDiscoverResponse)
    async def discover_genres(payload: GenreDiscoverRequest) -> GenreDiscoverResponse:
        engine = MultiGenreEngine()
        try:
            return await engine.discover(payload)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/genres/intersect", response_model=GenreIntersectResponse)
    async def intersect_genres(
        request: Request, payload: GenreIntersectRequest
    ) -> GenreIntersectResponse:
        db: ScraperDB = request.app.state.db
        engine = MultiGenreEngine()
        try:
            res = await engine.intersect(payload)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if payload.save_as_job:
            inc_names = " + ".join(g.name for g in payload.genres[:4])
            if len(payload.genres) > 4:
                inc_names += f" (+{len(payload.genres) - 4})"
            op_label = "AND" if payload.match_mode == "all" else "OR"
            job_name = f"Lọc thể loại [{op_label}]: {inc_names}"[:180]
            total_pages = sum(s.pages_crawled for s in res.stats)
            log_lines = [
                f"Multi-genre ({op_label}): {', '.join(g.name for g in payload.genres)}",
                *(
                    [f"Excluded (NOT): {', '.join(g.name for g in payload.exclude_genres)}"]
                    if payload.exclude_genres
                    else []
                ),
                *[
                    f"[{s.role.upper()}] {s.name}: {s.items_found} truyện ({s.pages_crawled} trang)"
                    for s in res.stats
                ],
                f"Matched {res.total_matched} truyện in {res.elapsed_ms}ms",
            ]
            cfg = ScrapeConfig(
                url=payload.genres[0].url,
                mode=payload.mode,
                respect_robots=payload.respect_robots,
                headers=payload.headers,
            )
            saved_job = db.create_completed_job(
                name=job_name,
                config=cfg,
                items=res.items,
                pages_crawled=total_pages,
                mode_used=res.mode_used,
                log_messages=log_lines,
            )
            res.job_id = saved_job.id

        return res

    @app.get("/api/library/tags", response_model=LibraryTagsResponse)
    async def get_library_tags(
        request: Request,
        job_id: str | None = Query(default=None),
    ) -> LibraryTagsResponse:
        db: ScraperDB = request.app.state.db
        if job_id and db.get_job(job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        items = db.get_library_items(job_id=job_id)
        tags = aggregate_library_tags(items)
        return LibraryTagsResponse(total_items=len(items), tags=tags)

    @app.post("/api/library/filter", response_model=LibraryFilterResponse)
    async def filter_library(
        request: Request,
        payload: LibraryFilterRequest,
    ) -> LibraryFilterResponse:
        db: ScraperDB = request.app.state.db
        if payload.job_id and db.get_job(payload.job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        items = db.get_library_items(job_id=payload.job_id)
        matched = filter_library_items(
            items,
            include_tags=payload.include_tags,
            exclude_tags=payload.exclude_tags,
            match_mode=payload.match_mode,
            keyword=payload.keyword,
        )
        return LibraryFilterResponse(
            total=len(matched),
            offset=payload.offset,
            limit=payload.limit,
            items=matched[payload.offset : payload.offset + payload.limit],
        )

    # ------------------------------------------------------------------
    # OWASP OAT Interactive Before / After Defense Lab
    # ------------------------------------------------------------------
    @app.get("/api/oat/scenarios")
    async def list_oat_scenarios() -> dict[str, object]:
        return {"scenarios": OAT_SCENARIOS}

    @app.post("/api/oat/test")
    async def run_oat_lab_test(payload: dict[str, str]) -> dict[str, object]:
        scenario_id = str(payload.get("scenario_id") or "all").strip()
        if scenario_id == "all":
            results = await run_all_oat_scenarios()
            return {"results": results}
        try:
            result = await run_oat_scenario(scenario_id)
            return {"results": [result]}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app
