import pytest

from newcomex.errors import AppError
from newcomex.validate import (
    cnpj_from_base,
    container_check_digit,
    container_with_check_digit,
    format_tax_id,
    normalize_container_number,
    parse_date,
    parse_freight_cell,
    parse_money_to_cents,
    parse_process_status,
)


def test_iso_container_check_digit():
    assert container_check_digit("CSQU305438") == 3
    assert normalize_container_number("csqu 305438-3") == "CSQU3054383"
    number = container_with_check_digit("MSCU100001")
    assert normalize_container_number(number) == number
    with pytest.raises(AppError):
        normalize_container_number("MSCU1000010")
    with pytest.raises(AppError):
        normalize_container_number("ABC123")


def test_cnpj_and_dates_and_money():
    cnpj = cnpj_from_base("104583720001")
    assert format_tax_id(cnpj.replace(".", "").replace("/", "").replace("-", "")) == cnpj
    with pytest.raises(AppError):
        format_tax_id("11.111.111/1111-11")
    assert parse_date("21/09/2026", field="ETA") == "2026-09-21"
    assert parse_date("", field="ETA") is None
    with pytest.raises(AppError):
        parse_date("31/02/2026", field="ETA")
    assert parse_money_to_cents("1.850,50") == 185050
    assert parse_money_to_cents("1850.50") == 185050
    assert parse_freight_cell("Collect USD 2.400,00") == ("Collect", "USD", 240000)
    assert parse_process_status("em trânsito") == "In Transit"
    assert parse_process_status("Encerrado") == "Closed"
