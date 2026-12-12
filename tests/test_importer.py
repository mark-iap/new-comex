import pytest

from newcomex.errors import AppError
from newcomex.importer import commit, preview, read_table
from newcomex.seed import clear_demo, load_demo
from newcomex.validate import container_with_check_digit


def _preview(store, text, name="processos.csv"):
    return preview(store, name, text.encode("utf-8"))


def _count(store, table):
    with store.session() as conn:
        return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]


def test_preview_does_not_write_and_rejects_bad_rows(store):
    good = container_with_check_digit("MSCU100001")
    other = container_with_check_digit("TGHU200001")
    text = (
        "Cliente;Container;Valor\n"
        ";MSCU1234560;1000\n"
        f"Alfa Importadora Ltda;{good} {other};1.850,00\n"
        "Beta Alimentos S.A.;MSCU1234560;\n"
    )
    assert _count(store, "processes") == 0
    payload = _preview(store, text)
    assert _count(store, "processes") == 0
    assert _count(store, "clients") == 0
    by_client = {item["process"]["client_name"]: item for item in payload["items"]}
    missing = by_client[""]
    assert missing["action"] == "error"
    assert any("Cliente é obrigatório" in error for error in missing["errors"])
    alfa = by_client["Alfa Importadora Ltda"]
    assert alfa["action"] == "error"
    assert any("Prepaid ou Collect" in error for error in alfa["errors"])
    assert alfa["process"]["containers"] == [good, other]
    beta = by_client["Beta Alimentos S.A."]
    assert beta["action"] == "error"
    assert any("dígito" in error.casefold() or "verificador" in error.casefold() for error in beta["errors"])
    with pytest.raises(AppError, match="linhas válidas"):
        commit(store, payload["items"])
    assert _count(store, "processes") == 0


def test_same_code_merges_containers_and_flags_conflicts(store):
    first = container_with_check_digit("MSCU100001")
    second = container_with_check_digit("TGHU200001")
    third = container_with_check_digit("CMAU300001")
    text = (
        "Processo,Cliente,HBL,Container,Freight\n"
        f'proc-2026-0100,Alfa Importadora Ltda,HBL10,{first},"pago no destino BRL 1.200,50"\n'
        f"PROC-2026-0100,Alfa Importadora Ltda,HBL10,{second},\n"
        f"PROC-2026-0101,Alfa Importadora Ltda,HBL 10,{first},Collect BRL 10\n"
        f"PROC-2026-0101,Alfa Importadora Ltda,HBL 99,{third},Collect BRL 10\n"
    )
    payload = _preview(store, text)
    merged, conflict = payload["items"]
    assert merged["action"] == "create"
    assert merged["lines"] == [2, 3]
    assert merged["process"]["code"] == "PROC-2026-0100"
    assert merged["process"]["hbl"] == "HBL10"
    assert merged["process"]["containers"] == [first, second]
    assert merged["process"]["freight_type"] == "Collect"
    assert merged["process"]["freight_currency"] == "BRL"
    assert merged["process"]["freight_amount"] == "1200.50"
    assert any("Cliente novo" in warning for warning in merged["warnings"])
    assert conflict["action"] == "error"
    assert any("valores diferentes" in error for error in conflict["errors"])
    result = commit(store, payload["items"])
    assert result == {"created": 1, "updated": 0, "codes": ["PROC-2026-0100"]}
    with store.session() as conn:
        row = conn.execute("SELECT * FROM processes WHERE code = 'PROC-2026-0100'").fetchone()
        boxes = [
            item["number_norm"]
            for item in conn.execute(
                "SELECT number_norm FROM containers WHERE process_id = ? ORDER BY number_norm",
                (row["id"],),
            )
        ]
    assert row["origin"] == "import"
    assert row["freight_amount_cents"] == 120050
    assert boxes == sorted([first, second])
    assert _count(store, "processes") == 1


