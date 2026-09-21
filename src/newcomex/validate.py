from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from newcomex.constants import (
    CONTAINER_STATUSES,
    CONTAINER_TYPES,
    CURRENCIES,
    FREIGHT_TYPES,
    OPERATION_TYPES,
    PROCESS_STATUSES,
    TASK_STATUSES,
)
from newcomex.errors import AppError

PROCESS_CODE_RE = re.compile(r"^PROC-(\d{4})-(\d{4,})$")

_LETTER_VALUES = {
    "A": 10, "B": 12, "C": 13, "D": 14, "E": 15, "F": 16, "G": 17, "H": 18,
    "I": 19, "J": 20, "K": 21, "L": 23, "M": 24, "N": 25, "O": 26, "P": 27,
    "Q": 28, "R": 29, "S": 30, "T": 31, "U": 32, "V": 34, "W": 35, "X": 36,
    "Y": 37, "Z": 38,
}

_CONTAINER_TYPE_ALIASES = {
    "20gp": "20GP",
    "20": "20GP",
    "20dv": "20GP",
    "40gp": "40GP",
    "40": "40GP",
    "40dv": "40GP",
    "40hc": "40HC",
    "40hq": "40HC",
    "hc": "40HC",
    "hq": "40HC",
    "20rf": "20RF",
    "40rf": "40RF",
    "outro": "Other",
    "outros": "Other",
    "other": "Other",
}


