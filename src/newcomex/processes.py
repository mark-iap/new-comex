from __future__ import annotations

from newcomex.clients import _read_client, find_client_by_name, insert_client
from newcomex.constants import OPERATION_LABELS, PROCESS_STATUS_LABELS
from newcomex.containers import insert_container
from newcomex.db import Store, add_history, allocate_code, new_id
from newcomex.documents import _with_size
from newcomex.errors import AppError
from newcomex.present import (
    PROCESS_SELECT,
    container_out,
    document_out,
    history_out,
    process_summary,
    task_out,
)
from newcomex.validate import (
    PROCESS_CODE_RE,
    cents_to_amount,
    clean_text,
    normalize_reference,
    parse_currency,
    parse_freight_type,
    parse_money_to_cents,
    parse_operation,
    parse_process_status,
)
from newcomex.voyages import fill_voyage_blanks, find_leg, insert_voyage, read_voyage


def require_process(conn, key: str):
    text = str(key or "").strip()
    if not text:
        raise AppError("Processo não encontrado.", code="not_found", status=404)
    if PROCESS_CODE_RE.match(text.upper()):
        row = conn.execute("SELECT * FROM processes WHERE code = ?", (text.upper(),)).fetchone()
    else:
        row = conn.execute("SELECT * FROM processes WHERE id = ?", (text,)).fetchone()
    if row is None:
        raise AppError("Processo não encontrado.", code="not_found", status=404)
    return row


def require_process_id(conn, key: str):
    return require_process(conn, key)


def load_detail(conn, process_id: str, store: Store | None = None) -> dict:
    row = conn.execute(PROCESS_SELECT + " WHERE p.id = ?", (process_id,)).fetchone()
    if row is None:
        raise AppError("Processo não encontrado.", code="not_found", status=404)
    data = process_summary(row)
    data["notes"] = row["notes"] or ""
    data["freight_notes"] = row["freight_notes"] or ""
    containers = conn.execute(
        "SELECT * FROM containers WHERE process_id = ? ORDER BY created_at, number",
        (process_id,),
    ).fetchall()
    data["containers"] = [container_out(item) for item in containers]
    documents = conn.execute(
        "SELECT * FROM documents WHERE process_id = ? ORDER BY created_at DESC",
        (process_id,),
    ).fetchall()
    if store is not None:
        data["documents"] = [_with_size(store, item) for item in documents]
    else:
        data["documents"] = [document_out(item) for item in documents]
    tasks = conn.execute(
        """
        SELECT * FROM pending_items
        WHERE process_id = ?
        ORDER BY status = 'Done', due_date IS NULL, due_date, created_at
        """,
        (process_id,),
    ).fetchall()
    data["tasks"] = [task_out(item) for item in tasks]
    history = conn.execute(
        """
        SELECT * FROM process_history
        WHERE process_id = ?
        ORDER BY created_at DESC, rowid DESC
        """,
        (process_id,),
    ).fetchall()
    data["history"] = [history_out(item) for item in history]
    if row["voyage_id"]:
        count = conn.execute(
            "SELECT COUNT(*) AS n FROM processes WHERE voyage_id = ?",
            (row["voyage_id"],),
        ).fetchone()["n"]
        data["voyage"] = {
            "id": row["voyage_id"],
            "vessel_name": row["vessel_name"] or "",
            "voyage_number": row["voyage_number"] or "",
            "carrier": row["carrier"] or "",
            "pol": row["pol"] or "",
            "pod": row["pod"] or "",
            "etd": row["etd"],
            "eta": row["eta"],
            "atd": row["atd"],
            "ata": row["ata"],
            "notes": row["voyage_notes"] or "",
            "origin": row["voyage_origin"],
            "process_count": int(count),
        }
    else:
        data["voyage"] = None
    return data


def _client_id(conn, payload: dict, *, origin: str, now: str, current: dict | None = None) -> str:
    if payload.get("client_id"):
        row = conn.execute("SELECT id FROM clients WHERE id = ?", (payload["client_id"],)).fetchone()
        if row is None:
            raise AppError("Cliente não encontrado.", code="not_found", status=404)
        return payload["client_id"]
    if payload.get("client"):
        if not isinstance(payload["client"], dict):
            raise AppError("Dados do cliente inválidos.")
        data = _read_client(payload["client"], creating=True)
        existing = find_client_by_name(conn, data["legal_name"])
        if existing is not None:
            return existing["id"]
        return insert_client(conn, data, origin=origin, now=now)["id"]
    if current is not None and "client_id" not in payload and "client" not in payload:
        return current["client_id"]
    raise AppError("Cliente é obrigatório.")


