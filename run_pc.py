"""Start AGRIVATE in online mode (the standard way to run it).

What this does
  1. Starts the app on this PC (production server: waitress).
  2. Starts a Cloudflare tunnel (cloudflared) that gives the app a public https link.
  3. Prints that link. Open it on any phone, tablet or computer, on any network.

Keep this window open. When it closes, the link stops working.
See README.md for setup and for a permanent (never-changing) link.
"""
import os
import atexit
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser

os.environ.setdefault("AGRIVATE_BEHIND_PROXY", "1")

from app import app, init_db  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "5000"))
# Phones reach the app through the tunnel, so it only needs to listen on this PC.
HOST = os.environ.get("HOST", "127.0.0.1")
LOCAL_URL = f"http://127.0.0.1:{PORT}"
LINK_FILE = os.path.join(BASE_DIR, "public_link.txt")
TRY_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def read_setting(env_name, filename):
    """A setting can come from an environment variable or from a one-line text file."""
    value = os.environ.get(env_name, "").strip()
    if value:
        return value
    try:
        with open(os.path.join(BASE_DIR, filename), "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def find_cloudflared():
    found = shutil.which("cloudflared")
    if found:
        return found
    exe_name = "cloudflared.exe" if os.name == "nt" else "cloudflared"
    candidates = [
        os.path.join(BASE_DIR, exe_name),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "cloudflared", exe_name),
        os.path.join(os.environ.get("ProgramFiles", ""), "cloudflared", exe_name),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def banner(link, permanent):
    line = "=" * 66
    kind = "PERMANENT LINK" if permanent else "PUBLIC LINK (changes every time you start the app)"
    print(f"\n{line}\n  AGRIVATE is online - {kind}\n\n      {link}\n\n"
          "  Open this link on your phone or any other device.\n"
          f"  On this PC you can also use {LOCAL_URL}\n"
          "  Keep this window open while people are using the app.\n"
          f"{line}\n", flush=True)


def run_tunnel(exe):
    token = read_setting("AGRIVATE_TUNNEL_TOKEN", "tunnel_token.txt")
    if token:
        # Named tunnel: a fixed address you set up once in your Cloudflare account.
        cmd = [exe, "tunnel", "--no-autoupdate", "run", "--token", token]
        fixed = read_setting("AGRIVATE_PUBLIC_URL", "public_url.txt")
        banner(fixed or "(your fixed address from Cloudflare)", permanent=True)
    else:
        cmd = [exe, "tunnel", "--no-autoupdate", "--url", LOCAL_URL]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")

    def watch():
        shown = bool(token)
        for line in proc.stdout:
            match = TRY_URL.search(line)
            if match and not shown:
                shown = True
                banner(match.group(0), permanent=False)
                try:
                    with open(LINK_FILE, "w", encoding="utf-8") as fh:
                        fh.write(match.group(0) + "\n")
                except OSError:
                    pass
            elif " ERR " in line or "error" in line.lower():
                print("[tunnel] " + line.rstrip(), flush=True)

    threading.Thread(target=watch, daemon=True).start()
    return proc


def start_tunnel_later():
    time.sleep(1.5)  # let the server start listening first
    exe = find_cloudflared()
    if not exe:
        print("\nNO PUBLIC LINK: 'cloudflared' is not installed.\n"
              "Install it once, then start AGRIVATE again:\n"
              "    winget install --id Cloudflare.cloudflared\n"
              "(See README.md, 'Set up online access'.) The app still works on this PC.\n", flush=True)
        return
    app.config["TUNNEL_PROC"] = run_tunnel(exe)


def open_browser():
    time.sleep(1.2)
    webbrowser.open(LOCAL_URL)


def stop_tunnel():
    proc = app.config.get("TUNNEL_PROC")
    if proc and proc.poll() is None:
        proc.terminate()


if __name__ == "__main__":
    init_db()
    atexit.register(stop_tunnel)
    # Make "stop"/close signals run the cleanup too, so the tunnel never keeps running by itself.
    for sig_name in ("SIGTERM", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            signal.signal(sig, lambda *_: sys.exit(0))
    print(f"\nStarting AGRIVATE on this PC: {LOCAL_URL}")
    print("Getting the online link ready...\n", flush=True)
    threading.Thread(target=start_tunnel_later, daemon=True).start()
    if os.environ.get("AGRIVATE_NO_BROWSER") != "1":
        threading.Thread(target=open_browser, daemon=True).start()
    try:
        try:
            from waitress import serve
        except ImportError:
            print("(waitress is not installed; run: python -m pip install -r requirements.txt)")
            app.run(host=HOST, port=PORT, debug=False, threaded=True)
        else:
            serve(app, host=HOST, port=PORT, threads=8)
    finally:
        stop_tunnel()
