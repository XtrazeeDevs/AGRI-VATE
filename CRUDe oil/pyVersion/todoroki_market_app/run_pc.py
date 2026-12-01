import os
import socket
import threading
import time
import webbrowser

from app import app, init_db

HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "5000"))


def get_lan_ip():
    """Best-effort local network IP for phones/tablets on the same Wi-Fi."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # No packet is sent; this selects the network interface in use.
        sock.connect(("192.0.2.1", 80))
        return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "YOUR-PC-IP"
    finally:
        sock.close()


def open_browser():
    time.sleep(1.2)
    webbrowser.open(f"http://127.0.0.1:{PORT}")


if __name__ == "__main__":
    init_db()
    lan_ip = get_lan_ip()
    print("\nTodoroki Market is running.")
    print(f"On this PC:  http://127.0.0.1:{PORT}")
    print(f"On your phone (same Wi-Fi): http://{lan_ip}:{PORT}")
    print("Keep this window open while using the app.\n")
    threading.Thread(target=open_browser, daemon=True).start()
    app.run(host=HOST, port=PORT, debug=False)
