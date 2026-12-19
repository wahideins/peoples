"""HTTP lokal kecil: Django mengambil hasil deteksi dari sini. Hanya mendengarkan di host yang dikonfigurasi (default 127.0.0.1)."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


def make_server(host, port, workers):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlsplit(self.path)
            q = parse_qs(u.query)
            if u.path == "/health":
                return self._send(200, {"ok": True, "cameras": {k: {"connected": w.capture.connected, "error": w.capture.error,
                                                                     "fps": w.analytics.fps} for k, w in workers.items()}})
            if u.path == "/frame":
                w = workers.get((q.get("camera") or [""])[0])
                if not w:
                    return self._send(404, {"error": "kamera tidak dideteksi"})
                try:
                    since = float(q["since"][0]) if q.get("since") else None
                except ValueError:
                    since = None
                return self._send(200, w.frame(since))
            self._send(404, {"error": "not found"})

    return ThreadingHTTPServer((host, port), Handler)
