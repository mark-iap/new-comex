from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, timedelta

from newcomex.constants import LIST_FILTERS, VERSION
from newcomex.db import Store
from newcomex.errors import AppError
from newcomex.present import PROCESS_SELECT, page, process_summary, task_out
from newcomex.validate import fold, like_pattern

_SORTS = {
    "code": "p.code",
    "client": "c.legal_name",
    "hbl": "p.hbl",
    "mbl": "p.mbl",
    "vessel": "v.vessel_name",
    "voyage": "v.voyage_number",
    "eta": "v.eta",
    "containers": "container_count",
    "freight": "p.freight_type",
    "status": "p.status",
    "updated": "p.updated_at",
}


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _bounds(page_number: int, page_size: int, *, max_size: int) -> tuple[int, int, int]:
    if page_number < 1 or page_size < 1 or page_size > max_size:
        raise AppError("Paginação inválida.")
    return page_number, page_size, (page_number - 1) * page_size


def filter_clause(filter_name: str, today: str) -> tuple[str, list]:
    name = filter_name or "all"
    if name not in LIST_FILTERS:
        raise AppError("Filtro desconhecido.")
    if name == "all":
        return "1 = 1", []
    if name == "today":
        return "v.eta = ?", [today]
    if name == "next7":
        return "v.eta >= ? AND v.eta <= ?", [today, _shift(today, 7)]
    if name == "in_transit":
        return "p.status = 'In Transit'", []
    if name == "arriving":
        return (
            "v.eta >= ? AND v.eta <= ? AND p.status NOT IN ('Draft', 'Delivered', 'Closed')",
            [today, _shift(today, 7)],
        )
    if name == "pending":
        return (
            "EXISTS (SELECT 1 FROM pending_items t WHERE t.process_id = p.id AND t.status != 'Done')",
            [],
        )
    return "p.status = 'Closed'", []


def search_clause(q: str) -> tuple[str, list]:
    raw = q.strip()
    if not raw:
        return "1 = 1", []
    folded = like_pattern(fold(raw))
    upper = like_pattern(raw.upper())
    compact_source = "".join(char for char in raw.upper() if char.isalnum())
    compact = like_pattern(compact_source or raw.upper())
    sql = """
    (
        p.code LIKE ? ESCAPE '\\'
        OR p.hbl LIKE ? ESCAPE '\\'
        OR p.mbl LIKE ? ESCAPE '\\'
        OR p.booking LIKE ? ESCAPE '\\'
        OR c.legal_norm LIKE ? ESCAPE '\\'
        OR c.trade_norm LIKE ? ESCAPE '\\'
        OR IFNULL(v.vessel_norm, '') LIKE ? ESCAPE '\\'
        OR IFNULL(v.voyage_norm, '') LIKE ? ESCAPE '\\'
        OR IFNULL(v.carrier_norm, '') LIKE ? ESCAPE '\\'
        OR IFNULL(v.pol_norm, '') LIKE ? ESCAPE '\\'
        OR IFNULL(v.pod_norm, '') LIKE ? ESCAPE '\\'
        OR EXISTS (
            SELECT 1 FROM containers ct
            WHERE ct.process_id = p.id AND ct.number_norm LIKE ? ESCAPE '\\'
        )
    )
    """
    params = [upper, compact, compact, compact, folded, folded, folded, folded, folded, folded, folded, compact]
    return sql, params


def list_processes(
    store: Store,
    *,
    q: str = "",
    filter_name: str = "all",
    sort: str = "",
    direction: str = "",
    page_number: int = 1,
    page_size: int = 50,
    max_size: int = 200,
) -> dict:
    page_number, page_size, offset = _bounds(page_number, page_size, max_size=max_size)
    if not sort:
        if filter_name in {"today", "next7", "arriving"}:
            sort, default_direction = "eta", "asc"
        else:
            sort, default_direction = "updated", "desc"
    else:
        default_direction = "asc"
    if sort not in _SORTS:
        raise AppError("Ordenação inválida.")
    direction = (direction or default_direction).lower()
    if direction not in {"asc", "desc"}:
        raise AppError("Direção de ordenação inválida.")
    if sort == "eta":
        order = f"(v.eta IS NULL OR v.eta = '') ASC, v.eta {direction}"
    else:
        order = f"{_SORTS[sort]} {direction}"
    filters, filter_params = filter_clause(filter_name, store.today())
    search, search_params = search_clause(q)
    where = f"{filters} AND {search}"
    params = [*filter_params, *search_params]
    with store.session() as conn:
        total = conn.execute(
            f"""
            SELECT COUNT(*) AS n
            FROM processes p
            JOIN clients c ON c.id = p.client_id
            LEFT JOIN voyages v ON v.id = p.voyage_id
            WHERE {where}
            """,
            params,
        ).fetchone()["n"]
        rows = conn.execute(
            PROCESS_SELECT + f" WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?",
            [*params, page_size, offset],
        ).fetchall()
    return page([process_summary(row) for row in rows], int(total), page_number, page_size)