def _voyage_id(conn, payload: dict, *, origin: str, now: str, current: dict | None = None):
    has_id = "voyage_id" in payload
    voyage_payload = payload.get("voyage") if "voyage" in payload else None
    if voyage_payload is not None and not isinstance(voyage_payload, dict):
        raise AppError("Dados da viagem inválidos.")
    if has_id and voyage_payload:
        raise AppError("Informe uma viagem existente ou uma nova, não as duas.")
    if has_id:
        voyage_id = payload.get("voyage_id") or None
        if not voyage_id:
            return None
        row = conn.execute("SELECT id FROM voyages WHERE id = ?", (voyage_id,)).fetchone()
        if row is None:
            raise AppError("Viagem não encontrada.", code="not_found", status=404)
        return voyage_id
    if not voyage_payload:
        return current["voyage_id"] if current else None
    if not any(str(voyage_payload.get(key) or "").strip() for key in ("vessel_name", "voyage_number", "carrier", "pol", "pod", "etd", "eta", "atd", "ata")):
        return current["voyage_id"] if current else None
    data = read_voyage(voyage_payload, creating=True)
    existing = find_leg(conn, data)
    if existing is not None:
        fill_voyage_blanks(conn, existing["id"], data, now)
        return existing["id"]
    return insert_voyage(conn, data, origin=origin, now=now)["id"]


def _fields(payload: dict, *, creating: bool, current: dict | None = None) -> dict:
    source = payload or {}

    def raw(key: str, default=None):
        if key in source:
            return source.get(key)
        if current is not None:
            return current.get(key, default)
        return default

    operation = parse_operation(raw("operation_type"), default="import" if creating else None)
    status = parse_process_status(raw("status"), default="Draft" if creating else None)
    responsible = clean_text(raw("responsible", ""), field="Responsável", max_len=120)
    notes = clean_text(raw("notes", ""), field="Observações", max_len=4000, multiline=True)
    hbl = normalize_reference(raw("hbl", ""), field="HBL")
    mbl = normalize_reference(raw("mbl", ""), field="MBL")
    booking = normalize_reference(raw("booking", ""), field="Booking")
    freight_type = parse_freight_type(raw("freight_type"))
    currency = parse_currency(raw("freight_currency", ""))
    amount = parse_money_to_cents(raw("freight_amount"), field="Valor do frete")
    freight_notes = clean_text(raw("freight_notes", ""), field="Observações do frete", max_len=2000, multiline=True)
    if amount is not None and not freight_type:
        raise AppError("Informe se o frete é Prepaid ou Collect.")
    if amount is not None and not currency:
        raise AppError("Informe a moeda do frete, por exemplo USD, EUR ou BRL.")
    return {
        "operation_type": operation,
        "status": status,
        "responsible": responsible,
        "notes": notes,
        "hbl": hbl,
        "mbl": mbl,
        "booking": booking,
        "freight_type": freight_type,
        "freight_currency": currency,
        "freight_amount_cents": amount,
        "freight_notes": freight_notes,
    }


def _snapshot(row) -> dict:
    return {
        "client_id": row["client_id"],
        "voyage_id": row["voyage_id"],
        "operation_type": row["operation_type"],
        "status": row["status"],
        "responsible": row["responsible"] or "",
        "notes": row["notes"] or "",
        "hbl": row["hbl"] or "",
        "mbl": row["mbl"] or "",
        "booking": row["booking"] or "",
        "freight_type": row["freight_type"],
        "freight_currency": row["freight_currency"] or "",
        "freight_amount": cents_to_amount(row["freight_amount_cents"]),
        "freight_notes": row["freight_notes"] or "",
        "closed_at": row["closed_at"],
    }


