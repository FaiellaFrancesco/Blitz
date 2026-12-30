"""Apre Blitz in una finestra sua. Avvio: python3 desktop.py"""
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import webview

APP_FILE = Path(__file__).with_name("app.py")


def find_free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_server(port):
    return subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(APP_FILE),
         "--server.headless=true",         # non apre il browser
         "--server.address=127.0.0.1",     # solo questo computer
         f"--server.port={port}"],
        cwd=APP_FILE.parent)


def wait_until_ready(server, port, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("Streamlit si e' chiuso: leggi l'errore qui sopra.")
        try:
            with urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=1):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError("Blitz ci mette troppo ad avviarsi.")


def main():
    port = find_free_port()
    server = start_server(port)
    try:
        wait_until_ready(server, port)
        webview.settings["ALLOW_DOWNLOADS"] = True  # serve per "Esporta"
        webview.create_window("Blitz", f"http://127.0.0.1:{port}",
                              width=1200, height=800, min_size=(800, 600))
        webview.start()  # resta qui finche' la finestra e' aperta
    finally:
        server.terminate()
        server.wait()


if __name__ == "__main__":
    main()
