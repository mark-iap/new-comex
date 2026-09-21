from __future__ import annotations

import re

from newcomex.db import Store, new_id
from newcomex.errors import AppError
from newcomex.present import client_out, page
from newcomex.validate import clean_text, fold, format_tax_id, like_pattern, parse_email


def _bounds(page_number: int, page_size: int, *, max_size: int = 200) -> tuple[int, int, int]:
    if page_number < 1 or page_size < 1 or page_size > max_size:
        raise AppError("Paginação inválida.")
    return page_number, page_size, (page_number - 1) * page_size


def _read_client(payload: dict, *, creating: bool, current: dict | None = None) -> dict:
    source = payload or {}

    def value(key: str, default: str = "") -> str:
        if key in source:
            return source.get(key)
        if current and not creating:
            return current[key]
        return default

    legal_name = clean_text(value("legal_name"), field="Razão social", max_len=200, required=True)
    trade_name = clean_text(value("trade_name"), field="Nome fantasia", max_len=200)
    tax_id = format_tax_id(value("tax_id"))
    contact_name = clean_text(value("contact_name"), field="Contato", max_len=120)
    email = parse_email(value("email"))
    phone = clean_text(value("phone"), field="Telefone", max_len=40)
    notes = clean_text(value("notes"), field="Observações", max_len=4000, multiline=True)
    return {
        "legal_name": legal_name,
        "trade_name": trade_name,
        "tax_id": tax_id,
        "contact_name": contact_name,
        "email": email,
        "phone": phone,
        "notes": notes,
        "legal_norm": fold(legal_name),
        "trade_norm": fold(trade_name),
    }


def _fetch(conn, client_id: str):
    row = conn.execute(
        """
        SELECT c.*,
               (SELECT COUNT(*) FROM processes p WHERE p.client_id = c.id) AS process_count
        FROM clients c
        WHERE c.id = ?
        """,
        (client_id,),
    ).fetchone()
    if row is None:
        raise AppError("Cliente não encontrado.", code="not_found", status=404)
    return row


def find_client_by_name(conn, legal_name: str):
    return conn.execute(
        "SELECT * FROM clients WHERE legal_norm = ?",
        (fold(legal_name),),
    ).fetchone()


def insert_client(conn, data: dict, *, origin: str, now: str) -> dict:
    client_id = new_id()
    conn.execute(
        """
        INSERT INTO clients (
            id, legal_name, trade_name, tax_id, contact_name, email, phone, notes,
            legal_norm, trade_norm, origin, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            client_id,
            data["legal_name"],
            data["trade_name"],
            data["tax_id"],
            data["contact_name"],
            data["email"],
            data["phone"],
            data["notes"],
            data["legal_norm"],
            data["trade_norm"],
            origin,
            now,
            now,
        ),
    )
    return client_out(_fetch(conn, client_id))


def create_client(store: Store, payload: dict, *, origin: str = "user") -> dict:
    data = _read_client(payload, creating=True)
    with store.session() as conn:
        return insert_client(conn, data, origin=origin, now=store.now_iso())


def update_client(store: Store, client_id: str, payload: dict) -> dict:
    with store.session() as conn:
        current = client_out(_fetch(conn, client_id))
        data = _read_client(payload, creating=False, current=current)
        conn.execute(
            """
            UPDATE clients
            SET legal_name = ?, trade_name = ?, tax_id = ?, contact_name = ?, email = ?,
                phone = ?, notes = ?, legal_norm = ?, trade_norm = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                data["legal_name"],
                data["trade_name"],
                data["tax_id"],
                data["contact_name"],
                data["email"],
                data["phone"],
                data["notes"],
                data["legal_norm"],
                data["trade_norm"],
                store.now_iso(),
                client_id,
            ),
        )
        return client_out(_fetch(conn, client_id))


def get_client(store: Store, client_id: str) -> dict:
    with store.session() as conn:
        return client_out(_fetch(conn, client_id))


def delete_client(store: Store, client_id: str) -> dict:
    with store.session() as conn:
        row = _fetch(conn, client_id)
        if int(row["process_count"] or 0) > 0:
            raise AppError("Este cliente possui processos vinculados e não pode ser excluído.")
        conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
    return {"ok": True}


def list_clients(store: Store, *, q: str = "", page_number: int = 1, page_size: int = 100) -> dict:
    page_number, page_size, offset = _bounds(page_number, page_size)
    folded = like_pattern(fold(q)) if q.strip() else ""
    digits = re.sub(r"\D", "", q)
    digit_like = like_pattern(digits) if digits else folded
    where = "1 = 1"
    params: list = []
    if q.strip():
        where = "(legal_norm LIKE ? ESCAPE '\\' OR trade_norm LIKE ? ESCAPE '\\' OR tax_id LIKE ? ESCAPE '\\')"
        params = [folded, folded, digit_like or folded]
    with store.session() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM clients WHERE {where}", params).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT c.*,
                   (SELECT COUNT(*) FROM processes p WHERE p.client_id = c.id) AS process_count
            FROM clients c
            WHERE {where}
            ORDER BY c.legal_name COLLATE NOCASE
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
    return page([client_out(row) for row in rows], int(total), page_number, page_size)
