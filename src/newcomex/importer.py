from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook

from newcomex.clients import _read_client, find_client_by_name, insert_client
from newcomex.constants import CONTAINER_TYPE_LABELS
from newcomex.containers import insert_container
from newcomex.db import Store, add_history, allocate_code, ensure_counter_at_least, new_id
from newcomex.errors import AppError
from newcomex.processes import _insert_row, _snapshot, _write_changes
from newcomex.validate import (
    clean_text,
    fold,
    normalize_container_number,
    normalize_reference,
    parse_currency,
    parse_date,
    parse_freight_cell,
    parse_freight_type,
    parse_money_to_cents,
    parse_operation,
    parse_process_code,
    parse_process_status,
    split_container_numbers,
)
from newcomex.voyages import fill_voyage_blanks, find_leg, insert_voyage, read_voyage

HEADER_MAP = {
    "processo": "code",
    "process": "code",
    "codigo": "code",
    "cliente": "client",
    "razao social": "client",
    "hbl": "hbl",
    "bl house": "hbl",
    "house bl": "hbl",
    "mbl": "mbl",
    "bl master": "mbl",
    "master bl": "mbl",
    "booking": "booking",
    "navio": "vessel",
    "vessel": "vessel",
    "voyage": "voyage",
    "viagem": "voyage",
    "pol": "pol",
    "porto de origem": "pol",
    "porto origem": "pol",
    "pod": "pod",
    "porto de destino": "pod",
    "porto destino": "pod",
    "etd": "etd",
    "eta": "eta",
    "atd": "atd",
    "ata": "ata",
    "container": "container",
    "containers": "container",
    "conteiner": "container",
    "nr container": "container",
    "n container": "container",
    "numero container": "container",
    "container number": "container",
    "freight": "freight",
    "frete": "freight",
    "status": "status",
    "moeda": "currency",
    "currency": "currency",
    "valor": "amount",
    "valor do frete": "amount",
    "tipo": "operation_type",
    "tipo de operacao": "operation_type",
    "operacao": "operation_type",
    "responsavel": "responsible",
    "carrier": "carrier",
    "armador": "carrier",
}

TEMPLATE_HEADERS = [
    "Processo",
    "Cliente",
    "HBL",
    "MBL",
    "Booking",
    "Navio",
    "Voyage",
    "Carrier",
    "POL",
    "POD",
    "ETD",
    "ETA",
    "Container",
    "Freight",
    "Moeda",
    "Valor",
    "Status",
    "Tipo",
    "Responsável",
]


def _header_key(value) -> str:
    # º/° saem antes do fold: NFKD transforma "Nº" em "No" e o cabeçalho deixa de casar.
    text = str(value or "").replace("º", " ").replace("°", " ")
    return re.sub(r"[^a-z0-9]+", " ", fold(text)).strip()