def _guard_documents(payload: dict, current: dict) -> None:
    changes = []
    for field, label in (("hbl", "HBL"), ("mbl", "MBL")):
        if field not in payload:
            continue
        new_value = normalize_reference(payload.get(field), field=label)
        old_value = current[field] or ""
        if old_value and new_value != old_value:
            changes.append({"field": label, "from": old_value, "to": new_value or "—"})
    if changes and not payload.get("confirm_document_change"):
        raise AppError(
            "HBL ou MBL já informado. Confirme a alteração para continuar.",
            code="document_change_confirmation_required",
            status=409,
            extra={"changes": changes},
        )


def _client_name(conn, client_id: str) -> str:
    row = conn.execute("SELECT legal_name FROM clients WHERE id = ?", (client_id,)).fetchone()
    return row["legal_name"] if row else "—"


def _voyage_label(conn, voyage_id: str | None) -> str:
    if not voyage_id:
        return ""
    row = conn.execute(
        "SELECT vessel_name, voyage_number FROM voyages WHERE id = ?",
        (voyage_id,),
    ).fetchone()
    if row is None:
        return ""
    return f"{row['vessel_name']} / {row['voyage_number']}"


def _freight_label(freight_type, currency, amount) -> str:
    if not freight_type and not amount:
        return "—"
    text = freight_type or "Frete"
    if amount:
        text = f"{text} {currency} {amount}".strip()
    return text


def _write_changes(conn, process_id: str, before: dict, after: dict, now: str, *, imported: bool = False) -> None:
    messages = []
    if before["status"] != after["status"]:
        old = PROCESS_STATUS_LABELS.get(before["status"], before["status"])
        new = PROCESS_STATUS_LABELS.get(after["status"], after["status"])
        messages.append(f"Status alterado de {old} para {new}.")
    for field, label in (("hbl", "HBL"), ("mbl", "MBL"), ("booking", "Booking")):
        if before[field] != after[field]:
            if not before[field]:
                messages.append(f"{label} definido: {after[field]}.")
            elif not after[field]:
                messages.append(f"{label} removido (era {before[field]}).")
            else:
                messages.append(f"{label} alterado de {before[field]} para {after[field]}.")
    if before["client_id"] != after["client_id"]:
        messages.append(f"Cliente alterado para {_client_name(conn, after['client_id'])}.")
    if before["voyage_id"] != after["voyage_id"]:
        if not after["voyage_id"]:
            messages.append("Viagem desvinculada.")
        else:
            messages.append(f"Viagem vinculada: {_voyage_label(conn, after['voyage_id'])}.")
    if before["operation_type"] != after["operation_type"]:
        messages.append(
            "Tipo de operação alterado para "
            + OPERATION_LABELS.get(after["operation_type"], after["operation_type"])
            + "."
        )
    if before["responsible"] != after["responsible"]:
        messages.append(
            f"Responsável alterado para {after['responsible']}." if after["responsible"] else "Responsável removido."
        )
    before_freight = _freight_label(before["freight_type"], before["freight_currency"], before["freight_amount"])
    after_freight = _freight_label(after["freight_type"], after["freight_currency"], after["freight_amount"])
    if before_freight != after_freight or before["freight_notes"] != after["freight_notes"]:
        messages.append(f"Frete alterado para {after_freight}.")
    if before["notes"] != after["notes"]:
        messages.append("Observações atualizadas.")
    if imported and not messages:
        messages.append("Processo atualizado pela importação.")
    event = "import" if imported else "updated"
    for message in messages:
        add_history(conn, process_id, event, message, now)


