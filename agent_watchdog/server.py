"""Read-only loopback UI with a per-launch URL and no external assets."""
import io
import json
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .policy import BASE
from .store import Store


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            return self.send_error(403)
        path = urlsplit(self.path).path
        if not path.startswith(self.server.prefix):
            return self.send_error(404)
        key = path[len(self.server.prefix):]
        download = None
        if key in ("", "app.js", "style.css"):
            kind = {"": "text/html", "app.js": "text/javascript", "style.css": "text/css"}[key]
            body = (BASE / "web" / (key or "index.html")).read_bytes()
        else:
            db = Store()
            try:
                kind = "application/json"
                if key == "sessions":
                    body = json.dumps(db.sessions()).encode()
                elif key.startswith(("events/", "export/")):
                    s = db.session(key.split("/")[1])
                    if key.startswith("export/"):
                        stream = io.StringIO()
                        db.export(s, stream)
                        body = stream.getvalue().encode()
                        download = s["id"] + ".jsonl"
                        kind = "application/x-ndjson"
                    else:
                        body = json.dumps(list(db.events(s["id"]))).encode()
                else:
                    return self.send_error(404)
            except ValueError:
                return self.send_error(404)
            finally:
                db.close()
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def server(port):
    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    http.prefix = "/" + secrets.token_urlsafe(20) + "/"
    return http


def serve(port, auto):
    with server(port) as http:
        url = f"http://127.0.0.1:{http.server_port}{http.prefix}"
        print(url, flush=True)
        if auto:
            webbrowser.open(url)
        http.serve_forever()
