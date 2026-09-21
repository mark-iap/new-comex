from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS clients (
    id TEXT PRIMARY KEY,
    legal_name TEXT NOT NULL,
    trade_name TEXT NOT NULL DEFAULT '',
    tax_id TEXT NOT NULL DEFAULT '',
    contact_name TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    legal_norm TEXT NOT NULL,
    trade_norm TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL DEFAULT 'user' CHECK (origin IN ('user', 'demo', 'import')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS voyages (
    id TEXT PRIMARY KEY,
    vessel_name TEXT NOT NULL,
    voyage_number TEXT NOT NULL,
    carrier TEXT NOT NULL DEFAULT '',
    pol TEXT NOT NULL DEFAULT '',
    pod TEXT NOT NULL DEFAULT '',
    etd TEXT,
    eta TEXT,
    atd TEXT,
    ata TEXT,
    notes TEXT NOT NULL DEFAULT '',
    vessel_norm TEXT NOT NULL,
    voyage_norm TEXT NOT NULL,
    carrier_norm TEXT NOT NULL DEFAULT '',
    pol_norm TEXT NOT NULL DEFAULT '',
    pod_norm TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL DEFAULT 'user' CHECK (origin IN ('user', 'demo', 'import')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_voyage_leg
    ON voyages(vessel_norm, voyage_norm, pol_norm, pod_norm);

CREATE TABLE IF NOT EXISTS processes (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    client_id TEXT NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    operation_type TEXT NOT NULL CHECK (operation_type IN ('import', 'export')),
    status TEXT NOT NULL CHECK (status IN (
        'Draft', 'Booked', 'Shipped', 'In Transit', 'Arrived', 'Released', 'Delivered', 'Closed'
    )),
    responsible TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    -- V1: um HBL e um MBL por processo. Evolução prevista: tabela de HBLs ligados ao MBL.
    hbl TEXT NOT NULL DEFAULT '',
    mbl TEXT NOT NULL DEFAULT '',
    booking TEXT NOT NULL DEFAULT '',
    voyage_id TEXT REFERENCES voyages(id) ON DELETE RESTRICT,
    freight_type TEXT CHECK (freight_type IS NULL OR freight_type IN ('Prepaid', 'Collect')),
    freight_currency TEXT NOT NULL DEFAULT '',
    freight_amount_cents INTEGER,
    freight_notes TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL DEFAULT 'user' CHECK (origin IN ('user', 'demo', 'import')),
    closed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_processes_status ON processes(status);
CREATE INDEX IF NOT EXISTS idx_processes_client ON processes(client_id);
CREATE INDEX IF NOT EXISTS idx_processes_voyage ON processes(voyage_id);
CREATE INDEX IF NOT EXISTS idx_processes_hbl ON processes(hbl);
CREATE INDEX IF NOT EXISTS idx_processes_mbl ON processes(mbl);
CREATE INDEX IF NOT EXISTS idx_processes_booking ON processes(booking);

CREATE TABLE IF NOT EXISTS containers (
    id TEXT PRIMARY KEY,
    process_id TEXT NOT NULL REFERENCES processes(id) ON DELETE CASCADE,
    number TEXT NOT NULL,
    number_norm TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('20GP', '40GP', '40HC', '20RF', '40RF', 'Other')),
    weight_kg REAL,
    volume_cbm REAL,
    seal TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN (
        'Booked', 'Loaded', 'On Water', 'Arrived', 'Released', 'Delivered'
    )),
    pickup_date TEXT,
    return_date TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_container_unique ON containers(process_id, number_norm);
CREATE INDEX IF NOT EXISTS idx_containers_norm ON containers(number_norm);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    process_id TEXT NOT NULL REFERENCES processes(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    doc_type TEXT NOT NULL DEFAULT '',
    file_name TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_documents_process ON documents(process_id);

CREATE TABLE IF NOT EXISTS pending_items (
    id TEXT PRIMARY KEY,
    process_id TEXT NOT NULL REFERENCES processes(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('Open', 'In Progress', 'Done')),
    responsible TEXT NOT NULL DEFAULT '',
    due_date TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_process ON pending_items(process_id);
CREATE INDEX IF NOT EXISTS idx_tasks_status_due ON pending_items(status, due_date);

CREATE TABLE IF NOT EXISTS process_history (
    id TEXT PRIMARY KEY,
    process_id TEXT NOT NULL REFERENCES processes(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_history_process ON process_history(process_id, created_at);

CREATE TABLE IF NOT EXISTS counters (
    year INTEGER PRIMARY KEY,
    last_number INTEGER NOT NULL
);
"""


def new_id() -> str:
    return str(uuid.uuid4())


class Store:
    def __init__(self, data_dir: Path | str, clock=None) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "processes").mkdir(exist_ok=True)
        self.db_path = self.data_dir / "comex.db"
        self.clock = clock or (lambda: datetime.now().astimezone())
        self.init_db()

    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def today(self) -> str:
        return self.clock().date().isoformat()

    def init_db(self) -> None:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executescript(SCHEMA)
            conn.execute("PRAGMA user_version = 1")
            conn.commit()
        finally:
            conn.close()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def session(self):
        conn = self.connect()
        conn.isolation_level = None
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def resolve_storage(self, relative_path: str) -> Path:
        root = self.data_dir.resolve()
        target = (root / relative_path).resolve()
        if target != root and root not in target.parents:
            from newcomex.errors import AppError

            raise AppError("Caminho de arquivo inválido.")
        return target


def add_history(conn: sqlite3.Connection, process_id: str, event_type: str, message: str, now: str) -> None:
    conn.execute(
        """
        INSERT INTO process_history (id, process_id, event_type, message, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (new_id(), process_id, event_type, message, now),
    )
    conn.execute("UPDATE processes SET updated_at = ? WHERE id = ?", (now, process_id))


def allocate_code(conn: sqlite3.Connection, year: int) -> str:
    row = conn.execute("SELECT last_number FROM counters WHERE year = ?", (year,)).fetchone()
    if row:
        number = int(row["last_number"]) + 1
        conn.execute("UPDATE counters SET last_number = ? WHERE year = ?", (number, year))
    else:
        number = 1
        conn.execute("INSERT INTO counters (year, last_number) VALUES (?, ?)", (year, number))
    return f"PROC-{year}-{number:04d}"


def ensure_counter_at_least(conn: sqlite3.Connection, code: str) -> None:
    from newcomex.validate import PROCESS_CODE_RE

    match = PROCESS_CODE_RE.match(code)
    if not match:
        return
    year = int(match.group(1))
    number = int(match.group(2))
    row = conn.execute("SELECT last_number FROM counters WHERE year = ?", (year,)).fetchone()
    if row is None:
        conn.execute("INSERT INTO counters (year, last_number) VALUES (?, ?)", (year, number))
    elif int(row["last_number"]) < number:
        conn.execute("UPDATE counters SET last_number = ? WHERE year = ?", (number, year))
