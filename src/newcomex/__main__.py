from __future__ import annotations

import argparse
import sys

import uvicorn

from newcomex.api import create_app
from newcomex.config import default_data_dir, ui_dir
from newcomex.db import Store
from newcomex.desktop import open_window, pick_port, start_server
from newcomex.seed import load_demo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="newcomex", description="New Comex")
    parser.add_argument("--server-only", action="store_true", help="Sobe só a API e a interface no navegador")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0, help="Porta local. 0 escolhe uma porta livre a partir de 8756")
    parser.add_argument("--data", default=None, help="Pasta de dados")
    parser.add_argument("--seed", action="store_true", help="Carrega dados de demonstração e encerra")
    args = parser.parse_args(argv)

    if args.host not in {"127.0.0.1", "localhost"}:
        print("O New Comex só aceita conexão local.", file=sys.stderr)
        return 2

    data_dir = args.data or default_data_dir()
    store = Store(data_dir)
    if args.seed:
        result = load_demo(store)
        print(result["message"])
        return 0

    ui = ui_dir()
    if not (ui / "index.html").exists():
        print(f"Interface não encontrada em {ui}.", file=sys.stderr)
        return 2

    port = args.port or pick_port(8756)
    if args.server_only:
        uvicorn.run(create_app(store, ui), host="127.0.0.1", port=port, log_level="info")
        return 0

    server = start_server(store, "127.0.0.1", port, ui)
    url = f"http://127.0.0.1:{port}"
    print(f"New Comex em {url}")
    try:
        open_window(url)
    finally:
        server.should_exit = True
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
