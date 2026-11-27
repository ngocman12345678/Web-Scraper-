"""Exporters for JSON, CSV (UTF-8 BOM), and Excel (.xlsx) formats."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from web_scraper.models import ExportFormat

ILLEGAL_XML_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _ordered_columns(items: list[dict[str, Any]]) -> list[str]:
    """Collect ordered union of dictionary keys across all items."""
    columns: list[str] = []
    seen: set[str] = set()
    for item in items:
        for key in item.keys():
            if key not in seen:
                seen.add(key)
                columns.append(key)
    return columns


def _format_cell(value: Any, strip_xml: bool = False) -> str:
    """Normalize arbitrary Python values into spreadsheet/CSV cell strings."""
    if value is None:
        return ""
    if isinstance(value, list):
        text = ", ".join(
            json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
            for v in value
            if v is not None
        )
    elif isinstance(value, dict):
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value)

    if strip_xml:
        text = ILLEGAL_XML_CHARS_RE.sub("", text)
    return text


def export_json(items: list[dict[str, Any]]) -> bytes:
    """Export items as UTF-8 pretty-formatted JSON bytes."""
    return json.dumps(items, ensure_ascii=False, indent=2).encode("utf-8")


def export_csv(items: list[dict[str, Any]]) -> bytes:
    """Export items as UTF-8 with BOM CSV bytes (Excel-compatible)."""
    buf = io.StringIO()
    if items:
        columns = _ordered_columns(items)
        writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for item in items:
            row = {col: _format_cell(item.get(col)) for col in columns}
            writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def export_xlsx(items: list[dict[str, Any]], sheet_name: str = "Scraped Data") -> bytes:
    """Export items as a styled Excel (.xlsx) workbook in bytes."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31] if sheet_name else "Scraped Data"

    header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_align = Alignment(vertical="center", horizontal="left")
    cell_align = Alignment(vertical="top", wrap_text=True)

    columns = _ordered_columns(items) if items else []
    if columns:
        ws.append([ILLEGAL_XML_CHARS_RE.sub("", col) for col in columns])
        for col_idx in range(1, len(columns) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_align

        col_widths = [len(col) for col in columns]
        for row_idx, item in enumerate(items, start=2):
            row_vals: list[str] = []
            for idx, col in enumerate(columns):
                val = _format_cell(item.get(col), strip_xml=True)
                row_vals.append(val)
                max_line = max((len(line) for line in val.splitlines()), default=0)
                if max_line > col_widths[idx]:
                    col_widths[idx] = max_line
            ws.append(row_vals)
            for col_idx in range(1, len(columns) + 1):
                ws.cell(row=row_idx, column=col_idx).alignment = cell_align

        for idx, width in enumerate(col_widths, start=1):
            clamped = max(12, min(60, width + 4))
            ws.column_dimensions[get_column_letter(idx)].width = clamped

        ws.freeze_panes = "A2"
        ws.row_dimensions[1].height = 24

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_items(items: list[dict[str, Any]], fmt: ExportFormat) -> tuple[bytes, str, str]:
    """Return (bytes, media_type, extension) for the requested export format."""
    if fmt == "json":
        return export_json(items), "application/json; charset=utf-8", "json"
    if fmt == "csv":
        return export_csv(items), "text/csv; charset=utf-8", "csv"
    if fmt == "xlsx":
        return (
            export_xlsx(items),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xlsx",
        )
    raise ValueError(f"Unsupported export format: {fmt}")


def export_to_file(items: list[dict[str, Any]], fmt: ExportFormat, output_path: Path) -> Path:
    """Write exported data directly to disk."""
    content, _, _ = export_items(items, fmt)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(content)
    return output_path
