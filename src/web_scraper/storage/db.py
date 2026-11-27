"""SQLite persistence for scrape jobs, extracted items, and reusable templates."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from web_scraper.models import (
    FieldRule,
    JobDetail,
    JobLogEntry,
    JobStatus,
    JobSummary,
    PaginationConfig,
    ScrapeConfig,
    TemplateRecord,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ScraperDB:
    """Thread-safe SQLite repository for jobs, scraped items, and templates."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS templates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                config_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                url TEXT NOT NULL,
                mode TEXT NOT NULL,
                config_json TEXT NOT NULL,
                status TEXT NOT NULL,
                items_count INTEGER NOT NULL DEFAULT 0,
                pages_crawled INTEGER NOT NULL DEFAULT 0,
                error_message TEXT,
                logs_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                started_at TEXT,
                finished_at TEXT
            );

            CREATE TABLE IF NOT EXISTS job_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                page_number INTEGER NOT NULL DEFAULT 1,
                data_json TEXT NOT NULL,
                scraped_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_job_items_job_id ON job_items(job_id);
            """
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Templates
    # ------------------------------------------------------------------
    def seed_default_templates(self) -> None:
        """Insert built-in legal sandbox templates if templates table is empty."""
        with self._lock:
            count = self._conn.execute("SELECT COUNT(*) FROM templates").fetchone()[0]
        if count > 0:
            return

        defaults = [
            (
                "Quotes to Scrape (Static + Pagination)",
                "Trang mẫu trích dẫn nổi tiếng — phù hợp test Static HTML & phân trang.",
                ScrapeConfig(
                    url="https://quotes.toscrape.com/",
                    mode="static",
                    item_selector=".quote",
                    fields=[
                        FieldRule(name="text", selector=".text"),
                        FieldRule(name="author", selector=".author"),
                        FieldRule(name="tags", selector=".tags .tag", multiple=True),
                    ],
                    pagination=PaginationConfig(next_selector="li.next a", max_pages=3, delay_ms=400),
                ),
            ),
            (
                "Books to Scrape (Catalog)",
                "Trang mẫu danh mục sách — test lấy thuộc tính title, href, src và giá.",
                ScrapeConfig(
                    url="https://books.toscrape.com/",
                    mode="static",
                    item_selector="article.product_pod",
                    fields=[
                        FieldRule(name="title", selector="h3 a", attr="title"),
                        FieldRule(name="price", selector=".price_color"),
                        FieldRule(name="availability", selector=".availability"),
                        FieldRule(name="link", selector="h3 a", attr="href"),
                        FieldRule(name="image", selector="img.thumbnail", attr="src"),
                    ],
                    pagination=PaginationConfig(next_selector="li.next a", max_pages=2, delay_ms=400),
                ),
            ),
            (
                "Tự động cào mặc định (Ảnh, Link sản phẩm & API/JSON)",
                "Không cần cấu hình selector — tự động trích xuất link ảnh, link sản phẩm và API/JSON liên quan.",
                ScrapeConfig(
                    url="https://books.toscrape.com/",
                    mode="auto",
                    item_selector=None,
                    fields=[],
                ),
            ),
        ]
        for name, desc, cfg in defaults:
            self.create_template(name=name, description=desc, config=cfg)

    def create_template(
        self, name: str, description: str, config: ScrapeConfig
    ) -> TemplateRecord:
        tpl_id = str(uuid.uuid4())
        created_at = _now_iso()
        config_json = config.model_dump_json()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO templates (id, name, description, config_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (tpl_id, name, description, config_json, created_at),
            )
            self._conn.commit()
        return TemplateRecord(
            id=tpl_id,
            name=name,
            description=description,
            config=config,
            created_at=created_at,
        )

    def list_templates(self) -> list[TemplateRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, description, config_json, created_at FROM templates ORDER BY created_at DESC"
            ).fetchall()
        return [
            TemplateRecord(
                id=row["id"],
                name=row["name"],
                description=row["description"],
                config=ScrapeConfig.model_validate_json(row["config_json"]),
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def get_template(self, template_id: str) -> TemplateRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, description, config_json, created_at FROM templates WHERE id = ?",
                (template_id,),
            ).fetchone()
        if row is None:
            return None
        return TemplateRecord(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            config=ScrapeConfig.model_validate_json(row["config_json"]),
            created_at=row["created_at"],
        )

    def delete_template(self, template_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM templates WHERE id = ?", (template_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Jobs
    # ------------------------------------------------------------------
    def _row_to_job_summary(self, row: sqlite3.Row) -> JobSummary:
        return JobSummary(
            id=row["id"],
            name=row["name"],
            url=row["url"],
            mode=row["mode"],
            status=row["status"],
            items_count=row["items_count"],
            pages_crawled=row["pages_crawled"],
            error_message=row["error_message"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        )

    def _row_to_job_detail(self, row: sqlite3.Row) -> JobDetail:
        logs_raw = json.loads(row["logs_json"] or "[]")
        return JobDetail(
            id=row["id"],
            name=row["name"],
            url=row["url"],
            mode=row["mode"],
            status=row["status"],
            items_count=row["items_count"],
            pages_crawled=row["pages_crawled"],
            error_message=row["error_message"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            config=ScrapeConfig.model_validate_json(row["config_json"]),
            logs=[JobLogEntry.model_validate(entry) for entry in logs_raw],
        )

    def create_job(self, name: str, config: ScrapeConfig) -> JobDetail:
        job_id = str(uuid.uuid4())
        created_at = _now_iso()
        config_json = config.model_dump_json()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (
                    id, name, url, mode, config_json, status,
                    items_count, pages_crawled, error_message, logs_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, 'pending', 0, 0, NULL, '[]', ?)
                """,
                (job_id, name, config.url, config.mode, config_json, created_at),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._row_to_job_detail(row)

    def get_job(self, job_id: str) -> JobDetail | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return self._row_to_job_detail(row)

    def list_jobs(self, status: JobStatus | None = None, limit: int = 100) -> list[JobSummary]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM jobs WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row_to_job_summary(r) for r in rows]

    def update_job_status(
        self,
        job_id: str,
        status: JobStatus,
        *,
        items_count: int | None = None,
        pages_crawled: int | None = None,
        error_message: str | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
        mode: str | None = None,
    ) -> None:
        fields: list[str] = ["status = ?"]
        params: list[Any] = [status]
        if items_count is not None:
            fields.append("items_count = ?")
            params.append(items_count)
        if pages_crawled is not None:
            fields.append("pages_crawled = ?")
            params.append(pages_crawled)
        if error_message is not None:
            fields.append("error_message = ?")
            params.append(error_message)
        if started_at is not None:
            fields.append("started_at = ?")
            params.append(started_at)
        if finished_at is not None:
            fields.append("finished_at = ?")
            params.append(finished_at)
        if mode is not None:
            fields.append("mode = ?")
            params.append(mode)

        params.append(job_id)
        sql = f"UPDATE jobs SET {', '.join(fields)} WHERE id = ?"
        with self._lock:
            self._conn.execute(sql, tuple(params))
            self._conn.commit()

    def append_job_log(self, job_id: str, level: str, message: str) -> None:
        entry = {"timestamp": _now_iso(), "level": level.upper(), "message": message}
        with self._lock:
            row = self._conn.execute(
                "SELECT logs_json FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
            if row is None:
                return
            logs = json.loads(row["logs_json"] or "[]")
            logs.append(entry)
            self._conn.execute(
                "UPDATE jobs SET logs_json = ? WHERE id = ?",
                (json.dumps(logs, ensure_ascii=False), job_id),
            )
            self._conn.commit()

    def save_job_items(self, job_id: str, records: list[tuple[int, dict[str, Any]]]) -> None:
        if not records:
            return
        now = _now_iso()
        rows = [
            (job_id, page_num, json.dumps(item, ensure_ascii=False), now)
            for page_num, item in records
        ]
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO job_items (job_id, page_number, data_json, scraped_at)
                VALUES (?, ?, ?, ?)
                """,
                rows,
            )
            self._conn.commit()

    def get_job_items(
        self,
        job_id: str,
        offset: int = 0,
        limit: int = 50,
        search: str = "",
    ) -> tuple[int, list[dict[str, Any]]]:
        search_clean = search.strip()
        with self._lock:
            if search_clean:
                like_pattern = f"%{search_clean}%"
                total = self._conn.execute(
                    "SELECT COUNT(*) FROM job_items WHERE job_id = ? AND data_json LIKE ?",
                    (job_id, like_pattern),
                ).fetchone()[0]
                rows = self._conn.execute(
                    """
                    SELECT data_json FROM job_items
                    WHERE job_id = ? AND data_json LIKE ?
                    ORDER BY id ASC LIMIT ? OFFSET ?
                    """,
                    (job_id, like_pattern, limit, offset),
                ).fetchall()
            else:
                total = self._conn.execute(
                    "SELECT COUNT(*) FROM job_items WHERE job_id = ?",
                    (job_id,),
                ).fetchone()[0]
                rows = self._conn.execute(
                    """
                    SELECT data_json FROM job_items
                    WHERE job_id = ?
                    ORDER BY id ASC LIMIT ? OFFSET ?
                    """,
                    (job_id, limit, offset),
                ).fetchall()

        return total, [json.loads(r["data_json"]) for r in rows]

    def get_all_job_items(self, job_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data_json FROM job_items WHERE job_id = ? ORDER BY id ASC",
                (job_id,),
            ).fetchall()
        return [json.loads(r["data_json"]) for r in rows]

    def create_completed_job(
        self,
        *,
        name: str,
        config: ScrapeConfig,
        items: list[dict[str, Any]],
        pages_crawled: int,
        mode_used: str,
        log_messages: list[str] | None = None,
    ) -> JobDetail:
        """Persist an already-computed job (e.g., multi-genre intersection) as completed."""
        job_id = str(uuid.uuid4())
        now = _now_iso()
        logs = [
            {"timestamp": now, "level": "INFO", "message": msg}
            for msg in (log_messages or [])
        ]
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (
                    id, name, url, mode, config_json, status,
                    items_count, pages_crawled, error_message, logs_json,
                    created_at, started_at, finished_at
                )
                VALUES (?, ?, ?, ?, ?, 'completed', ?, ?, NULL, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    name,
                    config.url,
                    mode_used,
                    config.model_dump_json(),
                    len(items),
                    pages_crawled,
                    json.dumps(logs, ensure_ascii=False),
                    now,
                    now,
                    now,
                ),
            )
            if items:
                item_rows = [
                    (job_id, 1, json.dumps(item, ensure_ascii=False), now)
                    for item in items
                ]
                self._conn.executemany(
                    """
                    INSERT INTO job_items (job_id, page_number, data_json, scraped_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    item_rows,
                )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._row_to_job_detail(row)

    def get_library_items(
        self, job_id: str | None = None, max_items: int = 5000
    ) -> list[dict[str, Any]]:
        """Load items from a specific job or merge items across all completed jobs."""
        if job_id:
            return self.get_all_job_items(job_id)[:max_items]

        with self._lock:
            rows = self._conn.execute(
                """
                SELECT ji.data_json, j.name AS job_name
                FROM job_items ji
                JOIN jobs j ON j.id = ji.job_id
                WHERE j.status = 'completed'
                ORDER BY ji.id DESC
                LIMIT ?
                """,
                (max_items,),
            ).fetchall()

        merged_by_url: dict[str, dict[str, Any]] = {}
        unkeyed: list[dict[str, Any]] = []
        tag_keys = ("genres", "tags", "the_loai", "theloai", "category", "categories")

        for r in rows:
            data = json.loads(r["data_json"])
            if not isinstance(data, dict):
                continue
            item_type = data.get("type")
            if item_type in {"image", "api_json"}:
                continue

            raw_url = str(data.get("url") or data.get("link") or "").strip()
            if not raw_url:
                unkeyed.append(data)
                continue

            url_key = raw_url.rstrip("/")
            if url_key not in merged_by_url:
                merged_by_url[url_key] = dict(data)
                continue

            existing = merged_by_url[url_key]
            # Merge tag/genre lists across jobs for the same item URL
            for tk in tag_keys:
                if tk in data or tk in existing:
                    old_val = existing.get(tk)
                    new_val = data.get(tk)
                    combined: list[str] = []
                    seen_norm: set[str] = set()
                    for src_val in (old_val, new_val):
                        parts = (
                            src_val
                            if isinstance(src_val, list)
                            else [p.strip() for p in str(src_val).split(",")]
                            if isinstance(src_val, str) and src_val.strip()
                            else []
                        )
                        for p in parts:
                            ps = str(p).strip()
                            if ps and ps.casefold() not in seen_norm:
                                seen_norm.add(ps.casefold())
                                combined.append(ps)
                    if combined:
                        existing[tk] = combined

            for k, v in data.items():
                if not existing.get(k) and v:
                    existing[k] = v

        return [*merged_by_url.values(), *unkeyed]

    def delete_job(self, job_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def get_stats(self) -> dict[str, int]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    COUNT(*) AS total_jobs,
                    COALESCE(SUM(CASE WHEN status IN ('pending', 'running') THEN 1 ELSE 0 END), 0) AS running_jobs,
                    COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_jobs,
                    COALESCE(SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END), 0) AS failed_jobs,
                    COALESCE(SUM(items_count), 0) AS total_items
                FROM jobs
                """
            ).fetchone()
        return {
            "total_jobs": int(row["total_jobs"]),
            "running_jobs": int(row["running_jobs"]),
            "completed_jobs": int(row["completed_jobs"]),
            "failed_jobs": int(row["failed_jobs"]),
            "total_items": int(row["total_items"]),
        }