def _insert_row(conn, *, process_id: str, code: str, client_id: str, voyage_id, fields: dict, origin: str, now: str) -> None:
    closed_at = now if fields["status"] == "Closed" else None
    conn.execute(
        """
        INSERT INTO processes (
            id, code, client_id, operation_type, status, responsible, notes, hbl, mbl, booking,
            voyage_id, freight_type, freight_currency, freight_amount_cents, freight_notes,
            origin, closed_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            process_id,
            code,
            client_id,
            fields["operation_type"],
            fields["status"],
            fields["responsible"],
            fields["notes"],
            fields["hbl"],
            fields["mbl"],
            fields["booking"],
            voyage_id,
            fields["freight_type"],
            fields["freight_currency"],
            fields["freight_amount_cents"],
            fields["freight_notes"],
            origin,
            closed_at,
            now,
            now,
        ),
    )


def create_process(store: Store, payload: dict, *, origin: str = "user") -> dict:
    now = store.now_iso()
    with store.session() as conn:
        client_id = _client_id(conn, payload, origin=origin, now=now)
        voyage_id = _voyage_id(conn, payload, origin=origin, now=now)
        fields = _fields(payload, creating=True)
        code = allocate_code(conn, store.clock().year)
        process_id = new_id()
        _insert_row(
            conn,
            process_id=process_id,
            code=code,
            client_id=client_id,
            voyage_id=voyage_id,
            fields=fields,
            origin=origin,
            now=now,
        )
        add_history(conn, process_id, "created", "Processo criado.", now)
        if voyage_id:
            add_history(conn, process_id, "voyage", f"Viagem vinculada: {_voyage_label(conn, voyage_id)}.", now)
        containers = payload.get("containers") or []
        if not isinstance(containers, list):
            raise AppError("A lista de containers é inválida.")
        for container in containers:
            if not isinstance(container, dict):
                raise AppError("Dados do container inválidos.")
            insert_container(conn, process_id, container, now=now)
        return load_detail(conn, process_id, store)


def update_process(store: Store, key: str, payload: dict) -> dict:
    now = store.now_iso()
    with store.session() as conn:
        row = require_process(conn, key)
        current = _snapshot(row)
        _guard_documents(payload, current)
        client_id = _client_id(conn, payload, origin=row["origin"], now=now, current=current)
        voyage_id = _voyage_id(conn, payload, origin=row["origin"], now=now, current=current)
        fields = _fields(payload, creating=False, current=current)
        closed_at = current["closed_at"]
        if fields["status"] == "Closed" and current["status"] != "Closed":
            closed_at = now
        elif fields["status"] != "Closed":
            closed_at = None
        conn.execute(
            """
            UPDATE processes
            SET client_id = ?, operation_type = ?, status = ?, responsible = ?, notes = ?,
                hbl = ?, mbl = ?, booking = ?, voyage_id = ?, freight_type = ?, freight_currency = ?,
                freight_amount_cents = ?, freight_notes = ?, closed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                client_id,
                fields["operation_type"],
                fields["status"],
                fields["responsible"],
                fields["notes"],
                fields["hbl"],
                fields["mbl"],
                fields["booking"],
                voyage_id,
                fields["freight_type"],
                fields["freight_currency"],
                fields["freight_amount_cents"],
                fields["freight_notes"],
                closed_at,
                now,
                row["id"],
            ),
        )
        updated = require_process(conn, row["id"])
        _write_changes(conn, row["id"], current, _snapshot(updated), now)
        return load_detail(conn, row["id"], store)


def get_process(store: Store, key: str) -> dict:
    with store.session() as conn:
        row = require_process(conn, key)
        return load_detail(conn, row["id"], store)


def duplicate_process(store: Store, key: str) -> dict:
    now = store.now_iso()
    with store.session() as conn:
        source = require_process(conn, key)
        code = allocate_code(conn, store.clock().year)
        process_id = new_id()
        fields = {
            "operation_type": source["operation_type"],
            "status": "Draft",
            "responsible": source["responsible"],
            "notes": source["notes"],
            "hbl": "",
            "mbl": "",
            "booking": "",
            "freight_type": source["freight_type"],
            "freight_currency": source["freight_currency"],
            "freight_amount_cents": source["freight_amount_cents"],
            "freight_notes": source["freight_notes"],
        }
        _insert_row(
            conn,
            process_id=process_id,
            code=code,
            client_id=source["client_id"],
            voyage_id=source["voyage_id"],
            fields=fields,
            origin="user",
            now=now,
        )
        add_history(conn, process_id, "duplicated", f"Processo duplicado a partir de {source['code']}.", now)
        add_history(conn, source["id"], "duplicated", f"Processo duplicado para {code}.", now)
        conn.execute("UPDATE processes SET updated_at = ? WHERE id = ?", (now, source["id"]))
        return load_detail(conn, process_id, store)


def close_process(store: Store, key: str) -> dict:
    now = store.now_iso()
    with store.session() as conn:
        row = require_process(conn, key)
        if row["status"] == "Closed":
            return load_detail(conn, row["id"], store)
        conn.execute(
            "UPDATE processes SET status = 'Closed', closed_at = ?, updated_at = ? WHERE id = ?",
            (now, now, row["id"]),
        )
        add_history(conn, row["id"], "closed", "Processo encerrado.", now)
        return load_detail(conn, row["id"], store)
