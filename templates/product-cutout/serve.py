"""Serve a review page on the LAN, and accept the page's saved angles.

Usage: python3 serve.py PAGE_DIR [--port 8765]
GET serves PAGE_DIR; POST /angles.json (JSON object of name -> degrees, <256 KB)
writes PAGE_DIR/angles.json. Nothing else is writable.
"""
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path.split("?")[0] != "/angles.json":
            return self.send_error(404)
        n = int(self.headers.get("Content-Length", 0))
        if n > 262144:
            return self.send_error(413)
        try:
            data = json.loads(self.rfile.read(n))
            assert isinstance(data, dict) and all(isinstance(v, (int, float)) for v in data.values())
        except Exception:
            return self.send_error(400)
        (Path(self.directory) / "angles.json").write_text(json.dumps(data, indent=1, sort_keys=True))
        self.send_response(204)
        self.end_headers()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    root = sys.argv[1]
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
    ThreadingHTTPServer(("0.0.0.0", port), partial(Handler, directory=root)).serve_forever()
