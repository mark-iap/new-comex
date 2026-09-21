from __future__ import annotations

from newcomex.constants import PROCESS_STATUS_LABELS
from newcomex.db import Store, add_history, new_id
from newcomex.errors import AppError
from newcomex.present import page, voyage_out
from newcomex.validate import clean_text, fold, like_pattern, parse_date


_FIELDS = ("vessel_name", "voyage_number", "carrier", "pol", "pod", "etd", "eta", "atd", "ata", "notes")
_SCHEDULE = ("carrier", "pol", "pod", "etd", "eta", "atd", "ata")


def _bounds(page_number: int, page_size: int, *, max_size: int = 200) -> tuple[int, int, int]:
    if page_number < 1 or page_size < 1 or page_size > max_size:
        raise AppError("Paginação inválida.")
    return page_number, page_size, (page_number - 1) * page_size


def _fetch(conn, voyage_id: str):
    row = conn.execute(
        """
        SELECT v.*,
               (SELECT COUNT(*) FROM processes p WHERE p.voyage_id = v.id) AS process_count
        FROM voyages v
        WHERE v.id = ?
        """,
        (voyage_id,),
    ).fetchone()
    if row is None:
        raise AppError("Viagem não encontrada.", code="not_found", status=404)
    return row


def read_voyage(payload: dict, *, creating: bool, current: dict | None = None) -> dict:
    source = payload or {}

    def raw(key: str, default=""):
        if key in source:
            return source.get(key)
        if current is not None:
            return current.get(key, default)
        return default

    vessel_name = clean_text(raw("vessel_name"), field="Navio", max_len=120, required=True)
    voyage_number = clean_text(raw("voyage_number"), field="Voyage", max_len=40, required=True, uppercase=True)
    carrier = clean_text(raw("carrier"), field="Carrier", max_len=80)
    pol = clean_text(raw("pol"), field="POL", max_len=80)
    pod = clean_text(raw("pod"), field="POD", max_len=80)
    etd = parse_date(raw("etd", None), field="ETD")
    eta = parse_date(raw("eta", None), field="ETA")
    atd = parse_date(raw("atd", None), field="ATD")
    ata = parse_date(raw("ata", None), field="ATA")
    notes = clean_text(raw("notes"), field="Observações", max_len=4000, multiline=True)
    if not vessel_name or not voyage_number:
        raise AppError("Navio e voyage são obrigatórios.")
    return {
        "vessel_name": vessel_name,
        "voyage_number": voyage_number,
        "carrier": carrier,
        "pol": pol,
        "pod": pod,
        "etd": etd,
        "eta": eta,
        "atd": atd,
        "ata": ata,
        "notes": notes,
        "vessel_norm": fold(vessel_name),
        "voyage_norm": fold(voyage_number),
        "carrier_norm": fold(carrier),
        "pol_norm": fold(pol),
        "pod_norm": fold(pod),
    }


def find_leg(conn, data: dict):
    return conn.execute(
        """
        SELECT * FROM voyages
        WHERE vessel_norm = ? AND voyage_norm = ? AND pol_norm = ? AND pod_norm = ?
        """,
        (data["vessel_norm"], data["voyage_norm"], data["pol_norm"], data["pod_norm"]),
    ).fetchone()


def _identity_taken(conn, data: dict, ignore_id: str | None = None) -> bool:
    row = find_leg(conn, data)
    return row is not None and row["id"] != ignore_id


