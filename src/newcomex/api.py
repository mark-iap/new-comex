from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from newcomex import catalog, clients, containers, documents, tasks, voyages
from newcomex.constants import VERSION
from newcomex.db import Store
from newcomex.errors import AppError
from newcomex.exporter import export_bytes
from newcomex.importer import commit, preview, template_bytes
from newcomex.processes import close_process, create_process, duplicate_process, get_process, update_process
from newcomex.seed import clear_demo, load_demo

logger = logging.getLogger("newcomex")


def create_app(store: Store, ui_directory: Path | None = None) -> FastAPI:
    app = FastAPI(title="New Comex", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store = store

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            {"detail": exc.message, "code": exc.code, **exc.extra},
            status_code=exc.status,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Falha não tratada")
        return JSONResponse(
            {"detail": "Erro interno. A operação não foi concluída.", "code": "internal"},
            status_code=500,
        )

    async def body(request: Request) -> dict:
        try:
            payload = await request.json()
        except Exception as exc:
            raise AppError("Não consegui ler os dados enviados.") from exc
        if not isinstance(payload, dict):
            raise AppError("Os dados enviados são inválidos.")
        return payload

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "version": VERSION}

    @app.get("/api/settings")
    def get_settings() -> dict:
        return catalog.settings(store)

    @app.post("/api/settings/open-folder")
    def open_folder() -> dict:
        return catalog.open_data_dir(store)

    @app.get("/api/suggestions")
    def get_suggestions() -> dict:
        return catalog.suggestions(store)

    @app.get("/api/dashboard")
    def get_dashboard() -> dict:
        return catalog.dashboard(store)

    @app.get("/api/search")
    def search(q: str = "") -> dict:
        return catalog.search_processes(store, q)

    @app.get("/api/clients")
    def client_list(q: str = "", page: int = 1, page_size: int = 100) -> dict:
        return clients.list_clients(store, q=q, page_number=page, page_size=page_size)

    @app.post("/api/clients")
    async def client_create(request: Request) -> dict:
        return clients.create_client(store, await body(request))

    @app.get("/api/clients/{client_id}")
    def client_get(client_id: str) -> dict:
        return clients.get_client(store, client_id)

    @app.put("/api/clients/{client_id}")
    async def client_update(client_id: str, request: Request) -> dict:
        return clients.update_client(store, client_id, await body(request))

    @app.delete("/api/clients/{client_id}")
    def client_delete(client_id: str) -> dict:
        return clients.delete_client(store, client_id)

    @app.get("/api/voyages")
    def voyage_list(q: str = "", page: int = 1, page_size: int = 100) -> dict:
        return voyages.list_voyages(store, q=q, page_number=page, page_size=page_size)

    @app.post("/api/voyages")
    async def voyage_create(request: Request) -> dict:
        return voyages.create_voyage(store, await body(request))

    @app.get("/api/voyages/{voyage_id}")
    def voyage_get(voyage_id: str) -> dict:
        return voyages.get_voyage(store, voyage_id)

    @app.put("/api/voyages/{voyage_id}")
    async def voyage_update(voyage_id: str, request: Request) -> dict:
        return voyages.update_voyage(store, voyage_id, await body(request))

    @app.delete("/api/voyages/{voyage_id}")
    def voyage_delete(voyage_id: str) -> dict:
        return voyages.delete_voyage(store, voyage_id)

    @app.get("/api/processes")
    def process_list(
        q: str = "",
        filter_name: str = Query("all", alias="filter"),
        sort: str = "",
        direction: str = "",
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        return catalog.list_processes(
            store,
            q=q,
            filter_name=filter_name,
            sort=sort,
            direction=direction,
            page_number=page,
            page_size=page_size,
        )

    @app.post("/api/processes")
    async def process_create(request: Request) -> dict:
        return create_process(store, await body(request))

    @app.get("/api/processes/{key}")
    def process_get(key: str) -> dict:
        return get_process(store, key)

    @app.put("/api/processes/{key}")
    async def process_update(key: str, request: Request) -> dict:
        return update_process(store, key, await body(request))

    @app.post("/api/processes/{key}/duplicate")
    def process_duplicate(key: str) -> dict:
        return duplicate_process(store, key)

    @app.post("/api/processes/{key}/close")
    def process_close(key: str) -> dict:
        return close_process(store, key)

    @app.get("/api/containers")
    def container_list(q: str = "", status: str = "", page: int = 1, page_size: int = 100) -> dict:
        return containers.list_containers(store, q=q, status=status, page_number=page, page_size=page_size)

    @app.post("/api/processes/{key}/containers")
    async def container_create(key: str, request: Request) -> dict:
        return containers.add_container(store, key, await body(request))

    @app.put("/api/containers/{container_id}")
    async def container_update(container_id: str, request: Request) -> dict:
        return containers.update_container(store, container_id, await body(request))

    @app.delete("/api/containers/{container_id}")
    def container_delete(container_id: str) -> dict:
        return containers.delete_container(store, container_id)

    @app.get("/api/documents")
    def document_list(q: str = "", page: int = 1, page_size: int = 100) -> dict:
        return documents.list_documents(store, q=q, page_number=page, page_size=page_size)

    @app.post("/api/processes/{key}/documents")
    async def document_create(
        key: str,
        file: UploadFile = File(...),
        doc_type: str = Form(""),
        notes: str = Form(""),
        name: str = Form(""),
    ) -> dict:
        content = await file.read()
        return documents.add_document(
            store,
            key,
            filename=file.filename or "arquivo",
            content=content,
            doc_type=doc_type,
            notes=notes,
            name=name,
        )

    @app.patch("/api/documents/{document_id}")
    async def document_update(document_id: str, request: Request) -> dict:
        return documents.update_document(store, document_id, await body(request))

    @app.delete("/api/documents/{document_id}")
    def document_delete(document_id: str) -> dict:
        return documents.delete_document(store, document_id)

    @app.get("/api/documents/{document_id}/file")
    def document_file(document_id: str) -> FileResponse:
        data, path = documents.file_path(store, document_id)
        return FileResponse(path, filename=data["file_name"])

    @app.post("/api/documents/{document_id}/open")
    def document_open(document_id: str) -> dict:
        return documents.open_document(store, document_id)

    @app.get("/api/tasks")
    def task_list(q: str = "", status: str = "active", page: int = 1, page_size: int = 100) -> dict:
        return tasks.list_tasks(store, q=q, status=status, page_number=page, page_size=page_size)

    @app.post("/api/processes/{key}/tasks")
    async def task_create(key: str, request: Request) -> dict:
        return tasks.add_task(store, key, await body(request))

    @app.put("/api/tasks/{task_id}")
    async def task_update(task_id: str, request: Request) -> dict:
        return tasks.update_task(store, task_id, await body(request))

    @app.delete("/api/tasks/{task_id}")
    def task_delete(task_id: str) -> dict:
        return tasks.delete_task(store, task_id)

    @app.post("/api/import/preview")
    async def import_preview(file: UploadFile = File(...)) -> dict:
        content = await file.read()
        return preview(store, file.filename or "planilha", content)

    @app.post("/api/import/commit")
    async def import_commit(request: Request) -> dict:
        payload = await body(request)
        items = payload.get("items")
        if not isinstance(items, list):
            raise AppError("Nada para importar.")
        return commit(store, items)

    @app.get("/api/import/template")
    def import_template() -> Response:
        content = template_bytes()
        return Response(
            content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=modelo-processos.xlsx"},
        )

    @app.get("/api/export")
    def export_processes(
        export_format: str = Query("xlsx", alias="format"),
        q: str = "",
        filter_name: str = Query("all", alias="filter"),
        sort: str = "",
        direction: str = "",
    ) -> Response:
        content, filename, media = export_bytes(
            store,
            export_format,
            q=q,
            filter_name=filter_name,
            sort=sort,
            direction=direction,
        )
        return Response(content, media_type=media, headers={"Content-Disposition": f"attachment; filename={filename}"})

    @app.post("/api/demo/load")
    def demo_load() -> dict:
        return load_demo(store)

    @app.post("/api/demo/clear")
    def demo_clear() -> dict:
        return clear_demo(store)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def missing_api(path: str) -> None:
        raise AppError("Recurso não encontrado.", code="not_found", status=404)

    if ui_directory and ui_directory.exists():
        app.mount("/", StaticFiles(directory=str(ui_directory), html=True), name="ui")
    return app
