"""Standalone localhost launcher: python -m elrs_demo."""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
from pathlib import Path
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
    parser=argparse.ArgumentParser(description="凌渊计划 · 本机中继展台")
    parser.add_argument("--open",action="store_true")
    parser.add_argument("--video",type=Path,help="本地 MP4 或 AVI 回放")
    parser.add_argument("--observations",type=Path,help="USB 桥输出的 links.local.json，只读")
    args=parser.parse_args()
    if args.video:
        if not args.video.is_file() or args.video.suffix.lower() not in (".mp4",".avi"):
            parser.error("请选择本地 MP4 或 AVI 文件")
        runtime.video=args.video.resolve()
    if args.observations:
        if args.observations.name!="links.local.json":
            parser.error("USB 文件名须为 links.local.json")
        runtime.usb=args.observations.resolve()
    with ThreadingHTTPServer(("127.0.0.1", 8767), Handler) as server:
        url = "http://" + HOST + "/binding"
        print(url, flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            runtime.close()
