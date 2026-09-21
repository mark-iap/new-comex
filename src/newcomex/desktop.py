from __future__ import annotations

import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn

from newcomex.api import create_app
from newcomex.db import Store


def pick_port(preferred: int) -> int:
    for port in range(preferred, preferred + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("Não há porta local livre para o New Comex.")


class Server(uvicorn.Server):
    def install_signal_handlers(self) -> None:
        return


def start_server(store: Store, host: str, port: int, ui_directory: Path) -> Server:
    app = create_app(store, ui_directory)
    config = uvicorn.Config(app, host=host, port=port, log_level="warning", access_log=False)
    server = Server(config)
    thread = threading.Thread(target=server.run, name="newcomex-http", daemon=True)
    thread.start()
    deadline = time.time() + 8
    url = f"http://{host}:{port}/api/health"
    while time.time() < deadline:
        if server.started:
            try:
                with urllib.request.urlopen(url, timeout=0.4) as response:
                    if response.status == 200:
                        return server
            except Exception:
                pass
        time.sleep(0.05)
    raise RuntimeError("O servidor local não respondeu.")


def _edge_app(url: str) -> subprocess.Popen | None:
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return subprocess.Popen(
                [str(candidate), f"--app={url}", "--new-window", "--disable-extensions"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    return None


def open_window(url: str) -> None:
    try:
        import webview

        webview.create_window("New Comex", url, width=1440, height=900, min_size=(1100, 720))
        webview.start()
        return
    except Exception:
        pass
    process = _edge_app(url) if sys.platform == "win32" else None
    if process is not None:
        process.wait()
        return
    import webbrowser

    webbrowser.open(url)
    print(f"New Comex em {url}. Feche esta janela para encerrar.")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        return