def _decode_csv(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise AppError("Não consegui ler o texto do CSV.")


def read_table(filename: str, content: bytes) -> list[list]:
    if len(content) > 15 * 1024 * 1024:
        raise AppError("Arquivo grande demais para importação. O limite é 15 MB.")
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".xls":
        raise AppError("Salve a planilha como XLSX ou CSV.")
    if suffix not in {".xlsx", ".csv"}:
        suffix = ".xlsx" if content[:2] == b"PK" else ".csv"
    if suffix == ".xlsx":
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:
            raise AppError("Não consegui abrir a planilha XLSX.") from exc
        sheet = workbook.active
        rows = [list(row) for row in sheet.iter_rows(values_only=True)]
        workbook.close()
    else:
        text = _decode_csv(content)
        first = text.splitlines()[0] if text.splitlines() else ""
        delimiter = ";" if first.count(";") > first.count(",") else ","
        rows = [list(row) for row in csv.reader(io.StringIO(text), delimiter=delimiter)]
    if len(rows) > 5001:
        raise AppError("A planilha tem linhas demais. Divida em arquivos de até 5.000 linhas.")
    return rows


def _group_rows(table: list[list]) -> tuple[list[dict], list[str]]:
    if not table:
        raise AppError("A planilha está vazia.")
    mapping = []
    recognized: list[str] = []
    for cell in table[0]:
        field = HEADER_MAP.get(_header_key(cell))
        mapping.append(field)
        if field and field not in recognized:
            recognized.append(field)
    if "client" not in recognized and "code" not in recognized:
        raise AppError(
            "Não reconheci as colunas. A primeira linha precisa ter pelo menos Processo ou Cliente."
        )
    groups: list[dict] = []
    index: dict[str, dict] = {}
    for line_no, row in enumerate(table[1:], start=2):
        if not row or all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        record = {}
        for position, field in enumerate(mapping):
            if not field or position >= len(row):
                continue
            value = row[position]
            if value is None or str(value).strip() == "":
                continue
            record[field] = value
        if not record:
            continue
        code = str(record.get("code") or "").strip().upper()
        key = code or f"new:{line_no}"
        if key not in index:
            bucket = {"key": key, "lines": [], "fields": {}, "containers": [], "conflicts": []}
            index[key] = bucket
            groups.append(bucket)
        bucket = index[key]
        bucket["lines"].append(line_no)
        for field, value in record.items():
            if field == "container":
                bucket["containers"].extend(split_container_numbers(value))
                continue
            if field not in bucket["fields"]:
                bucket["fields"][field] = value
                continue
            old = bucket["fields"][field]
            if fold(str(old)) != fold(str(value)):
                bucket["conflicts"].append(field)
    return groups, recognized


def _blank_process() -> dict:
    return {
        "code": "",
        "client_name": "",
        "operation_type": "import",
        "status": "Draft",
        "responsible": "",
        "hbl": "",
        "mbl": "",
        "booking": "",
        "freight_type": None,
        "freight_currency": "",
        "freight_amount": None,
        "vessel_name": "",
        "voyage_number": "",
        "carrier": "",
        "pol": "",
        "pod": "",
        "etd": None,
        "eta": None,
        "atd": None,
        "ata": None,
        "containers": [],
        "present": [],
    }


def _capture(process: dict, errors: list[str], present: str, parser, value, field: str) -> None:
    try:
        process[field] = parser(value)
        if present not in process["present"]:
            process["present"].append(present)
    except AppError as exc:
        errors.append(exc.message)


def interpret_group(group: dict) -> dict:
    process = _blank_process()
    errors: list[str] = []
    warnings: list[str] = []
    fields = group["fields"]
    if group["conflicts"]:
        errors.append("A planilha traz valores diferentes para o mesmo processo. Revise as linhas repetidas.")
    if "code" in fields:
        _capture(process, errors, "code", lambda value: parse_process_code(value), fields["code"], "code")
    if "client" in fields:
        _capture(
            process,
            errors,
            "client",
            lambda value: clean_text(value, field="Cliente", max_len=200, required=True),
            fields["client"],
            "client_name",
        )
    if "operation_type" in fields:
        _capture(process, errors, "operation_type", lambda value: parse_operation(value, default=None), fields["operation_type"], "operation_type")
    if "status" in fields:
        _capture(process, errors, "status", lambda value: parse_process_status(value), fields["status"], "status")
    if "responsible" in fields:
        _capture(
            process,
            errors,
            "responsible",
            lambda value: clean_text(value, field="Responsável", max_len=120),
            fields["responsible"],
            "responsible",
        )
    for source, target, label in (("hbl", "hbl", "HBL"), ("mbl", "mbl", "MBL"), ("booking", "booking", "Booking")):
        if source in fields:
            _capture(
                process,
                errors,
                source,
                lambda value, label=label: normalize_reference(value, field=label),
                fields[source],
                target,
            )
    freight_type = None
    currency = ""
    amount = None
    if "freight" in fields:
        process["present"].append("freight")
        try:
            freight_type, currency, amount = parse_freight_cell(fields["freight"])
        except AppError as exc:
            errors.append(exc.message)
    if "currency" in fields:
        process["present"].append("currency")
        try:
            parsed = parse_currency(fields["currency"], required=True)
            if parsed:
                currency = parsed
        except AppError as exc:
            errors.append(exc.message)
    if "amount" in fields:
        process["present"].append("amount")
        try:
            amount = parse_money_to_cents(fields["amount"], field="Valor do frete")
        except AppError as exc:
            errors.append(exc.message)
    if any(item in process["present"] for item in ("freight", "currency", "amount")):
        process["freight_type"] = freight_type
        process["freight_currency"] = currency
        process["freight_amount"] = None if amount is None else f"{amount / 100:.2f}"
    text_limits = {
        "vessel": ("vessel_name", "Navio", 120, False),
        "voyage": ("voyage_number", "Voyage", 40, True),
        "carrier": ("carrier", "Carrier", 80, False),
        "pol": ("pol", "POL", 80, False),
        "pod": ("pod", "POD", 80, False),
    }
    for source, (target, label, limit, upper) in text_limits.items():
        if source in fields:
            _capture(
                process,
                errors,
                source,
                lambda value, label=label, limit=limit, upper=upper: clean_text(
                    value, field=label, max_len=limit, uppercase=upper
                ),
                fields[source],
                target,
            )
    for source, target, label in (("etd", "etd", "ETD"), ("eta", "eta", "ETA"), ("atd", "atd", "ATD"), ("ata", "ata", "ATA")):
        if source in fields:
            _capture(process, errors, source, lambda value, label=label: parse_date(value, field=label), fields[source], target)
    numbers = []
    if group["containers"]:
        process["present"].append("containers")
        for raw_number in group["containers"]:
            try:
                number = normalize_container_number(raw_number)
            except AppError as exc:
                errors.append(exc.message)
                continue
            if number not in numbers:
                numbers.append(number)
        if numbers:
            warnings.append(
                "Container importado como tipo "
                + CONTAINER_TYPE_LABELS["Other"]
                + ". Ajuste o tipo no processo, se precisar."
            )
    process["containers"] = numbers
    return {"process": process, "errors": errors, "warnings": warnings, "lines": group["lines"], "key": group["key"]}


def assess(conn, draft: dict) -> dict:
    process = draft["process"]
    errors = list(draft.get("errors") or [])
    warnings = list(draft.get("warnings") or [])
    present = set(process.get("present") or [])
    code = process.get("code") or ""
    existing = None
    if code and not any("Código de processo" in error for error in errors):
        existing = conn.execute("SELECT * FROM processes WHERE code = ?", (code,)).fetchone()
    action = "update" if existing is not None else "create"
    if "client" in present:
        if not process.get("client_name"):
            errors.append("Cliente é obrigatório.")
        elif find_client_by_name(conn, process["client_name"]) is None:
            warnings.append("Cliente novo será cadastrado.")
    elif existing is None:
        errors.append("Cliente é obrigatório.")
    if existing is not None and "hbl" in present:
        new_hbl = process.get("hbl") or ""
        old_hbl = existing["hbl"] or ""
        if old_hbl and new_hbl != old_hbl:
            warnings.append(f"HBL será alterado de {old_hbl} para {new_hbl or '—'}.")
    if existing is not None and "mbl" in present:
        new_mbl = process.get("mbl") or ""
        old_mbl = existing["mbl"] or ""
        if old_mbl and new_mbl != old_mbl:
            warnings.append(f"MBL será alterado de {old_mbl} para {new_mbl or '—'}.")
    voyage_bits = {"vessel", "voyage", "pol", "pod", "etd", "eta", "atd", "ata", "carrier"}
    if present & voyage_bits:
        if not process.get("vessel_name") or not process.get("voyage_number"):
            errors.append("Navio e voyage são obrigatórios quando a planilha traz dados de embarque.")
        else:
            try:
                data = read_voyage(
                    {
                        "vessel_name": process.get("vessel_name"),
                        "voyage_number": process.get("voyage_number"),
                        "carrier": process.get("carrier") or "",
                        "pol": process.get("pol") or "",
                        "pod": process.get("pod") or "",
                        "etd": process.get("etd"),
                        "eta": process.get("eta"),
                        "atd": process.get("atd"),
                        "ata": process.get("ata"),
                    },
                    creating=True,
                )
                if find_leg(conn, data) is not None:
                    warnings.append("A viagem existente será reutilizada. Datas que já estavam preenchidas não mudam.")
                else:
                    warnings.append("Uma viagem nova será cadastrada.")
            except AppError as exc:
                errors.append(exc.message)
    amount = process.get("freight_amount")
    freight_type = process.get("freight_type")
    currency = process.get("freight_currency") or ""
    if amount and not freight_type and not (existing and existing["freight_type"]):
        errors.append("Informe se o frete é Prepaid ou Collect.")
    if amount and not currency and not (existing and existing["freight_currency"]):
        errors.append("Informe a moeda do frete, por exemplo USD, EUR ou BRL.")
    if existing is not None and process.get("containers"):
        for number in process["containers"]:
            found = conn.execute(
                "SELECT 1 FROM containers WHERE process_id = ? AND number_norm = ?",
                (existing["id"], number),
            ).fetchone()
            if found:
                warnings.append(f"Container {number} já está no processo.")
    if errors:
        action = "error"
    return {
        "key": draft.get("key") or code or "",
        "lines": draft.get("lines") or [],
        "action": action,
        "errors": errors,
        "warnings": warnings,
        "process": process,
    }


def preview(store: Store, filename: str, content: bytes) -> dict:
    groups, recognized = _group_rows(read_table(filename, content))
    items = []
    with store.session() as conn:
        for group in groups:
            items.append(assess(conn, interpret_group(group)))
    summary = {
        "create": sum(1 for item in items if item["action"] == "create"),
        "update": sum(1 for item in items if item["action"] == "update"),
        "error": sum(1 for item in items if item["action"] == "error"),
    }
    message = ""
    if not items:
        message = "Nenhuma linha de dados encontrada."
    return {"items": items, "summary": summary, "recognized_columns": recognized, "message": message}


def _sanitize(process: dict) -> dict:
    present = set(process.get("present") or [])
    clean = dict(process)
    clean["present"] = list(present)
    if "hbl" in present:
        clean["hbl"] = normalize_reference(process.get("hbl"), field="HBL")
    if "mbl" in present:
        clean["mbl"] = normalize_reference(process.get("mbl"), field="MBL")
    if "booking" in present:
        clean["booking"] = normalize_reference(process.get("booking"), field="Booking")
    if "status" in present:
        clean["status"] = parse_process_status(process.get("status"))
    if "operation_type" in present:
        clean["operation_type"] = parse_operation(process.get("operation_type"), default=None)
    if "client" in present:
        clean["client_name"] = clean_text(process.get("client_name"), field="Cliente", max_len=200, required=True)
    if present & {"freight", "currency", "amount"}:
        clean["freight_type"] = parse_freight_type(process.get("freight_type")) if process.get("freight_type") else None
        clean["freight_currency"] = parse_currency(process.get("freight_currency") or "")
        cents = parse_money_to_cents(process.get("freight_amount"))
        clean["freight_amount"] = None if cents is None else f"{cents / 100:.2f}"
    numbers = []
    for number in process.get("containers") or []:
        normalized = normalize_container_number(number)
        if normalized not in numbers:
            numbers.append(normalized)
    clean["containers"] = numbers
    return clean


def _apply(conn, store: Store, item: dict) -> tuple[str, str]:
    process = _sanitize(item["process"])
    checked = assess(conn, {"process": process, "errors": [], "warnings": [], "lines": item.get("lines") or [], "key": item.get("key")})
    if checked["action"] == "error":
        raise AppError("Não importei nada. " + " ".join(checked["errors"]))
    process = checked["process"]
    present = set(process.get("present") or [])
    now = store.now_iso()
    code = process.get("code") or ""
    existing = conn.execute("SELECT * FROM processes WHERE code = ?", (code,)).fetchone() if code else None
    if "client" in present:
        client_row = find_client_by_name(conn, process["client_name"])
        if client_row is None:
            client_id = insert_client(
                conn,
                _read_client({"legal_name": process["client_name"]}, creating=True),
                origin="import",
                now=now,
            )["id"]
        else:
            client_id = client_row["id"]
    elif existing is not None:
        client_id = existing["client_id"]
    else:
        raise AppError("Cliente é obrigatório.")
    if existing is not None:
        voyage_id = existing["voyage_id"]
    else:
        voyage_id = None
    if present & {"vessel", "voyage", "pol", "pod", "etd", "eta", "atd", "ata", "carrier"}:
        data = read_voyage(
            {
                "vessel_name": process.get("vessel_name"),
                "voyage_number": process.get("voyage_number"),
                "carrier": process.get("carrier") or "",
                "pol": process.get("pol") or "",
                "pod": process.get("pod") or "",
                "etd": process.get("etd"),
                "eta": process.get("eta"),
                "atd": process.get("atd"),
                "ata": process.get("ata"),
            },
            creating=True,
        )
        leg = find_leg(conn, data)
        if leg is None:
            voyage_id = insert_voyage(conn, data, origin="import", now=now)["id"]
        else:
            fill_voyage_blanks(conn, leg["id"], data, now)
            voyage_id = leg["id"]
    if existing is None:
        if code:
            ensure_counter_at_least(conn, code)
        else:
            code = allocate_code(conn, store.clock().year)
        fields = {
            "operation_type": process.get("operation_type") or "import",
            "status": process.get("status") or "Draft",
            "responsible": process.get("responsible") or "",
            "notes": "",
            "hbl": process.get("hbl") or "",
            "mbl": process.get("mbl") or "",
            "booking": process.get("booking") or "",
            "freight_type": process.get("freight_type"),
            "freight_currency": process.get("freight_currency") or "",
            "freight_amount_cents": parse_money_to_cents(process.get("freight_amount")),
            "freight_notes": "",
        }
        if fields["freight_amount_cents"] is not None and not fields["freight_type"]:
            raise AppError("Informe se o frete é Prepaid ou Collect.")
        if fields["freight_amount_cents"] is not None and not fields["freight_currency"]:
            raise AppError("Informe a moeda do frete.")
        process_id = new_id()
        _insert_row(
            conn,
            process_id=process_id,
            code=code,
            client_id=client_id,
            voyage_id=voyage_id,
            fields=fields,
            origin="import",
            now=now,
        )
        add_history(conn, process_id, "import", "Processo criado pela importação.", now)
        action = "create"
    else:
        before = _snapshot(existing)
        status = process["status"] if "status" in present else existing["status"]
        closed_at = existing["closed_at"]
        if status == "Closed" and existing["status"] != "Closed":
            closed_at = now
        elif status != "Closed":
            closed_at = None if "status" in present else existing["closed_at"]
        freight_type = process["freight_type"] if "freight" in present and process.get("freight_type") else existing["freight_type"]
        if "freight" in present and process.get("freight_type"):
            freight_type = process["freight_type"]
        currency = existing["freight_currency"] or ""
        if process.get("freight_currency"):
            currency = process["freight_currency"]
        amount = existing["freight_amount_cents"]
        if "amount" in present or ("freight" in present and process.get("freight_amount")):
            amount = parse_money_to_cents(process.get("freight_amount"))
        conn.execute(
            """
            UPDATE processes
            SET client_id = ?,
                operation_type = ?,
                status = ?,
                responsible = ?,
                hbl = ?,
                mbl = ?,
                booking = ?,
                voyage_id = ?,
                freight_type = ?,
                freight_currency = ?,
                freight_amount_cents = ?,
                closed_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                client_id,
                process["operation_type"] if "operation_type" in present else existing["operation_type"],
                status,
                process["responsible"] if "responsible" in present else existing["responsible"],
                process["hbl"] if "hbl" in present else existing["hbl"],
                process["mbl"] if "mbl" in present else existing["mbl"],
                process["booking"] if "booking" in present else existing["booking"],
                voyage_id,
                freight_type,
                currency,
                amount,
                closed_at,
                now,
                existing["id"],
            ),
        )
        updated = conn.execute("SELECT * FROM processes WHERE id = ?", (existing["id"],)).fetchone()
        _write_changes(conn, existing["id"], before, _snapshot(updated), now, imported=True)
        process_id = existing["id"]
        code = existing["code"]
        action = "update"
    for number in process.get("containers") or []:
        found = conn.execute(
            "SELECT 1 FROM containers WHERE process_id = ? AND number_norm = ?",
            (process_id, number),
        ).fetchone()
        if found:
            continue
        insert_container(
            conn,
            process_id,
            {"number": number, "type": "Other", "status": "Booked"},
            now=now,
        )
    return code, action


def commit(store: Store, items: list) -> dict:
    if not isinstance(items, list) or not items:
        raise AppError("Nada para importar.")
    selectable = [item for item in items if isinstance(item, dict) and item.get("action") != "error"]
    if not selectable:
        raise AppError("Não há linhas válidas para importar.")
    created = 0
    updated = 0
    codes: list[str] = []
    with store.session() as conn:
        for item in selectable:
            if "process" not in item:
                raise AppError("Dados de importação inválidos.")
            code, action = _apply(conn, store, item)
            codes.append(code)
            if action == "create":
                created += 1
            else:
                updated += 1
    return {"created": created, "updated": updated, "codes": codes}


def template_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Processos"
    from openpyxl.styles import Font

    sheet.append(TEMPLATE_HEADERS)
    sheet.auto_filter.ref = "A1:S1"
    sheet.freeze_panes = "A2"
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 18
    help_sheet = workbook.create_sheet("Instrucoes")
    help_sheet["A1"] = "Como preencher"
    lines = [
        "Use a primeira linha como cabeçalho. Não mude os nomes das colunas.",
        "Processo pode ficar vazio para criar um código novo, ou repetir PROC-AAAA-0001 para atualizar.",
        "Várias linhas com o mesmo processo somam containers.",
        "Freight aceita Prepaid ou Collect. Moeda: USD, EUR ou BRL. Valor usa vírgula ou ponto.",
        "Datas: AAAA-MM-DD ou DD/MM/AAAA.",
        "Status: Rascunho, Reservado, Embarcado, Em trânsito, Chegou, Liberado, Entregue ou Encerrado.",
        "Tipo: Importação ou Exportação.",
        "Container: 4 letras e 7 números, com dígito verificador.",
        "A importação só grava depois da pré-visualização.",
    ]
    for index, line in enumerate(lines, start=3):
        help_sheet[f"A{index}"] = line
    help_sheet.column_dimensions["A"].width = 110
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
