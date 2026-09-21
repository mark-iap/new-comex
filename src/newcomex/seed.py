from __future__ import annotations

import shutil
from datetime import date, timedelta

from newcomex.clients import create_client
from newcomex.db import Store
from newcomex.documents import add_document
from newcomex.processes import create_process
from newcomex.tasks import add_task
from newcomex.validate import cnpj_from_base, container_with_check_digit
from newcomex.voyages import create_voyage


def _day(store: Store, offset: int) -> str:
    return (date.fromisoformat(store.today()) + timedelta(days=offset)).isoformat()


def _pdf(lines: list[str]) -> bytes:
    commands = ["BT", "/F1 12 Tf", "72 760 Td"]
    for index, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if index:
            commands.append("0 -16 Td")
        commands.append(f"({escaped}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1", "replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode())
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        f"trailer<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )
    return bytes(output)


def load_demo(store: Store) -> dict:
    with store.session() as conn:
        existing = conn.execute("SELECT COUNT(*) AS n FROM processes WHERE origin = 'demo'").fetchone()["n"]
    if existing:
        return {"loaded": False, "message": "Os dados de demonstração já estão carregados."}
    try:
        _load(store)
    except Exception:
        clear_demo(store)
        raise
    return {"loaded": True, "message": "Dados de demonstração carregados."}


def clear_demo(store: Store) -> dict:
    with store.session() as conn:
        documents = conn.execute(
            """
            SELECT d.relative_path
            FROM documents d
            JOIN processes p ON p.id = d.process_id
            WHERE p.origin = 'demo'
            """
        ).fetchall()
        codes = [
            row["code"]
            for row in conn.execute("SELECT code FROM processes WHERE origin = 'demo'").fetchall()
        ]
        paths = [row["relative_path"] for row in documents]
        conn.execute("DELETE FROM processes WHERE origin = 'demo'")
        conn.execute(
            """
            DELETE FROM clients
            WHERE origin = 'demo'
              AND id NOT IN (SELECT client_id FROM processes)
            """
        )
        conn.execute(
            """
            DELETE FROM voyages
            WHERE origin = 'demo'
              AND id NOT IN (SELECT voyage_id FROM processes WHERE voyage_id IS NOT NULL)
            """
        )
    for relative in paths:
        path = store.resolve_storage(relative)
        if path.exists():
            path.unlink()
    for code in codes:
        folder = store.data_dir / "processes" / code
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
    return {"cleared": True, "message": "Dados de demonstração removidos. Os cadastros reais foram mantidos."}


def _load(store: Store) -> None:
    alfa = create_client(
        store,
        {
            "legal_name": "Alfa Importadora Ltda",
            "trade_name": "Alfa",
            "tax_id": cnpj_from_base("104583720001"),
            "contact_name": "Marina Alves",
            "email": "marina@alfa.example",
            "phone": "(13) 3200-1000",
            "notes": "Importador habitual em Santos.",
        },
        origin="demo",
    )
    beta = create_client(
        store,
        {
            "legal_name": "Beta Alimentos S.A.",
            "trade_name": "Beta",
            "tax_id": cnpj_from_base("208471650001"),
            "contact_name": "Paulo Nunes",
            "email": "paulo@beta.example",
            "phone": "(41) 3300-2000",
        },
        origin="demo",
    )
    costa = create_client(
        store,
        {
            "legal_name": "Costa Lima Exportação Ltda",
            "trade_name": "Costa Lima",
            "tax_id": cnpj_from_base("315902840001"),
            "contact_name": "Rita Gomes",
            "email": "rita@costalima.example",
            "phone": "(13) 3400-3000",
        },
        origin="demo",
    )
    norte = create_client(
        store,
        {
            "legal_name": "Norte Azul Comércio Exterior Ltda",
            "trade_name": "Norte Azul",
            "tax_id": cnpj_from_base("472618930001"),
            "contact_name": "Marina Alves",
            "email": "ops@norteazul.example",
            "phone": "(21) 3500-4000",
        },
        origin="demo",
    )

    def voyage(**payload):
        return create_voyage(store, payload, origin="demo")

    msc = voyage(
        vessel_name="MSC Example",
        voyage_number="026W",
        carrier="MSC",
        pol="Shanghai",
        pod="Santos",
        etd=_day(store, -18),
        eta=_day(store, 3),
        atd=_day(store, -18),
    )
    maersk = voyage(
        vessel_name="Maersk Lince",
        voyage_number="118E",
        carrier="Maersk",
        pol="Ningbo",
        pod="Paranaguá",
        etd=_day(store, -20),
        eta=_day(store, 0),
        atd=_day(store, -20),
    )
    ever = voyage(
        vessel_name="Ever Modest",
        voyage_number="009E",
        carrier="Evergreen",
        pol="Santos",
        pod="Hamburg",
        etd=_day(store, -2),
        eta=_day(store, 5),
        atd=_day(store, -2),
    )
    cma = voyage(
        vessel_name="CMA CGM Brasil",
        voyage_number="042W",
        carrier="CMA CGM",
        pol="Rotterdam",
        pod="Rio de Janeiro",
        etd=_day(store, -1),
        eta=_day(store, 12),
    )
    hmm = voyage(
        vessel_name="HMM Horizon",
        voyage_number="331N",
        carrier="HMM",
        pol="Busan",
        pod="Navegantes",
        etd=_day(store, -30),
        eta=_day(store, -4),
        atd=_day(store, -30),
        ata=_day(store, -3),
    )
    closed_voyage = voyage(
        vessel_name="MSC Example",
        voyage_number="018W",
        carrier="MSC",
        pol="Shanghai",
        pod="Santos",
        etd=_day(store, -40),
        eta=_day(store, -20),
        atd=_day(store, -40),
        ata=_day(store, -18),
    )
    later = voyage(
        vessel_name="MSC Example",
        voyage_number="031W",
        carrier="MSC",
        pol="Shanghai",
        pod="Santos",
        etd=_day(store, -12),
        eta=_day(store, 10),
        atd=_day(store, -12),
    )

    def box(base: str) -> str:
        return container_with_check_digit(base)

    first = create_process(
        store,
        {
            "client_id": alfa["id"],
            "operation_type": "import",
            "status": "In Transit",
            "responsible": "Marina Alves",
            "hbl": "ABLH260001",
            "mbl": "MBL260001",
            "booking": "EBKG260001",
            "voyage_id": msc["id"],
            "freight_type": "Prepaid",
            "freight_currency": "USD",
            "freight_amount": "1850.00",
            "freight_notes": "All in, sem THC no destino.",
            "notes": "Dois containers de peça automotiva.",
            "containers": [
                {
                    "number": box("MSCU100001"),
                    "type": "40HC",
                    "weight_kg": "18340",
                    "volume_cbm": "55.2",
                    "seal": "SL001",
                    "status": "On Water",
                },
                {
                    "number": box("MSCU100002"),
                    "type": "40HC",
                    "weight_kg": "22110",
                    "volume_cbm": "67.4",
                    "seal": "SL002",
                    "status": "On Water",
                },
            ],
        },
        origin="demo",
    )
    add_task(
        store,
        first["code"],
        {
            "title": "Enviar Arrival Notice",
            "description": "Avisar o cliente três dias antes da ETA.",
            "responsible": "Marina Alves",
            "due_date": _day(store, 1),
            "status": "Open",
        },
    )
    add_task(
        store,
        first["code"],
        {
            "title": "Confirmar booking",
            "status": "Done",
            "responsible": "Marina Alves",
        },
    )
    add_document(
        store,
        first["code"],
        filename="arrival-notice.pdf",
        content=_pdf(
            [
                "New Comex",
                "Arrival Notice",
                first["code"],
                "HBL ABLH260001",
                "MBL MBL260001",
                "MSC Example / 026W",
                "Shanghai -> Santos",
            ]
        ),
        doc_type="Arrival Notice",
        notes="Arquivo de demonstração.",
        name="Arrival Notice",
    )

    second = create_process(
        store,
        {
            "client_id": beta["id"],
            "operation_type": "import",
            "status": "In Transit",
            "responsible": "Paulo Nunes",
            "hbl": "BETH260014",
            "mbl": "MAEU448821",
            "booking": "BKNG118E",
            "voyage_id": maersk["id"],
            "freight_type": "Collect",
            "freight_currency": "USD",
            "freight_amount": "2400.00",
            "containers": [
                {
                    "number": box("MAEU200001"),
                    "type": "40GP",
                    "weight_kg": "19880",
                    "volume_cbm": "48",
                    "seal": "ML118",
                    "status": "On Water",
                }
            ],
        },
        origin="demo",
    )
    add_task(
        store,
        second["code"],
        {
            "title": "Invoice pendente",
            "description": "Comercial invoice ainda não chegou do shipper.",
            "responsible": "Paulo Nunes",
            "due_date": _day(store, 0),
            "status": "Open",
        },
    )

    third = create_process(
        store,
        {
            "client_id": costa["id"],
            "operation_type": "export",
            "status": "Shipped",
            "responsible": "Rita Gomes",
            "hbl": "CLH260077",
            "mbl": "EGLV009331",
            "booking": "EXP009E",
            "voyage_id": ever["id"],
            "freight_type": "Prepaid",
            "freight_currency": "EUR",
            "freight_amount": "980.00",
            "containers": [
                {
                    "number": box("TGBU300001"),
                    "type": "40HC",
                    "weight_kg": "15400",
                    "volume_cbm": "60",
                    "seal": "CL009",
                    "status": "Loaded",
                }
            ],
        },
        origin="demo",
    )
    add_task(
        store,
        third["code"],
        {
            "title": "HBL aguardando aprovação",
            "responsible": "Rita Gomes",
            "due_date": _day(store, 2),
            "status": "In Progress",
        },
    )

    create_process(
        store,
        {
            "client_id": norte["id"],
            "operation_type": "import",
            "status": "Booked",
            "responsible": "Marina Alves",
            "hbl": "NAH260210",
            "mbl": "CMDU042110",
            "booking": "CMA042W",
            "voyage_id": cma["id"],
            "freight_type": "Prepaid",
            "freight_currency": "USD",
            "freight_amount": "1320.00",
            "containers": [
                {
                    "number": box("CMAU400001"),
                    "type": "20GP",
                    "weight_kg": "8200",
                    "volume_cbm": "22",
                    "seal": "NA042",
                    "status": "Booked",
                }
            ],
        },
        origin="demo",
    )

    arrived = create_process(
        store,
        {
            "client_id": alfa["id"],
            "operation_type": "import",
            "status": "Arrived",
            "responsible": "Marina Alves",
            "hbl": "ABLH251188",
            "mbl": "HDMU331009",
            "booking": "HMM331",
            "voyage_id": hmm["id"],
            "freight_type": "Collect",
            "freight_currency": "USD",
            "freight_amount": "760.00",
            "containers": [
                {
                    "number": box("HMMU500001"),
                    "type": "40HC",
                    "weight_kg": "20110",
                    "volume_cbm": "58",
                    "seal": "HM331",
                    "status": "Arrived",
                }
            ],
        },
        origin="demo",
    )
    add_task(store, arrived["code"], {"title": "Confirmar ETA", "status": "Done", "responsible": "Marina Alves"})

    create_process(
        store,
        {
            "client_id": beta["id"],
            "operation_type": "import",
            "status": "Closed",
            "responsible": "Paulo Nunes",
            "hbl": "BETH251900",
            "mbl": "MBL251900",
            "booking": "EBKG018W",
            "voyage_id": closed_voyage["id"],
            "freight_type": "Prepaid",
            "freight_currency": "USD",
            "freight_amount": "1500.00",
            "containers": [
                {
                    "number": box("MSCU600001"),
                    "type": "40HC",
                    "weight_kg": "17600",
                    "volume_cbm": "52",
                    "seal": "SL018",
                    "status": "Delivered",
                    "pickup_date": _day(store, -16),
                    "return_date": _day(store, -10),
                }
            ],
        },
        origin="demo",
    )

    create_process(
        store,
        {
            "client_id": norte["id"],
            "operation_type": "import",
            "status": "Draft",
            "responsible": "Marina Alves",
            "notes": "Reserva ainda sem número de BL.",
        },
        origin="demo",
    )

    eighth = create_process(
        store,
        {
            "client_id": alfa["id"],
            "operation_type": "import",
            "status": "In Transit",
            "responsible": "Marina Alves",
            "hbl": "ABLH260088",
            "mbl": "MBL260088",
            "booking": "EBKG031W",
            "voyage_id": later["id"],
            "freight_type": "Collect",
            "freight_currency": "BRL",
            "freight_amount": "9200.00",
            "containers": [
                {
                    "number": box("MSCU700001"),
                    "type": "40RF",
                    "weight_kg": "16440",
                    "volume_cbm": "40",
                    "seal": "RF031",
                    "status": "On Water",
                }
            ],
        },
        origin="demo",
    )
    add_task(
        store,
        eighth["code"],
        {
            "title": "Confirmar ETA",
            "responsible": "Marina Alves",
            "due_date": _day(store, 6),
            "status": "Open",
        },
    )
