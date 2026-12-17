"""Standalone localhost launcher: python -m elrs_demo."""
# SPDX-License-Identifier: GPL-3.0-only
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .http_ui import dispatch, runtime

HOST = "127.0.0.1:8767"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data=b"", mime="text/plain", code=200):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.path = "/binding"
        if not dispatch(self, "GET", HOST):
            self.reply(code=404)

    def do_POST(self):
        if not dispatch(self, "POST", HOST):
            self.reply(code=404)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8767), Handler) as server:
        url = "http://" + HOST + "/binding"
        print(url, flush=True)
        if "--open" in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            runtime.close()
