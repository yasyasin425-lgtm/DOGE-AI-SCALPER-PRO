"""
DOGE AI SCALPER PRO
Render Server V1.0
READ-ONLY TEST MODE
"""

import os
import json
import threading

from http.server import (
    BaseHTTPRequestHandler,
    ThreadingHTTPServer,
)

import config


PORT = int(os.environ.get("PORT", "10000"))

STATUS_LOCK = threading.Lock()

STATUS = {
    "service": "DOGE AI SCALPER PRO",
    "version": "1.0",
    "mode": "DRY_RUN",
    "live_trading": False,
    "database_writes": False,
    "engine_status": "STARTING",
}


# ==========================================
# 1. SAFETY
# ==========================================

def validate_safety():

    if config.PAPER_TRADING is not True:
        raise RuntimeError("Paper mode required.")

    if config.LIVE_TRADING is not False:
        raise RuntimeError("Live trading forbidden.")

    if config.ENGINE_ENABLED is not False:
        raise RuntimeError("Engine activation blocked.")

    if config.ENABLE_DATABASE_WRITES is not False:
        raise RuntimeError("Database writes blocked.")


# ==========================================
# 2. STATUS
# ==========================================

def update_status(value):

    with STATUS_LOCK:
        STATUS["engine_status"] = value


def get_status():

    with STATUS_LOCK:
        return dict(STATUS)


# ==========================================
# 3. ENGINE WORKER
# ==========================================

def engine_worker():

    try:

        validate_safety()

        from runner import run_loop

        update_status("RUNNING")

        print(
            "RENDER ENGINE STARTED",
            flush=True,
        )

        print(
            "MODE: DRY RUN",
            flush=True,
        )

        result = run_loop(
            enable_write=False,
            max_cycles=None,
        )

        update_status("STOPPED")

        print(
            "ENGINE STOPPED",
            flush=True,
        )

    except Exception as error:

        update_status("ERROR")

        print(
            "ENGINE ERROR:",
            type(error).__name__,
            flush=True,
        )


# ==========================================
# 4. HTTP SERVER
# ==========================================

class HealthHandler(BaseHTTPRequestHandler):

    def do_GET(self):

        if self.path not in ("/", "/health"):

            self.send_error(404)

            return

        status = get_status()

        healthy = (
            status["engine_status"] == "RUNNING"
        )

        body = json.dumps(
            status
        ).encode("utf-8")

        self.send_response(
            200 if healthy else 503
        )

        self.send_header(
            "Content-Type",
            "application/json",
        )

        self.send_header(
            "Content-Length",
            str(len(body)),
        )

        self.send_header(
            "Cache-Control",
            "no-store",
        )

        self.end_headers()

        self.wfile.write(body)

    def log_message(self, format, *args):

        return


# ==========================================
# 5. START SERVICE
# ==========================================

def main():

    validate_safety()

    server = ThreadingHTTPServer(
        ("0.0.0.0", PORT),
        HealthHandler,
    )

    worker = threading.Thread(
        target=engine_worker,
        daemon=True,
    )

    worker.start()

    print(
        f"HTTP SERVER STARTED ON PORT {PORT}",
        flush=True,
    )

    try:

        server.serve_forever()

    finally:

        server.server_close()


if __name__ == "__main__":

    main()
