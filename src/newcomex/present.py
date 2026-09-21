from __future__ import annotations

from newcomex.validate import cents_to_amount


def page(items: list, total: int, page_number: int, page_size: int) -> dict:
    return {
        "items": items,
        "page": page_number,
        "page_size": page_size,
        "total": total,
    }


def client_out(row) -> dict:
    return {
        "id": row["id"],
        "legal_name": row["legal_name"],
        "trade_name": row["trade_name"],
        "tax_id": row["tax_id"],
        "contact_name": row["contact_name"],
        "email": row["email"],
        "phone": row["phone"],
        "notes": row["notes"],
        "origin": row["origin"],
        "process_count": int(row["process_count"] or 0),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def voyage_out(row) -> dict:
    return {
        "id": row["id"],
        "vessel_name": row["vessel_name"],
        "voyage_number": row["voyage_number"],
        "carrier": row["carrier"],
        "pol": row["pol"],
        "pod": row["pod"],
        "etd": row["etd"],
        "eta": row["eta"],
        "atd": row["atd"],
        "ata": row["ata"],
        "notes": row["notes"],
        "origin": row["origin"],
        "process_count": int(row["process_count"] or 0),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def container_out(row) -> dict:
    data = {
        "id": row["id"],
        "process_id": row["process_id"],
        "number": row["number"],
        "type": row["type"],
        "weight_kg": row["weight_kg"],
        "volume_cbm": row["volume_cbm"],
        "seal": row["seal"],
        "status": row["status"],
        "pickup_date": row["pickup_date"],
        "return_date": row["return_date"],
        "notes": row["notes"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    for key in ("process_code", "process_status", "client_name", "client_trade_name", "vessel_name", "voyage_number", "eta"):
        if key in row.keys():
            data[key] = row[key]
    return data


def task_out(row) -> dict:
    data = {
        "id": row["id"],
        "process_id": row["process_id"],
        "title": row["title"],
        "description": row["description"],
        "status": row["status"],
        "responsible": row["responsible"],
        "due_date": row["due_date"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    for key in ("process_code", "client_name", "client_trade_name"):
        if key in row.keys():
            data[key] = row[key]
    return data


def document_out(row, *, size_bytes: int | None = None, missing: bool = False) -> dict:
    data = {
        "id": row["id"],
        "process_id": row["process_id"],
        "name": row["name"],
        "doc_type": row["doc_type"],
        "file_name": row["file_name"],
        "notes": row["notes"],
        "created_at": row["created_at"],
        "size_bytes": size_bytes,
        "missing": missing,
    }
    for key in ("process_code", "client_name"):
        if key in row.keys():
            data[key] = row[key]
    return data


def history_out(row) -> dict:
    return {
        "id": row["id"],
        "event_type": row["event_type"],
        "message": row["message"],
        "created_at": row["created_at"],
    }


def process_summary(row) -> dict:
    return {
        "id": row["id"],
        "code": row["code"],
        "client_id": row["client_id"],
        "client_name": row["client_name"],
        "client_trade_name": row["client_trade_name"] or "",
        "operation_type": row["operation_type"],
        "status": row["status"],
        "responsible": row["responsible"],
        "hbl": row["hbl"],
        "mbl": row["mbl"],
        "booking": row["booking"],
        "voyage_id": row["voyage_id"],
        "vessel_name": row["vessel_name"] or "",
        "voyage_number": row["voyage_number"] or "",
        "carrier": row["carrier"] or "",
        "pol": row["pol"] or "",
        "pod": row["pod"] or "",
        "etd": row["etd"],
        "eta": row["eta"],
        "atd": row["atd"],
        "ata": row["ata"],
        "freight_type": row["freight_type"],
        "freight_currency": row["freight_currency"] or "",
        "freight_amount": cents_to_amount(row["freight_amount_cents"]),
        "container_count": int(row["container_count"] or 0),
        "container_numbers": row["container_numbers"] or "",
        "open_tasks": int(row["open_tasks"] or 0),
        "origin": row["origin"],
        "closed_at": row["closed_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


PROCESS_SELECT = """
SELECT
    p.id,
    p.code,
    p.client_id,
    p.operation_type,
    p.status,
    p.responsible,
    p.notes,
    p.hbl,
    p.mbl,
    p.booking,
    p.voyage_id,
    p.freight_type,
    p.freight_currency,
    p.freight_amount_cents,
    p.freight_notes,
    p.origin,
    p.closed_at,
    p.created_at,
    p.updated_at,
    c.legal_name AS client_name,
    c.trade_name AS client_trade_name,
    v.vessel_name,
    v.voyage_number,
    v.carrier,
    v.pol,
    v.pod,
    v.etd,
    v.eta,
    v.atd,
    v.ata,
    v.notes AS voyage_notes,
    v.origin AS voyage_origin,
    (SELECT COUNT(*) FROM containers ct WHERE ct.process_id = p.id) AS container_count,
    (SELECT group_concat(ct.number, ', ') FROM containers ct WHERE ct.process_id = p.id) AS container_numbers,
    (SELECT COUNT(*) FROM pending_items t WHERE t.process_id = p.id AND t.status != 'Done') AS open_tasks
FROM processes p
JOIN clients c ON c.id = p.client_id
LEFT JOIN voyages v ON v.id = p.voyage_id
"""
