from io import BytesIO

from openpyxl import load_workbook

from newcomex.seed import clear_demo, load_demo
from newcomex.validate import container_with_check_digit


def _client(api, name="Alfa Importadora Ltda"):
    response = api.post(
        "/api/clients",
        json={
            "legal_name": name,
            "trade_name": "Alfa",
            "tax_id": "",
            "contact_name": "Marina",
            "email": "marina@alfa.example",
            "phone": "1332001000",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _voyage(api, vessel="MSC Example", voyage="026W", eta="2026-09-24"):
    response = api.post(
        "/api/voyages",
        json={
            "vessel_name": vessel,
            "voyage_number": voyage,
            "carrier": "MSC",
            "pol": "Shanghai",
            "pod": "Santos",
            "etd": "2026-09-03",
            "eta": eta,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_operational_flow(api):
    client = _client(api)
    voyage = _voyage(api)
    number = container_with_check_digit("MSCU123456")
    created = api.post(
        "/api/processes",
        json={
            "client_id": client["id"],
            "operation_type": "import",
            "status": "Booked",
            "responsible": "Marina Alves",
            "hbl": "hbl 100",
            "mbl": "mbl 200",
            "booking": "BK 1",
            "voyage_id": voyage["id"],
            "freight_type": "Prepaid",
            "freight_currency": "USD",
            "freight_amount": "1.850,00",
        },
    )
    assert created.status_code == 200, created.text
    process = created.json()
    assert process["code"] == "PROC-2026-0001"
    assert process["hbl"] == "HBL100"
    assert process["freight_amount"] == "1850.00"
    assert process["vessel_name"] == "MSC Example"

    denied = api.put(f"/api/processes/{process['code']}", json={"hbl": "HBL999"})
    assert denied.status_code == 409
    assert denied.json()["code"] == "document_change_confirmation_required"

    changed = api.put(
        f"/api/processes/{process['code']}",
        json={"hbl": "HBL999", "confirm_document_change": True},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["hbl"] == "HBL999"

    container = api.post(
        f"/api/processes/{process['code']}/containers",
        json={"number": number, "type": "40HC", "weight_kg": "18340,5", "seal": "sl1", "status": "Loaded"},
    )
    assert container.status_code == 200, container.text
    bad_container = api.post(
        f"/api/processes/{process['code']}/containers",
        json={"number": "MSCU1234560", "type": "40HC"},
    )
    assert bad_container.status_code == 400

    upload = api.post(
        f"/api/processes/{process['code']}/documents",
        files={"file": ("aviso.pdf", b"%PDF-1.4 demo", "application/pdf")},
        data={"doc_type": "Arrival Notice", "name": "Arrival Notice", "notes": "copia"},
    )
    assert upload.status_code == 200, upload.text
    document_id = upload.json()["id"]
    downloaded = api.get(f"/api/documents/{document_id}/file")
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"%PDF")
    rejected = api.post(
        f"/api/processes/{process['code']}/documents",
        files={"file": ("virus.exe", b"x", "application/octet-stream")},
    )
    assert rejected.status_code == 400

    task = api.post(
        f"/api/processes/{process['code']}/tasks",
        json={"title": "Enviar Arrival Notice", "due_date": "2026-09-22", "responsible": "Marina Alves"},
    )
    assert task.status_code == 200, task.text
    assert api.get("/api/processes?filter=pending").json()["total"] == 1

    status = api.put(f"/api/processes/{process['code']}", json={"status": "In Transit"})
    assert status.status_code == 200, status.text
    assert status.json()["status"] == "In Transit"
    assert any("Em trânsito" in item["message"] for item in status.json()["history"])

    found = api.get("/api/search", params={"q": "mscu 123456"})
    assert found.status_code == 200
    assert found.json()["items"][0]["code"] == process["code"]
    by_vessel = api.get("/api/search", params={"q": "msc example"})
    assert by_vessel.json()["items"][0]["code"] == process["code"]

    exported = api.get("/api/export", params={"format": "csv", "filter": "in_transit"})
    assert exported.status_code == 200
    text = exported.content.decode("utf-8-sig")
    assert "PROC-2026-0001" in text
    assert "HBL999" in text
    assert number in text

    closed = api.post(f"/api/processes/{process['code']}/close")
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "Closed"
    assert api.get("/api/processes", params={"filter": "closed"}).json()["total"] == 1

    copy = api.post(f"/api/processes/{process['code']}/duplicate")
    assert copy.status_code == 200, copy.text
    duplicated = copy.json()
    assert duplicated["code"] == "PROC-2026-0002"
    assert duplicated["hbl"] == ""
    assert duplicated["mbl"] == ""
    assert duplicated["status"] == "Draft"
    assert duplicated["containers"] == []
    assert duplicated["voyage_id"] == voyage["id"]
    assert duplicated["origin"] == "user"


def test_shared_voyage_requires_confirmation(api):
    client = _client(api)
    voyage = _voyage(api)
    for _ in range(2):
        response = api.post("/api/processes", json={"client_id": client["id"], "voyage_id": voyage["id"]})
        assert response.status_code == 200, response.text
    denied = api.put(f"/api/voyages/{voyage['id']}", json={"eta": "2026-09-30"})
    assert denied.status_code == 409
    assert denied.json()["code"] == "voyage_shared_confirmation_required"
    allowed = api.put(
        f"/api/voyages/{voyage['id']}",
        json={"eta": "2026-09-30", "confirm_shared": True},
    )
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["eta"] == "2026-09-30"
    processes = api.get("/api/processes").json()["items"]
    assert {item["eta"] for item in processes} == {"2026-09-30"}


def test_filters_dashboard_and_demo_isolation(api, store):
    loaded = load_demo(store)
    assert loaded["loaded"] is True
    again = load_demo(store)
    assert again["loaded"] is False
    dashboard = api.get("/api/dashboard").json()
    assert dashboard["counts"]["total"] == 8
    assert dashboard["counts"]["in_transit"] == 3
    assert dashboard["counts"]["arriving"] == 3
    assert dashboard["counts"]["with_pending"] == 4
    assert dashboard["counts"]["closed"] == 1
    assert dashboard["arrivals"][0]["eta"] == "2026-09-21"
    assert api.get("/api/processes", params={"filter": "today"}).json()["total"] == 1

    user = _client(api, "Cliente Real Ltda")
    own = api.post("/api/processes", json={"client_id": user["id"], "notes": "real"})
    assert own.status_code == 200, own.text
    clear_demo(store)
    remaining = api.get("/api/processes").json()
    assert remaining["total"] == 1
    assert remaining["items"][0]["origin"] == "user"
    assert api.get(f"/api/clients/{user['id']}").status_code == 200


def test_import_preview_then_commit_and_roundtrip(api):
    csv_text = (
        "Processo;Cliente;HBL;MBL;Booking;Navio;Voyage;POL;POD;ETD;ETA;Container;Freight;Status\n"
        ";Alfa Importadora Ltda;HBL1;MBL1;BK1;MSC Example;026W;Shanghai;Santos;03/09/2026;24/09/2026;"
        "CSQU3054383;Prepaid USD 1000;Em trânsito\n"
        ";Alfa Importadora Ltda;HBL1;MBL1;BK1;MSC Example;026W;Shanghai;Santos;03/09/2026;24/09/2026;"
        "CSQU3054383;Prepaid USD 1000;Em trânsito\n"
    )
    preview = api.post(
        "/api/import/preview",
        files={"file": ("processos.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert preview.status_code == 200, preview.text
    payload = preview.json()
    assert payload["summary"]["error"] == 0
    assert payload["summary"]["create"] == 2
    before = api.get("/api/processes").json()["total"]
    assert before == 0
    committed = api.post("/api/import/commit", json={"items": payload["items"]})
    assert committed.status_code == 200, committed.text
    assert committed.json()["created"] == 2
    listed = api.get("/api/processes").json()["items"]
    assert len(listed) == 2
    assert listed[0]["status"] == "In Transit"
    assert listed[0]["freight_type"] == "Prepaid"

    exported = api.get("/api/export", params={"format": "xlsx"})
    assert exported.status_code == 200
    workbook = load_workbook(BytesIO(exported.content))
    headers = [cell.value for cell in next(workbook.active.iter_rows(max_row=1))]
    assert "HBL" in headers and "Container" in headers
    again = api.post(
        "/api/import/preview",
        files={"file": ("processos.xlsx", exported.content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert again.status_code == 200, again.text
    assert again.json()["summary"]["error"] == 0
    assert again.json()["summary"]["update"] == 2


def test_search_is_fast_on_a_few_thousand_processes(api, store):
    client = _client(api)
    voyage = _voyage(api)
    with store.session() as conn:
        now = store.now_iso()
        conn.execute("UPDATE counters SET last_number = 3000 WHERE year = 2026")
        rows = []
        for number in range(1, 1501):
            rows.append(
                (
                    f"id-{number}",
                    f"PROC-2026-{number:04d}",
                    client["id"],
                    "import",
                    "In Transit" if number % 2 == 0 else "Booked",
                    f"HBL{number}",
                    voyage["id"],
                    now,
                    now,
                )
            )
        conn.executemany(
            """
            INSERT INTO processes (
                id, code, client_id, operation_type, status, responsible, notes, hbl, mbl, booking,
                voyage_id, freight_type, freight_currency, freight_amount_cents, freight_notes,
                origin, closed_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, '', '', ?, '', '', ?, NULL, '', NULL, '', 'user', NULL, ?, ?)
            """,
            rows,
        )
        conn.execute(
            """
            INSERT INTO containers (
                id, process_id, number, number_norm, type, weight_kg, volume_cbm, seal, status,
                pickup_date, return_date, notes, created_at, updated_at
            ) VALUES ('box-1', 'id-42', 'CSQU3054383', 'CSQU3054383', '40HC', NULL, NULL, '', 'On Water', NULL, NULL, '', ?, ?)
            """,
            (now, now),
        )
    import time

    started = time.perf_counter()
    found = api.get("/api/search", params={"q": "CSQU3054383"})
    elapsed = time.perf_counter() - started
    assert found.status_code == 200, found.text
    assert found.json()["items"][0]["code"] == "PROC-2026-0042"
    assert elapsed < 1.0
    listed = api.get("/api/processes", params={"filter": "in_transit", "page_size": 50})
    assert listed.status_code == 200
    assert listed.json()["total"] == 750
