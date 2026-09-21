from __future__ import annotations

from newcomex.db import Store, add_history, new_id
from newcomex.errors import AppError
from newcomex.present import page, task_out
from newcomex.validate import clean_text, like_pattern, parse_date, parse_task_status


def _bounds(page_number: int, page_size: int, *, max_size: int = 200) -> tuple[int, int, int]:
    if page_number < 1 or page_size < 1 or page_size > max_size:
        raise AppError("Paginação inválida.")
    return page_number, page_size, (page_number - 1) * page_size


def _fetch(conn, task_id: str):
    row = conn.execute("SELECT * FROM pending_items WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise AppError("Pendência não encontrada.", code="not_found", status=404)
    return row


def read_task(payload: dict, *, creating: bool, current: dict | None = None) -> dict:
    source = payload or {}

    def raw(key: str, default=""):
        if key in source:
            return source.get(key)
        if current is not None:
            return current.get(key, default)
        return default

    title = clean_text(raw("title"), field="Título", max_len=160, required=True)
    description = clean_text(raw("description"), field="Descrição", max_len=4000, multiline=True)
    status = parse_task_status(raw("status"), default="Open" if creating or not current else current["status"])
    responsible = clean_text(raw("responsible"), field="Responsável", max_len=120)
    due_date = parse_date(raw("due_date", None), field="Prazo")
    return {
        "title": title,
        "description": description,
        "status": status,
        "responsible": responsible,
        "due_date": due_date,
    }


def insert_task(conn, process_id: str, payload: dict, *, now: str) -> dict:
    data = read_task(payload, creating=True)
    task_id = new_id()
    conn.execute(
        """
        INSERT INTO pending_items (
            id, process_id, title, description, status, responsible, due_date, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            task_id,
            process_id,
            data["title"],
            data["description"],
            data["status"],
            data["responsible"],
            data["due_date"],
            now,
            now,
        ),
    )
    add_history(conn, process_id, "task", f"Pendência criada: {data['title']}.", now)
    return task_out(_fetch(conn, task_id))


def add_task(store: Store, process_key: str, payload: dict) -> dict:
    from newcomex.processes import require_process

    with store.session() as conn:
        process = require_process(conn, process_key)
        return insert_task(conn, process["id"], payload, now=store.now_iso())


def update_task(store: Store, task_id: str, payload: dict) -> dict:
    with store.session() as conn:
        current = task_out(_fetch(conn, task_id))
        data = read_task(payload, creating=False, current=current)
        changed = any(data[field] != current[field] for field in data)
        if not changed:
            return current
        now = store.now_iso()
        conn.execute(
            """
            UPDATE pending_items
            SET title = ?, description = ?, status = ?, responsible = ?, due_date = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                data["title"],
                data["description"],
                data["status"],
                data["responsible"],
                data["due_date"],
                now,
                task_id,
            ),
        )
        if current["status"] != "Done" and data["status"] == "Done":
            message = f"Pendência concluída: {data['title']}."
        else:
            message = f"Pendência atualizada: {data['title']}."
        add_history(conn, current["process_id"], "task", message, now)
        return task_out(_fetch(conn, task_id))


def delete_task(store: Store, task_id: str) -> dict:
    with store.session() as conn:
        current = _fetch(conn, task_id)
        conn.execute("DELETE FROM pending_items WHERE id = ?", (task_id,))
        add_history(
            conn,
            current["process_id"],
            "task",
            f"Pendência removida: {current['title']}.",
            store.now_iso(),
        )
    return {"ok": True}


def list_tasks(
    store: Store,
    *,
    q: str = "",
    status: str = "active",
    page_number: int = 1,
    page_size: int = 100,
) -> dict:
    page_number, page_size, offset = _bounds(page_number, page_size)
    where = ["1 = 1"]
    params: list = []
    if status and status != "all":
        if status == "active":
            where.append("t.status != 'Done'")
        else:
            where.append("t.status = ?")
            params.append(parse_task_status(status))
    if q.strip():
        pattern = like_pattern(q.strip())
        where.append(
            "(t.title LIKE ? ESCAPE '\\' OR t.responsible LIKE ? ESCAPE '\\' OR p.code LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, like_pattern(q.strip().upper())])
    clause = " AND ".join(where)
    with store.session() as conn:
        total = conn.execute(
            f"""
            SELECT COUNT(*) AS n
            FROM pending_items t
            JOIN processes p ON p.id = t.process_id
            WHERE {clause}
            """,
            params,
        ).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT t.*, p.code AS process_code, c.legal_name AS client_name, c.trade_name AS client_trade_name
            FROM pending_items t
            JOIN processes p ON p.id = t.process_id
            JOIN clients c ON c.id = p.client_id
            WHERE {clause}
            ORDER BY t.status = 'Done', t.due_date IS NULL, t.due_date, t.created_at
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
    return page([task_out(row) for row in rows], int(total), page_number, page_size)
