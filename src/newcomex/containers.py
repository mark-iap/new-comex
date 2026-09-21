from __future__ import annotations

from newcomex.db import Store, add_history, new_id
from newcomex.errors import AppError
from newcomex.present import container_out, page
from newcomex.validate import (
    clean_text,
    like_pattern,
    normalize_container_number,
    parse_container_status,
    parse_container_type,
    parse_date,
    parse_quantity,
)


def _bounds(page_number: int, page_size: int, *, max_size: int = 200) -> tuple[int, int, int]:
    if page_number < 1 or page_size < 1 or page_size > max_size:
        raise AppError("Paginação inválida.")
    return page_number, page_size, (page_number - 1) * page_size


def _fetch(conn, container_id: str):
    row = conn.execute("SELECT * FROM containers WHERE id = ?", (container_id,)).fetchone()
    if row is None:
        raise AppError("Container não encontrado.", code="not_found", status=404)
    return row


def read_container(payload: dict, *, creating: bool, current: dict | None = None) -> dict:
    source = payload or {}

    def raw(key: str, default=None):
        if key in source:
            return source.get(key)
        if current is not None:
            return current.get(key, default)
        return default

    number = normalize_container_number(raw("number", "" if creating else None))
    container_type = parse_container_type(raw("type"), default=None if creating or "type" in source else current["type"] if current else None)
    if container_type is None:
        container_type = parse_container_type(raw("type"), default="Other" if not creating else None)
    weight = parse_quantity(raw("weight_kg"), field="Peso")
    volume = parse_quantity(raw("volume_cbm"), field="Volume")
    seal = clean_text(raw("seal", ""), field="Lacre", max_len=40, uppercase=True)
    status = parse_container_status(raw("status"), default="Booked" if creating or not current else current["status"])
    pickup = parse_date(raw("pickup_date"), field="Data de retirada")
    return_date = parse_date(raw("return_date"), field="Data de devolução")
    notes = clean_text(raw("notes", ""), field="Observações", max_len=2000, multiline=True)
    return {
        "number": number,
        "number_norm": number,
        "type": container_type,
        "weight_kg": weight,
        "volume_cbm": volume,
        "seal": seal,
        "status": status,
        "pickup_date": pickup,
        "return_date": return_date,
        "notes": notes,
    }


def insert_container(conn, process_id: str, payload: dict, *, now: str, history: bool = True) -> dict:
    data = read_container(payload, creating=True)
    existing = conn.execute(
        "SELECT id FROM containers WHERE process_id = ? AND number_norm = ?",
        (process_id, data["number_norm"]),
    ).fetchone()
    if existing:
        raise AppError(f"O container {data['number']} já está neste processo.", code="conflict", status=409)
    container_id = new_id()
    conn.execute(
        """
        INSERT INTO containers (
            id, process_id, number, number_norm, type, weight_kg, volume_cbm, seal, status,
            pickup_date, return_date, notes, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            container_id,
            process_id,
            data["number"],
            data["number_norm"],
            data["type"],
            data["weight_kg"],
            data["volume_cbm"],
            data["seal"],
            data["status"],
            data["pickup_date"],
            data["return_date"],
            data["notes"],
            now,
            now,
        ),
    )
    if history:
        add_history(conn, process_id, "container", f"Container {data['number']} adicionado.", now)
    return container_out(_fetch(conn, container_id))


def add_container(store: Store, process_id: str, payload: dict) -> dict:
    from newcomex.processes import require_process_id

    with store.session() as conn:
        process = require_process_id(conn, process_id)
        return insert_container(conn, process["id"], payload, now=store.now_iso())


def update_container(store: Store, container_id: str, payload: dict) -> dict:
    with store.session() as conn:
        current = container_out(_fetch(conn, container_id))
        data = read_container(payload, creating=False, current=current)
        existing = conn.execute(
            """
            SELECT id FROM containers
            WHERE process_id = ? AND number_norm = ? AND id != ?
            """,
            (current["process_id"], data["number_norm"], container_id),
        ).fetchone()
        if existing:
            raise AppError(f"O container {data['number']} já está neste processo.", code="conflict", status=409)
        conn.execute(
            """
            UPDATE containers
            SET number = ?, number_norm = ?, type = ?, weight_kg = ?, volume_cbm = ?, seal = ?,
                status = ?, pickup_date = ?, return_date = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                data["number"],
                data["number_norm"],
                data["type"],
                data["weight_kg"],
                data["volume_cbm"],
                data["seal"],
                data["status"],
                data["pickup_date"],
                data["return_date"],
                data["notes"],
                store.now_iso(),
                container_id,
            ),
        )
        if data["number"] != current["number"] or data["status"] != current["status"] or data["seal"] != current["seal"]:
            add_history(
                conn,
                current["process_id"],
                "container",
                f"Container {data['number']} atualizado.",
                store.now_iso(),
            )
        return container_out(_fetch(conn, container_id))


def delete_container(store: Store, container_id: str) -> dict:
    with store.session() as conn:
        current = _fetch(conn, container_id)
        conn.execute("DELETE FROM containers WHERE id = ?", (container_id,))
        add_history(
            conn,
            current["process_id"],
            "container",
            f"Container {current['number']} removido.",
            store.now_iso(),
        )
    return {"ok": True}


def list_containers(
    store: Store,
    *,
    q: str = "",
    status: str = "",
    page_number: int = 1,
    page_size: int = 100,
) -> dict:
    page_number, page_size, offset = _bounds(page_number, page_size)
    where = ["1 = 1"]
    params: list = []
    if status.strip():
        parsed = parse_container_status(status, default="")
        if not parsed:
            raise AppError("Status do container inválido.")
        where.append("ct.status = ?")
        params.append(parsed)
    if q.strip():
        pattern = like_pattern(q.strip().upper())
        where.append(
            "(ct.number_norm LIKE ? ESCAPE '\\' OR p.code LIKE ? ESCAPE '\\' OR ct.seal LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])
    clause = " AND ".join(where)
    with store.session() as conn:
        total = conn.execute(
            f"""
            SELECT COUNT(*) AS n
            FROM containers ct
            JOIN processes p ON p.id = ct.process_id
            WHERE {clause}
            """,
            params,
        ).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT ct.*, p.code AS process_code, p.status AS process_status,
                   c.legal_name AS client_name, c.trade_name AS client_trade_name,
                   v.vessel_name, v.voyage_number, v.eta
            FROM containers ct
            JOIN processes p ON p.id = ct.process_id
            JOIN clients c ON c.id = p.client_id
            LEFT JOIN voyages v ON v.id = p.voyage_id
            WHERE {clause}
            ORDER BY ct.updated_at DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
    return page([container_out(row) for row in rows], int(total), page_number, page_size)
