"""Read-only, loopback-only UI. The browser can only query the loaded snapshot."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .edgar import concept_url
from .engine import audit, collect

WEB = Path(__file__).with_name("web")
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


class Snapshot:
    def __init__(self, docs, demo=False):
        groups = collect(docs)
        if not groups:
            raise ValueError("No eligible 10-K, 10-Q or amendment records in this snapshot.")
        self.series = []
        catalog = []
        names = {int(doc["cik"]): doc["entityName"] for doc in docs}
        # Show the latest ending periods first, then the longest duration.
        for key in sorted(groups, key=lambda k: (k.end, k.days or 0), reverse=True):
            self.series.append(groups[key])
            catalog.append({
                "issuer": names[key.cik], "cik": key.cik, "tag": key.tag, "unit": key.unit,
                "taxonomy": key.taxonomy, "days": key.days, "end": key.end.isoformat(),
                "start": key.start.isoformat() if key.start else None,
                "api": concept_url(key.cik, key.tag, key.taxonomy),
            })
        self.catalog = {"demo": demo, "series": catalog}

    def query(self, query_string):
        fields = parse_qs(query_string, keep_blank_values=True, strict_parsing=True,
                          max_num_fields=4)
        if set(fields) != {"series", "cutoff", "op", "threshold"}:
            raise ValueError("Provide a series, cutoff, comparison and threshold.")
        index = int(fields["series"][0])
        if not 0 <= index < len(self.series):
            raise ValueError("Unknown series.")
        return audit(self.series[index], fields["cutoff"][0], fields["op"][0],
                     fields["threshold"][0])


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, content_type="application/json", status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        port = self.server.server_port
        if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return self.reply({"error": "Local requests only."}, status=403)
        try:
            request = urlsplit(self.path)
            if request.path in ASSETS:
                file, mime = ASSETS[request.path]
                return self.reply((WEB / file).read_bytes(), mime)
            if request.path == "/api/catalog":
                return self.reply(self.server.snapshot.catalog)
            if request.path == "/api/audit":
                return self.reply(self.server.snapshot.query(request.query))
            return self.reply({"error": "Unknown route."}, status=404)
        except ValueError as exc:
            return self.reply({"error": str(exc)}, status=400)

    def log_message(self, *args):
        pass  # keep local screen parameters out of logs


def server(snapshot, port):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.snapshot = snapshot
    return httpd
