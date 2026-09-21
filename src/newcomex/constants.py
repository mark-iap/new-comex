from __future__ import annotations

VERSION = "1.0.0"

PROCESS_STATUSES = (
    "Draft",
    "Booked",
    "Shipped",
    "In Transit",
    "Arrived",
    "Released",
    "Delivered",
    "Closed",
)

PROCESS_STATUS_LABELS = {
    "Draft": "Rascunho",
    "Booked": "Reservado",
    "Shipped": "Embarcado",
    "In Transit": "Em trânsito",
    "Arrived": "Chegou",
    "Released": "Liberado",
    "Delivered": "Entregue",
    "Closed": "Encerrado",
}

CONTAINER_STATUSES = (
    "Booked",
    "Loaded",
    "On Water",
    "Arrived",
    "Released",
    "Delivered",
)

CONTAINER_STATUS_LABELS = {
    "Booked": "Reservado",
    "Loaded": "Carregado",
    "On Water": "No mar",
    "Arrived": "Chegou",
    "Released": "Liberado",
    "Delivered": "Entregue",
}

CONTAINER_TYPES = ("20GP", "40GP", "40HC", "20RF", "40RF", "Other")

CONTAINER_TYPE_LABELS = {
    "20GP": "20GP",
    "40GP": "40GP",
    "40HC": "40HC",
    "20RF": "20RF",
    "40RF": "40RF",
    "Other": "Outros",
}

TASK_STATUSES = ("Open", "In Progress", "Done")

TASK_STATUS_LABELS = {
    "Open": "Aberta",
    "In Progress": "Em andamento",
    "Done": "Concluída",
}

FREIGHT_TYPES = ("Prepaid", "Collect")

OPERATION_TYPES = ("import", "export")

OPERATION_LABELS = {
    "import": "Importação",
    "export": "Exportação",
}

ORIGINS = ("user", "demo", "import")

DOCUMENT_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".xlsx", ".csv", ".docx"}

MAX_UPLOAD_BYTES = 30 * 1024 * 1024
MAX_IMPORT_BYTES = 15 * 1024 * 1024

CURRENCIES = ("USD", "EUR", "BRL", "CNY", "GBP", "JPY", "CHF")

LIST_FILTERS = ("all", "today", "next7", "in_transit", "arriving", "pending", "closed")
