"""Command-line interface for running the Web Dashboard/API server or one-off scrape jobs."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import uvicorn
import yaml

from web_scraper.core.engine import ScrapeEngine
from web_scraper.exporters.exporter import export_to_file
from web_scraper.models import ExportFormat, ScrapeConfig


def _load_config(config_path: Path) -> ScrapeConfig:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    raw_text = config_path.read_text(encoding="utf-8")
    if config_path.suffix.lower() == ".json":
        data = json.loads(raw_text)
    else:
        data = yaml.safe_load(raw_text)
    if not isinstance(data, dict):
        raise ValueError("Configuration file must define a JSON/YAML object at top level")
    return ScrapeConfig.model_validate(data)


def _cmd_serve(args: argparse.Namespace) -> int:
    print(f"Starting Web Scraper Studio at http://{args.host}:{args.port}")
    print(f"API Docs available at http://{args.host}:{args.port}/docs")
    uvicorn.run(
        "web_scraper.api.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    config = _load_config(config_path)
    fmt: ExportFormat = args.format
    output_path = (
        Path(args.output)
        if args.output
        else Path("data") / "exports" / f"{config_path.stem}.{fmt}"
    )

    def log_cb(level: str, msg: str) -> None:
        print(f"[{level}] {msg}")

    engine = ScrapeEngine(log_callback=log_cb)
    result = asyncio.run(engine.run(config))
    saved_path = export_to_file(result.items, fmt, output_path)
    print(
        f"Done: {len(result.items)} items across {result.pages_crawled} page(s) "
        f"(mode={result.mode_used}) -> {saved_path}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scraper",
        description="Web Scraper Studio CLI — run scraping jobs or launch the Web Dashboard & REST API.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser(
        "serve",
        help="Start the FastAPI REST API and Web Dashboard server.",
    )
    serve_parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    serve_parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    serve_parser.add_argument("--reload", action="store_true", help="Enable auto-reload for dev")
    serve_parser.set_defaults(func=_cmd_serve)

    run_parser = subparsers.add_parser(
        "run",
        help="Execute a scraping job from a YAML or JSON config file.",
    )
    run_parser.add_argument(
        "--config",
        "-c",
        required=True,
        help="Path to YAML or JSON ScrapeConfig file",
    )
    run_parser.add_argument(
        "--format",
        "-f",
        choices=["csv", "json", "xlsx"],
        default="csv",
        help="Export format (default: csv)",
    )
    run_parser.add_argument(
        "--output",
        "-o",
        default=None,
        help="Output file path (default: data/exports/<config_stem>.<format>)",
    )
    run_parser.set_defaults(func=_cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
