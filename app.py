"""Read-only finance API and authenticated gateway inbox. WSGI entry point: app:app."""
import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import threading
from http import HTTPStatus
from pathlib import Path
from wsgiref.simple_server import make_server, WSGIRequestHandler
from ledger_db import connect, evidence, load_reports, receive
from reconcile import export, reconcile

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("LEDGER_DB", ROOT / "demo.sqlite"))
SECRET = os.environ.get("WEBHOOK_SECRET", "")
_cache = {}
_lock = threading.Lock()


def report():
    with _lock:
        with connect(DB) as db:
            key = db.execute("""SELECT period,(SELECT count(*) FROM inbox i WHERE i.period=a.period)
                                FROM active a""").fetchone()
        if key not in _cache:
            _cache.clear()
            _cache[key] = reconcile(*evidence(DB))
        return _cache[key]


def app(env, start_response):
    def reply(status, data, mime="application/json; charset=utf-8", headers=()):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        start_response(f"{status} {HTTPStatus(status).phrase}", [
            ("Content-Type", mime), ("Content-Length", str(len(data))),
            ("X-Content-Type-Options","nosniff"), ("Cache-Control","no-store"),
            ("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'"),
            *headers])
        return [data]

    path = env["PATH_INFO"]
    if path == "/webhooks/payments" and env["REQUEST_METHOD"] == "POST":
        length = env.get("CONTENT_LENGTH","") or "0"
        if not length.isdigit() or len(length)>6 or not 0 < int(length) <= 16384:
            return reply(413, {"error":"Bad body size"})
        code = receive(DB, SECRET, env["wsgi.input"].read(int(length)),
                       env.get("HTTP_X_SIGNATURE",""), env.get("HTTP_X_EVENT_ID",""))
        return reply(code, {"accepted":code in (200,201), "duplicate":code==200})
    if env["REQUEST_METHOD"] != "GET":
        return reply(405, {"error":"Method not allowed"})
    static = {"/":("index.html","text/html"),"/ui.js":("ui.js","text/javascript"),
              "/style.css":("style.css","text/css")}
    if path in static:
        file, mime = static[path]
        return reply(200, (ROOT/"web"/file).read_bytes(), mime+"; charset=utf-8")
    if path == "/health":
        return reply(200, {"database":DB.is_file(), "webhook_configured":bool(SECRET)})
    if path == "/api/report":
        return reply(200, {k:v for k,v in report().items() if k!="history"})
    if path == "/api/count":
        with connect(DB) as db:
            n = db.execute("SELECT count(*) FROM inbox WHERE period=(SELECT period FROM active)").fetchone()[0]
        return reply(200, {"events":n})
    if path == "/api/exceptions.csv":
        return reply(200, export(report()["findings"]).encode(), "text/csv; charset=utf-8",
                     [("Content-Disposition",'attachment; filename="exceptions.csv"')])
    if re.fullmatch(r"/api/orders/[A-Za-z0-9_-]+", path):
        oid = path.rsplit("/",1)[1]
        steps = report()["history"].get(oid)
        return reply(200 if steps else 404, {"order_id":oid,"history":steps or []})
    return reply(404, {"error":"Not found"})


class Quiet(WSGIRequestHandler):
    def log_message(self,*args):
        pass


def replay(folder):
    """Run the supplied mock gateway against a temporary, loopback-only listener."""
    global SECRET
    old = SECRET
    SECRET = secrets.token_hex(32)
    try:
        # Keep one connection open to avoid checkpointing SQLite after each delivery.
        with connect(DB) as keep_open, make_server("127.0.0.1", 0, app, handler_class=Quiet) as srv:
            keep_open.execute("SELECT count(*) FROM active").fetchone()
            worker = threading.Thread(target=srv.serve_forever, daemon=True)
            worker.start()
            try:
                url = f"http://127.0.0.1:{srv.server_port}/webhooks/payments"
                # Use the reviewed emitter shipped in the original challenge pack.
                result = subprocess.run([sys.executable,str(ROOT/"data"/"webhook_emitter.py"),
                    "--events",str(folder/"webhook_events.jsonl"),"--url",url,"--secret",SECRET],
                    capture_output=True,text=True)
                if result.returncode:
                    raise RuntimeError("Local replay failed. Check the supplied data folder and emitter.")
                print(result.stdout.strip(),flush=True)
            finally:
                srv.shutdown()
                worker.join()
    finally:
        SECRET = old


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data",type=Path,default=ROOT/"data")
    parser.add_argument("--port",type=int,default=8000)
    parser.add_argument("--replay",action="store_true", help="Run the local test gateway again")
    parser.add_argument("--no-replay",action="store_true", help="Use reports and existing verified events only")
    parser.add_argument("--export-only",action="store_true")
    args = parser.parse_args()
    print("Loading reports into SQLite...",flush=True)
    load_reports(DB, args.data)
    events_file = args.data/"webhook_events.jsonl"
    with connect(DB) as db:
        saved = db.execute("SELECT count(*) FROM inbox WHERE period=(SELECT period FROM active)").fetchone()[0]
    if not args.no_replay and events_file.exists():
        with events_file.open(encoding="utf-8") as source:
            needs_replay = args.replay or saved < sum(1 for line in source if line.strip())
    else:
        needs_replay = False
    if needs_replay:
        print("Replaying signed events locally. One invalid signature is expected.",flush=True)
        replay(args.data)
    data = report()
    out = ROOT/"output"
    out.mkdir(exist_ok=True)
    (out/"exceptions.csv").write_bytes(export(data["findings"]).encode())
    print(f"{data['orders']} orders | {data['events']} distinct events | {len(data['findings'])} findings",flush=True)
    if not args.export_only:
        print(f"Open http://127.0.0.1:{args.port} in a browser. Press Ctrl+C to stop.",flush=True)
        with make_server("127.0.0.1",args.port,app,handler_class=Quiet) as server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
