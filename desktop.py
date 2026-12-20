# desktop.py
"""Pembungkus aplikasi desktop Windows: server Streamlit (thread) + jendela native pywebview."""

import asyncio
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
BASE_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
_BUNDLE = Path(getattr(sys, "_MEIPASS", BASE_DIR))
APP_PATH = BASE_DIR / "app.py" if (BASE_DIR / "app.py").exists() else _BUNDLE / "app.py"
ICON_PATH = BASE_DIR / "assets" / "icon_nutriscale.ico"
if not ICON_PATH.exists():
    ICON_PATH = _BUNDLE / "assets" / "icon_nutriscale.ico"
PORT = int(os.environ.get("NUTRISCALE_PORT", "8765"))
URL = f"http://localhost:{PORT}"


def _server():
    os.chdir(BASE_DIR)  # agar .streamlit/config.toml & style.css terbaca
    asyncio.set_event_loop(asyncio.new_event_loop())  # server butuh event loop di thread ini
    sys.argv = [
        "streamlit", "run", str(APP_PATH),
        "--server.headless=true", f"--server.port={PORT}", "--server.address=localhost",
        "--server.fileWatcherType=none", "--browser.gatherUsageStats=false",
        "--global.developmentMode=false",
    ]
    from streamlit.web import bootstrap, cli
    bootstrap._set_up_signal_handler = lambda *_: None  # signal handler hanya bisa dipasang di main thread
    cli.main()


def _tunggu_siap(batas_detik: int = 90) -> bool:
    for _ in range(batas_detik * 2):
        try:
            urllib.request.urlopen(f"{URL}/_stcore/health", timeout=1)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def main():
    threading.Thread(target=_server, daemon=True, name="streamlit-server").start()
    if not _tunggu_siap():
        raise SystemExit("Server Streamlit gagal dimulai.")
    import webview
    webview.create_window("NutriScale SPPG", URL, width=1280, height=820, min_size=(1024, 700))
    webview.start(icon=str(ICON_PATH) if ICON_PATH.exists() else None)
    os._exit(0)  # hentikan thread server Streamlit saat jendela ditutup


if __name__ == "__main__":
    main()