def fold(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").strip().casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip()


def clean_text(
    value,
    *,
    field: str,
    max_len: int,
    required: bool = False,
    uppercase: bool = False,
    multiline: bool = False,
) -> str:
    if value is None:
        text = ""
    elif multiline:
        text = str(value).replace("\r\n", "\n").strip()
    else:
        text = re.sub(r"\s+", " ", str(value).strip())
    if uppercase:
        text = text.upper()
    if required and not text:
        raise AppError(f"{field} é obrigatório.")
    if len(text) > max_len:
        raise AppError(f"{field} deve ter no máximo {max_len} caracteres.")
    return text


def normalize_reference(value, *, field: str, max_len: int = 40) -> str:
    text = clean_text(value, field=field, max_len=max_len * 2, uppercase=True)
    text = re.sub(r"\s+", "", text)
    if len(text) > max_len:
        raise AppError(f"{field} deve ter no máximo {max_len} caracteres.")
    return text


def parse_process_code(value, *, required: bool = False) -> str:
    text = normalize_reference(value, field="Processo", max_len=24)
    if not text:
        if required:
            raise AppError("Processo é obrigatório.")
        return ""
    if not PROCESS_CODE_RE.match(text):
        raise AppError("Código de processo inválido. Use o formato PROC-AAAA-0001.")
    return text


def parse_choice(value, *, choices: tuple[str, ...] | set[str], field: str, labels: dict | None = None) -> str:
    if value not in choices:
        if labels:
            options = ", ".join(labels[item] for item in choices)
        else:
            options = ", ".join(choices)
        raise AppError(f"{field} inválido. Use: {options}.")
    return value


def parse_process_status(value, *, default: str | None = None) -> str:
    if value is None or str(value).strip() == "":
        if default is None:
            raise AppError("Status do processo é obrigatório.")
        return default
    folded = fold(value)
    aliases = {
        "draft": "Draft",
        "rascunho": "Draft",
        "booked": "Booked",
        "reservado": "Booked",
        "reserva": "Booked",
        "shipped": "Shipped",
        "embarcado": "Shipped",
        "in transit": "In Transit",
        "em transito": "In Transit",
        "transito": "In Transit",
        "arrived": "Arrived",
        "chegou": "Arrived",
        "chegada": "Arrived",
        "released": "Released",
        "liberado": "Released",
        "delivered": "Delivered",
        "entregue": "Delivered",
        "closed": "Closed",
        "encerrado": "Closed",
        "encerrada": "Closed",
    }
    status = aliases.get(folded)
    if not status or status not in PROCESS_STATUSES:
        raise AppError("Status do processo inválido.")
    return status


def parse_container_status(value, *, default: str = "Booked") -> str:
    if value is None or str(value).strip() == "":
        return default
    folded = fold(value)
    aliases = {
        "booked": "Booked",
        "reservado": "Booked",
        "loaded": "Loaded",
        "carregado": "Loaded",
        "on water": "On Water",
        "no mar": "On Water",
        "agua": "On Water",
        "arrived": "Arrived",
        "chegou": "Arrived",
        "released": "Released",
        "liberado": "Released",
        "delivered": "Delivered",
        "entregue": "Delivered",
    }
    status = aliases.get(folded)
    if not status or status not in CONTAINER_STATUSES:
        raise AppError("Status do container inválido.")
    return status


def parse_task_status(value, *, default: str = "Open") -> str:
    if value is None or str(value).strip() == "":
        return default
    folded = fold(value)
    aliases = {
        "open": "Open",
        "aberta": "Open",
        "aberto": "Open",
        "in progress": "In Progress",
        "em andamento": "In Progress",
        "andamento": "In Progress",
        "done": "Done",
        "concluida": "Done",
        "concluido": "Done",
        "feita": "Done",
    }
    status = aliases.get(folded)
    if not status or status not in TASK_STATUSES:
        raise AppError("Status da pendência inválido.")
    return status


def parse_operation(value, *, default: str | None = "import") -> str:
    if value is None or str(value).strip() == "":
        if default is None:
            raise AppError("Tipo de operação é obrigatório.")
        return default
    folded = fold(value)
    aliases = {
        "import": "import",
        "importacao": "import",
        "imp": "import",
        "export": "export",
        "exportacao": "export",
        "exp": "export",
    }
    operation = aliases.get(folded)
    if operation not in OPERATION_TYPES:
        raise AppError("Tipo de operação inválido. Use Importação ou Exportação.")
    return operation


def parse_container_type(value, *, default: str | None = None) -> str:
    if value is None or str(value).strip() == "":
        if default is None:
            raise AppError("Tipo de container é obrigatório.")
        return default
    folded = fold(value).replace(" ", "").replace("'", "")
    if folded in _CONTAINER_TYPE_ALIASES:
        return _CONTAINER_TYPE_ALIASES[folded]
    upper = str(value).strip().upper()
    if upper in CONTAINER_TYPES:
        return upper
    raise AppError("Tipo de container inválido. Use 20GP, 40GP, 40HC, 20RF, 40RF ou Outros.")


def parse_freight_type(value, *, required: bool = False) -> str | None:
    if value is None or str(value).strip() == "":
        if required:
            raise AppError("Informe se o frete é Prepaid ou Collect.")
        return None
    folded = fold(value)
    aliases = {
        "prepaid": "Prepaid",
        "pp": "Prepaid",
        "pago na origem": "Prepaid",
        "collect": "Collect",
        "cc": "Collect",
        "pago no destino": "Collect",
    }
    freight = aliases.get(folded)
    if freight not in FREIGHT_TYPES:
        raise AppError("Frete inválido. Use Prepaid ou Collect.")
    return freight


def parse_currency(value, *, required: bool = False) -> str:
    text = clean_text(value, field="Moeda", max_len=8, uppercase=True)
    text = text.replace("R$", "BRL").replace("US$", "USD")
    if text in {"R", "US"}:
        text = ""
    if not text:
        if required:
            raise AppError("Informe a moeda do frete, por exemplo USD, EUR ou BRL.")
        return ""
    if not re.fullmatch(r"[A-Z]{3}", text):
        raise AppError("Moeda deve ter 3 letras, por exemplo USD, EUR ou BRL.")
    if text not in CURRENCIES:
        raise AppError("Moeda não reconhecida. Use USD, EUR, BRL, CNY, GBP, JPY ou CHF.")
    return text


def parse_date(value, *, field: str, required: bool = False) -> str | None:
    if value is None or str(value).strip() == "":
        if required:
            raise AppError(f"{field} é obrigatória.")
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    raw = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", raw):
        raw_date = raw[:10]
        try:
            return datetime.strptime(raw_date, "%Y-%m-%d").date().isoformat()
        except ValueError as exc:
            raise AppError(f"{field} inválida. Use o formato AAAA-MM-DD.") from exc
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    if re.fullmatch(r"\d+(\.0+)?", raw):
        serial = int(float(raw))
        if 1 <= serial <= 80000:
            from datetime import timedelta
            base = date(1899, 12, 30)
            return (base + timedelta(days=serial)).isoformat()
    raise AppError(f"{field} inválida. Use o formato AAAA-MM-DD.")


def parse_email(value) -> str:
    text = clean_text(value, field="E-mail", max_len=160)
    if not text:
        return ""
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
        raise AppError("E-mail inválido.")
    return text


def format_tax_id(value) -> str:
    text = clean_text(value, field="CNPJ", max_len=40)
    if not text:
        return ""
    if re.search(r"[A-Za-z]", text):
        return text
    digits = re.sub(r"\D", "", text)
    if not digits:
        return ""
    if len(digits) != 14:
        raise AppError("CNPJ incompleto. Informe os 14 dígitos ou deixe o campo vazio.")
    if not _cnpj_valid(digits):
        raise AppError("CNPJ inválido. Confira os dígitos.")
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"


def _cnpj_valid(digits: str) -> bool:
    if len(digits) != 14 or digits == digits[0] * 14:
        return False

    def digit(base: str) -> str:
        weights = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2) if len(base) == 12 else (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
        total = sum(int(num) * weight for num, weight in zip(base, weights))
        remainder = total % 11
        return "0" if remainder < 2 else str(11 - remainder)

    return digits[12] == digit(digits[:12]) and digits[13] == digit(digits[:13])


def cnpj_from_base(base12: str) -> str:
    if not re.fullmatch(r"\d{12}", base12):
        raise ValueError("Base de CNPJ inválida.")

    def digit(base: str) -> str:
        weights = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2) if len(base) == 12 else (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
        total = sum(int(num) * weight for num, weight in zip(base, weights))
        remainder = total % 11
        return "0" if remainder < 2 else str(11 - remainder)

    first = digit(base12)
    second = digit(base12 + first)
    return format_tax_id(base12 + first + second)


def container_check_digit(number10: str) -> int:
    total = 0
    for index, char in enumerate(number10):
        value = int(char) if char.isdigit() else _LETTER_VALUES[char]
        total += value * (1 << index)
    remainder = total % 11
    return 0 if remainder == 10 else remainder


def container_with_check_digit(number10: str) -> str:
    base = re.sub(r"[^A-Za-z0-9]", "", number10).upper()
    if not re.fullmatch(r"[A-Z]{4}\d{6}", base):
        raise ValueError("Base de container inválida.")
    return base + str(container_check_digit(base))


def normalize_container_number(value) -> str:
    raw = re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()
    if not raw:
        raise AppError("Número do container é obrigatório.")
    if not re.fullmatch(r"[A-Z]{4}\d{7}", raw):
        raise AppError(
            "Número de container inválido. Use 4 letras e 7 números, por exemplo MSCU1234567."
        )
    expected = container_check_digit(raw[:10])
    if int(raw[10]) != expected:
        raise AppError(
            f"Dígito verificador do container {raw} não confere. O esperado é {expected}."
        )
    return raw


def parse_money_to_cents(value, *, field: str = "Valor do frete") -> int | None:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip().replace(" ", "")
    text = re.sub(r"[A-Za-z$€£¥]", "", text).strip()
    if not text:
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise AppError(f"{field} inválido.") from exc
    if amount < 0:
        raise AppError(f"{field} não pode ser negativo.")
    if amount > Decimal("999999999.99"):
        raise AppError(f"{field} é alto demais.")
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def cents_to_amount(cents: int | None) -> str | None:
    if cents is None:
        return None
    return f"{Decimal(cents) / Decimal(100):.2f}"


def parse_quantity(value, *, field: str) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip().replace(" ", "")
    text = re.sub(r"[A-Za-z$€£¥]", "", text).strip()
    if not text:
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise AppError(f"{field} inválido.") from exc
    if amount < 0:
        raise AppError(f"{field} não pode ser negativo.")
    if amount > Decimal("1000000"):
        raise AppError(f"{field} é alto demais.")
    quantized = amount.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return float(quantized)


def parse_freight_cell(value) -> tuple[str | None, str, int | None]:
    text = str(value or "").strip()
    if not text:
        return None, "", None
    folded = fold(text)
    freight_type = None
    if re.search(r"\b(prepaid|pp)\b", folded) or "pago na origem" in folded:
        freight_type = "Prepaid"
    elif re.search(r"\b(collect|cc)\b", folded) or "pago no destino" in folded:
        freight_type = "Collect"
    if freight_type is None:
        raise AppError(f"Frete inválido ({text}). Use Prepaid ou Collect.")
    currency = ""
    match = re.search(r"\b(USD|EUR|BRL|CNY|GBP|JPY|CHF)\b", text.upper())
    if match:
        currency = match.group(1)
    remainder = re.sub(
        r"(?i)\b(prepaid|collect|pp|cc|usd|eur|brl|cny|gbp|jpy|chf)\b|pago na origem|pago no destino",
        " ",
        text,
    )
    amount = parse_money_to_cents(remainder) if re.search(r"\d", remainder) else None
    return freight_type, currency, amount


def split_container_numbers(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        parts = [str(item) for item in value]
    else:
        parts = re.split(r"[;,\n\r\t ]+", str(value).strip())
    return [part for part in parts if part]


def like_pattern(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