def insert_voyage(conn, data: dict, *, origin: str, now: str) -> dict:
    if _identity_taken(conn, data):
        raise AppError(
            "Já existe uma viagem com este navio, voyage, POL e POD.",
            code="conflict",
            status=409,
        )
    voyage_id = new_id()
    conn.execute(
        """
        INSERT INTO voyages (
            id, vessel_name, voyage_number, carrier, pol, pod, etd, eta, atd, ata, notes,
            vessel_norm, voyage_norm, carrier_norm, pol_norm, pod_norm, origin, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            voyage_id,
            data["vessel_name"],
            data["voyage_number"],
            data["carrier"],
            data["pol"],
            data["pod"],
            data["etd"],
            data["eta"],
            data["atd"],
            data["ata"],
            data["notes"],
            data["vessel_norm"],
            data["voyage_norm"],
            data["carrier_norm"],
            data["pol_norm"],
            data["pod_norm"],
            origin,
            now,
            now,
        ),
    )
    return voyage_out(_fetch(conn, voyage_id))


def fill_voyage_blanks(conn, voyage_id: str, data: dict, now: str) -> None:
    row = conn.execute("SELECT * FROM voyages WHERE id = ?", (voyage_id,)).fetchone()
    updates = {}
    for field in ("carrier", "etd", "eta", "atd", "ata", "notes"):
        current = row[field] or ""
        incoming = data.get(field) or ""
        if incoming and not current:
            updates[field] = incoming
    if "carrier" in updates:
        updates["carrier_norm"] = fold(updates["carrier"])
    if not updates:
        return
    assignments = ", ".join(f"{column} = ?" for column in updates)
    conn.execute(
        f"UPDATE voyages SET {assignments}, updated_at = ? WHERE id = ?",
        [*updates.values(), now, voyage_id],
    )


def create_voyage(store: Store, payload: dict, *, origin: str = "user") -> dict:
    data = read_voyage(payload, creating=True)
    with store.session() as conn:
        return insert_voyage(conn, data, origin=origin, now=store.now_iso())


def _changed_labels(before: dict, after: dict) -> list[str]:
    labels = {
        "vessel_name": "Navio",
        "voyage_number": "Voyage",
        "carrier": "Carrier",
        "pol": "POL",
        "pod": "POD",
        "etd": "ETD",
        "eta": "ETA",
        "atd": "ATD",
        "ata": "ATA",
    }
    changes = []
    for field, label in labels.items():
        old = before.get(field) or "—"
        new = after.get(field) or "—"
        if old != new:
            changes.append(f"{label}: {old} → {new}")
    return changes


def update_voyage(store: Store, voyage_id: str, payload: dict) -> dict:
    with store.session() as conn:
        current_row = _fetch(conn, voyage_id)
        current = voyage_out(current_row)
        data = read_voyage(payload, creating=False, current=current)
        changed = any((current.get(field) or "") != (data.get(field) or "") for field in _FIELDS)
        if not changed:
            return current
        if _identity_taken(conn, data, ignore_id=voyage_id):
            raise AppError(
                "Já existe uma viagem com este navio, voyage, POL e POD.",
                code="conflict",
                status=409,
            )
        count = int(current["process_count"])
        if count > 1 and not payload.get("confirm_shared"):
            raise AppError(
                f"Esta viagem está ligada a {count} processos. Confirme para aplicar a alteração em todos.",
                code="voyage_shared_confirmation_required",
                status=409,
                extra={"process_count": count},
            )
        conn.execute(
            """
            UPDATE voyages
            SET vessel_name = ?, voyage_number = ?, carrier = ?, pol = ?, pod = ?,
                etd = ?, eta = ?, atd = ?, ata = ?, notes = ?,
                vessel_norm = ?, voyage_norm = ?, carrier_norm = ?, pol_norm = ?, pod_norm = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                data["vessel_name"],
                data["voyage_number"],
                data["carrier"],
                data["pol"],
                data["pod"],
                data["etd"],
                data["eta"],
                data["atd"],
                data["ata"],
                data["notes"],
                data["vessel_norm"],
                data["voyage_norm"],
                data["carrier_norm"],
                data["pol_norm"],
                data["pod_norm"],
                store.now_iso(),
                voyage_id,
            ),
        )
        changes = _changed_labels(current, data)
        if changes:
            message = "Viagem atualizada. " + "; ".join(changes) + "."
            now = store.now_iso()
            for process in conn.execute(
                "SELECT id FROM processes WHERE voyage_id = ?",
                (voyage_id,),
            ).fetchall():
                add_history(conn, process["id"], "voyage", message, now)
        return voyage_out(_fetch(conn, voyage_id))


def get_voyage(store: Store, voyage_id: str) -> dict:
    with store.session() as conn:
        voyage = voyage_out(_fetch(conn, voyage_id))
        rows = conn.execute(
            """
            SELECT p.code, p.status, c.legal_name AS client_name
            FROM processes p
            JOIN clients c ON c.id = p.client_id
            WHERE p.voyage_id = ?
            ORDER BY p.code
            """,
            (voyage_id,),
        ).fetchall()
        voyage["processes"] = [
            {
                "code": row["code"],
                "status": row["status"],
                "status_label": PROCESS_STATUS_LABELS.get(row["status"], row["status"]),
                "client_name": row["client_name"],
            }
            for row in rows
        ]
        return voyage


def delete_voyage(store: Store, voyage_id: str) -> dict:
    with store.session() as conn:
        row = _fetch(conn, voyage_id)
        if int(row["process_count"] or 0) > 0:
            raise AppError("Esta viagem está ligada a processos e não pode ser excluída.")
        conn.execute("DELETE FROM voyages WHERE id = ?", (voyage_id,))
    return {"ok": True}


def list_voyages(store: Store, *, q: str = "", page_number: int = 1, page_size: int = 100) -> dict:
    page_number, page_size, offset = _bounds(page_number, page_size)
    where = "1 = 1"
    params: list = []
    if q.strip():
        pattern = like_pattern(fold(q))
        where = """
        (
            vessel_norm LIKE ? ESCAPE '\\'
            OR voyage_norm LIKE ? ESCAPE '\\'
            OR carrier_norm LIKE ? ESCAPE '\\'
            OR pol_norm LIKE ? ESCAPE '\\'
            OR pod_norm LIKE ? ESCAPE '\\'
        )
        """
        params = [pattern, pattern, pattern, pattern, pattern]
    with store.session() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM voyages WHERE {where}", params).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT v.*,
                   (SELECT COUNT(*) FROM processes p WHERE p.voyage_id = v.id) AS process_count
            FROM voyages v
            WHERE {where}
            ORDER BY v.etd IS NULL, v.etd DESC, v.vessel_name COLLATE NOCASE
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
    return page([voyage_out(row) for row in rows], int(total), page_number, page_size)
