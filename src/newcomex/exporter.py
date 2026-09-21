from __future__ import annotations

import csv
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font

from newcomex.catalog import list_processes
from newcomex.constants import OPERATION_LABELS, PROCESS_STATUS_LABELS
from newcomex.db import Store
from newcomex.errors import AppError
from newcomex.importer import TEMPLATE_HEADERS


def _rows(store: Store, **filters) -> list[dict]:
    result = list_processes(store, page_number=1, page_size=10000, max_size=10000, **filters)
    if result["total"] > len(result["items"]):
        raise AppError("Há mais de 10.000 processos neste filtro. Refine a pesquisa antes de exportar.")
    return result["items"]


def _values(item: dict) -> list:
    return [
        item["code"],
        item["client_name"],
        item["hbl"],
        item["mbl"],
        item["booking"],
        item["vessel_name"],
        item["voyage_number"],
        item["carrier"],
        item["pol"],
        item["pod"],
        item["etd"] or "",
        item["eta"] or "",
        item["container_numbers"],
        item["freight_type"] or "",
        item["freight_currency"],
        item["freight_amount"] or "",
        PROCESS_STATUS_LABELS.get(item["status"], item["status"]),
        OPERATION_LABELS.get(item["operation_type"], item["operation_type"]),
        item["responsible"],
    ]


def export_bytes(store: Store, export_format: str, **filters) -> tuple[bytes, str, str]:
    items = _rows(store, **filters)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if export_format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";", lineterminator="\n")
        writer.writerow(TEMPLATE_HEADERS)
        for item in items:
            writer.writerow(_values(item))
        filename = f"processos-{stamp}.csv"
        return buffer.getvalue().encode("utf-8-sig"), filename, "text/csv; charset=utf-8"
    if export_format == "xlsx":
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Processos"
        sheet.append(TEMPLATE_HEADERS)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for item in items:
            sheet.append(_values(item))
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width = 18
        buffer = io.BytesIO()
        workbook.save(buffer)
        filename = f"processos-{stamp}.xlsx"
        return (
            buffer.getvalue(),
            filename,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    raise AppError("Formato de exportação inválido. Use CSV ou XLSX.")
