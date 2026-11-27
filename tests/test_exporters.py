import csv
import io
import json

from openpyxl import load_workbook

from web_scraper.exporters.exporter import export_csv, export_json, export_xlsx


SAMPLE_ITEMS = [
    {"title": "Áo thun Việt Nam", "price": "150.000₫", "tags": ["Mới", "Cotton"]},
    {"title": "Quần jean", "price": "320.000₫", "extra": "Khuyến mãi"},
]


def test_export_json_utf8():
    raw = export_json(SAMPLE_ITEMS)
    parsed = json.loads(raw.decode("utf-8"))
    assert len(parsed) == 2
    assert parsed[0]["title"] == "Áo thun Việt Nam"
    assert parsed[0]["tags"] == ["Mới", "Cotton"]


def test_export_csv_bom_and_heterogeneous_keys():
    raw = export_csv(SAMPLE_ITEMS)
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == 2
    assert list(rows[0].keys()) == ["title", "price", "tags", "extra"]
    assert rows[0]["title"] == "Áo thun Việt Nam"
    assert rows[0]["tags"] == "Mới, Cotton"
    assert rows[0]["extra"] == ""
    assert rows[1]["extra"] == "Khuyến mãi"


def test_export_xlsx_valid_workbook_and_styling():
    raw = export_xlsx(SAMPLE_ITEMS)
    wb = load_workbook(io.BytesIO(raw))
    ws = wb.active
    assert ws.title == "Scraped Data"
    assert ws.freeze_panes == "A2"

    headers = [ws.cell(row=1, column=i).value for i in range(1, 5)]
    assert headers == ["title", "price", "tags", "extra"]
    assert ws.cell(row=1, column=1).font.bold is True

    assert ws.cell(row=2, column=1).value == "Áo thun Việt Nam"
    assert ws.cell(row=2, column=3).value == "Mới, Cotton"
    assert ws.cell(row=3, column=4).value == "Khuyến mãi"