def test_update_keeps_filled_voyage_dates_and_existing_containers(api, store):
    client = api.post(
        "/api/clients",
        json={"legal_name": "Alfa Importadora Ltda", "trade_name": "Alfa"},
    ).json()
    voyage = api.post(
        "/api/voyages",
        json={
            "vessel_name": "MSC Example",
            "voyage_number": "026W",
            "carrier": "MSC",
            "pol": "Shanghai",
            "pod": "Santos",
            "etd": "2026-09-03",
            "eta": "2026-09-24",
        },
    ).json()
    kept = container_with_check_digit("MSCU123456")
    added = container_with_check_digit("TGHU654321")
    created = api.post(
        "/api/processes",
        json={
            "client_id": client["id"],
            "hbl": "HBL100",
            "mbl": "MBL200",
            "voyage_id": voyage["id"],
            "freight_type": "Prepaid",
            "freight_currency": "USD",
            "freight_amount": "1000.00",
        },
    )
    assert created.status_code == 200, created.text
    code = created.json()["code"]
    boxed = api.post(
        f"/api/processes/{code}/containers",
        json={"number": kept, "type": "40HC"},
    )
    assert boxed.status_code == 200, boxed.text
    text = (
        "Processo;Navio;Voyage;POL;POD;ETA;ATD;Container\n"
        f"{code};MSC Example;026W;Shanghai;Santos;30/09/2026;01/09/2026;{added}\n"
    )
    payload = _preview(store, text)
    assert payload["summary"] == {"create": 0, "update": 1, "error": 0}
    item = payload["items"][0]
    assert any("viagem existente" in warning.casefold() for warning in item["warnings"])
    result = commit(store, payload["items"])
    assert result["updated"] == 1
    assert result["created"] == 0
    process = api.get(f"/api/processes/{code}").json()
    numbers = {item["number"] for item in process["containers"]}
    assert numbers == {kept, added}
    assert process["hbl"] == "HBL100"
    assert process["mbl"] == "MBL200"
    assert process["eta"] == "2026-09-24"
    assert process["atd"] == "2026-09-01"
    assert process["freight_currency"] == "USD"
    assert process["origin"] == "user"
    again = _preview(store, text)
    assert any(added in warning for warning in again["items"][0]["warnings"])
    commit(store, again["items"])
    numbers = {item["number"] for item in api.get(f"/api/processes/{code}").json()["containers"]}
    assert numbers == {kept, added}


def test_header_aliases_cp1252_and_rejected_files(store):
    number = container_with_check_digit("MSCU100001")
    text = (
        "BL House;Razão Social;Nº Container;Frete;Navio;Viagem;Porto de origem;Porto de destino\n"
        f"hbl 7;Alfa Importadora Ltda;{number};Prepaid USD 10;MSC Example;026W;Shanghai;Santos\n"
    )
    payload = preview(store, "mesa.csv", text.encode("cp1252"))
    assert payload["summary"]["create"] == 1
    assert payload["summary"]["error"] == 0
    process = payload["items"][0]["process"]
    assert process["hbl"] == "HBL7"
    assert process["client_name"] == "Alfa Importadora Ltda"
    assert process["containers"] == [number]
    assert process["pol"] == "Shanghai"
    assert "hbl" in payload["recognized_columns"]
    assert "client" in payload["recognized_columns"]
    with pytest.raises(AppError, match="XLSX ou CSV"):
        read_table("antigo.xls", b"\xd0\xcf\x11\xe0")
    with pytest.raises(AppError, match="Processo ou Cliente"):
        preview(store, "nada.csv", b"Foo,Bar\n1,2\n")
    huge = b"Cliente,HBL\n" + (b"A,1\n" * 5001)
    with pytest.raises(AppError, match="5.000"):
        read_table("grande.csv", huge)
    with pytest.raises(AppError, match="15 MB"):
        read_table("grande.csv", b"x" * (15 * 1024 * 1024 + 1))


def test_import_survives_demo_cleanup(api, store):
    assert load_demo(store)["loaded"] is True
    number = container_with_check_digit("MSCU100009")
    text = f"Cliente;HBL;Container;Freight\nCliente Importado Ltda;HBL9;{number};Collect USD 50\n"
    payload = _preview(store, text)
    assert payload["summary"]["create"] == 1
    committed = commit(store, payload["items"])
    assert committed["created"] == 1
    clear_demo(store)
    remaining = api.get("/api/processes").json()
    assert remaining["total"] == 1
    assert remaining["items"][0]["origin"] == "import"
    assert remaining["items"][0]["hbl"] == "HBL9"
    assert api.get("/api/processes", params={"q": "Cliente Importado"}).json()["total"] == 1