def search_processes(store: Store, q: str, *, limit: int = 15) -> dict:
    raw = q.strip()
    if len(raw) < 2:
        return {"items": []}
    clause, params = search_clause(raw)
    compact = "".join(char for char in raw.upper() if char.isalnum())
    with store.session() as conn:
        rows = conn.execute(
            PROCESS_SELECT
            + f"""
            WHERE {clause}
            ORDER BY CASE WHEN EXISTS (
                SELECT 1 FROM containers ct
                WHERE ct.process_id = p.id AND ct.number_norm = ?
            ) THEN 0 ELSE 1 END,
            p.updated_at DESC
            LIMIT ?
            """,
            [*params, compact, limit],
        ).fetchall()
    return {"items": [process_summary(row) for row in rows]}


def dashboard(store: Store) -> dict:
    today = store.today()
    arriving_sql, arriving_params = filter_clause("arriving", today)
    with store.session() as conn:
        def count(where: str, params: list | None = None) -> int:
            row = conn.execute(
                f"""
                SELECT COUNT(*) AS n
                FROM processes p
                LEFT JOIN voyages v ON v.id = p.voyage_id
                WHERE {where}
                """,
                params or [],
            ).fetchone()
            return int(row["n"])

        counts = {
            "total": count("1 = 1"),
            "in_transit": count("p.status = 'In Transit'"),
            "arriving": count(arriving_sql, arriving_params),
            "with_pending": count(
                "EXISTS (SELECT 1 FROM pending_items t WHERE t.process_id = p.id AND t.status != 'Done')"
            ),
            "closed": count("p.status = 'Closed'"),
        }
        arrivals = conn.execute(
            PROCESS_SELECT
            + """
            WHERE v.eta >= ? AND p.status NOT IN ('Delivered', 'Closed')
            ORDER BY v.eta ASC, p.code ASC
            LIMIT 8
            """,
            (today,),
        ).fetchall()
        tasks = conn.execute(
            """
            SELECT t.*, p.code AS process_code, c.legal_name AS client_name, c.trade_name AS client_trade_name
            FROM pending_items t
            JOIN processes p ON p.id = t.process_id
            JOIN clients c ON c.id = p.client_id
            WHERE t.status != 'Done'
            ORDER BY t.due_date IS NULL, t.due_date, t.created_at
            LIMIT 8
            """
        ).fetchall()
    return {
        "counts": counts,
        "arrivals": [process_summary(row) for row in arrivals],
        "tasks": [task_out(row) for row in tasks],
        "today": today,
    }


def settings(store: Store) -> dict:
    with store.session() as conn:
        def count(sql: str) -> int:
            return int(conn.execute(sql).fetchone()["n"])

        counts = {
            "processes": count("SELECT COUNT(*) AS n FROM processes"),
            "clients": count("SELECT COUNT(*) AS n FROM clients"),
            "voyages": count("SELECT COUNT(*) AS n FROM voyages"),
            "containers": count("SELECT COUNT(*) AS n FROM containers"),
            "documents": count("SELECT COUNT(*) AS n FROM documents"),
            "tasks": count("SELECT COUNT(*) AS n FROM pending_items"),
            "demo_processes": count("SELECT COUNT(*) AS n FROM processes WHERE origin = 'demo'"),
        }
    size = store.db_path.stat().st_size if store.db_path.exists() else 0
    return {
        "version": VERSION,
        "data_dir": str(store.data_dir.resolve()),
        "db_path": str(store.db_path.resolve()),
        "db_size_bytes": size,
        "counts": counts,
    }


def open_data_dir(store: Store) -> dict:
    store.data_dir.mkdir(parents=True, exist_ok=True)
    path = str(store.data_dir.resolve())
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
    return {"ok": True}


def suggestions(store: Store) -> dict:
    with store.session() as conn:
        rows = conn.execute(
            """
            SELECT responsible FROM processes
            WHERE trim(responsible) != ''
            UNION
            SELECT responsible FROM pending_items
            WHERE trim(responsible) != ''
            ORDER BY responsible COLLATE NOCASE
            LIMIT 40
            """
        ).fetchall()
    return {"responsibles": [row["responsible"] for row in rows]}
