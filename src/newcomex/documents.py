from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from newcomex.constants import DOCUMENT_EXTENSIONS, MAX_UPLOAD_BYTES
from newcomex.db import Store, add_history, new_id
from newcomex.errors import AppError
from newcomex.present import document_out, page
from newcomex.validate import clean_text, like_pattern


def _bounds(page_number: int, page_size: int, *, max_size: int = 200) -> tuple[int, int, int]:
    if page_number < 1 or page_size < 1 or page_size > max_size:
        raise AppError("Paginação inválida.")
    return page_number, page_size, (page_number - 1) * page_size


def safe_filename(name: str) -> str:
    base = Path(name or "arquivo").name
    cleaned = "".join(char if char.isalnum() or char in "._- " else "_" for char in base).strip("._ ")
    return (cleaned or "arquivo")[:120]


def _fetch(conn, document_id: str):
    row = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    if row is None:
        raise AppError("Documento não encontrado.", code="not_found", status=404)
    return row


def _with_size(store: Store, row) -> dict:
    path = store.resolve_storage(row["relative_path"])
    if path.exists():
        return document_out(row, size_bytes=path.stat().st_size, missing=False)
    return document_out(row, size_bytes=None, missing=True)


def add_document(
    store: Store,
    process_key: str,
    *,
    filename: str,
    content: bytes,
    doc_type: str = "",
    notes: str = "",
    name: str = "",
) -> dict:
    from newcomex.processes import require_process

    extension = Path(filename or "").suffix.lower()
    if extension not in DOCUMENT_EXTENSIONS:
        raise AppError("Formato não suportado. Anexe PDF, JPG, PNG, XLSX, CSV ou DOCX.")
    if not content:
        raise AppError("O arquivo está vazio.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise AppError("Arquivo grande demais. O limite é 30 MB.")
    display = clean_text(name, field="Nome do documento", max_len=180) or clean_text(
        Path(safe_filename(filename)).stem, field="Nome do documento", max_len=180, required=True
    )
    kind = clean_text(doc_type, field="Tipo do documento", max_len=60)
    note = clean_text(notes, field="Observação", max_len=2000, multiline=True)
    with store.session() as conn:
        process = require_process(conn, process_key)
        document_id = new_id()
        stored = f"{document_id}_{safe_filename(filename)}"
        relative = (Path("processes") / process["code"] / "documents" / stored).as_posix()
        target = store.resolve_storage(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        now = store.now_iso()
        try:
            conn.execute(
                """
                INSERT INTO documents (
                    id, process_id, name, doc_type, file_name, relative_path, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (document_id, process["id"], display, kind, Path(filename or stored).name, relative, note, now),
            )
            add_history(conn, process["id"], "document", f"Documento anexado: {display}.", now)
        except Exception:
            if target.exists():
                target.unlink()
            raise
        return _with_size(store, _fetch(conn, document_id))


def update_document(store: Store, document_id: str, payload: dict) -> dict:
    with store.session() as conn:
        current = _fetch(conn, document_id)
        name = clean_text(
            payload.get("name", current["name"]),
            field="Nome do documento",
            max_len=180,
            required=True,
        )
        kind = clean_text(payload.get("doc_type", current["doc_type"]), field="Tipo do documento", max_len=60)
        notes = clean_text(
            payload.get("notes", current["notes"]),
            field="Observação",
            max_len=2000,
            multiline=True,
        )
        conn.execute(
            "UPDATE documents SET name = ?, doc_type = ?, notes = ? WHERE id = ?",
            (name, kind, notes, document_id),
        )
        if name != current["name"] or kind != current["doc_type"]:
            add_history(
                conn,
                current["process_id"],
                "document",
                f"Documento atualizado: {name}.",
                store.now_iso(),
            )
        return _with_size(store, _fetch(conn, document_id))


def delete_document(store: Store, document_id: str) -> dict:
    with store.session() as conn:
        current = _fetch(conn, document_id)
        conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        add_history(
            conn,
            current["process_id"],
            "document",
            f"Documento removido: {current['name']}.",
            store.now_iso(),
        )
        relative = current["relative_path"]
    path = store.resolve_storage(relative)
    if path.exists():
        path.unlink()
    return {"ok": True}


def file_path(store: Store, document_id: str) -> tuple[dict, Path]:
    with store.session() as conn:
        row = _fetch(conn, document_id)
        data = document_out(row)
    path = store.resolve_storage(row["relative_path"])
    if not path.exists():
        raise AppError("O arquivo não está mais na pasta do processo.", code="not_found", status=404)
    return data, path


def open_document(store: Store, document_id: str) -> dict:
    _data, path = file_path(store, document_id)
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
    return {"ok": True}


def list_documents(store: Store, *, q: str = "", page_number: int = 1, page_size: int = 100) -> dict:
    page_number, page_size, offset = _bounds(page_number, page_size)
    where = "1 = 1"
    params: list = []
    if q.strip():
        pattern = like_pattern(q.strip())
        where = "(d.name LIKE ? ESCAPE '\\' OR d.doc_type LIKE ? ESCAPE '\\' OR p.code LIKE ? ESCAPE '\\')"
        params = [pattern, pattern, like_pattern(q.strip().upper())]
    with store.session() as conn:
        total = conn.execute(
            f"""
            SELECT COUNT(*) AS n
            FROM documents d
            JOIN processes p ON p.id = d.process_id
            WHERE {where}
            """,
            params,
        ).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT d.*, p.code AS process_code, c.legal_name AS client_name
            FROM documents d
            JOIN processes p ON p.id = d.process_id
            JOIN clients c ON c.id = p.client_id
            WHERE {where}
            ORDER BY d.created_at DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        items = [_with_size(store, row) for row in rows]
    return page(items, int(total), page_number, page_size)
