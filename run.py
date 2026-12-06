import socket
import threading
import time
import webbrowser
import uvicorn

from app.config import settings


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def _open_browser():
    time.sleep(1.5)
    webbrowser.open(f"http://127.0.0.1:{settings.PORT}")


if __name__ == "__main__":
    lan_ip = _get_lan_ip()
    print(f"Local URL:   http://127.0.0.1:{settings.PORT}")
    print(f"Android LAN: http://{lan_ip}:{settings.PORT}  (Enter this in ForexNews AI Android APK 'Server URL')")
    threading.Thread(target=_open_browser, daemon=True).start()
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=False,
        log_level=settings.LOG_LEVEL.lower(),
    )
