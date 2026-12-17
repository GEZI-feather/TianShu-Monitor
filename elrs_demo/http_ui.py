"""Shared local HTTP entry points for the standalone app and Tianshu station."""
# SPDX-License-Identifier: GPL-3.0-only
import json
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from .engine import ACTIONS, Exhibit

WEB = Path(__file__).with_name("web")
runtime = Exhibit()
ticket = secrets.token_urlsafe(24)
assets = {"/binding": ("binding.html", "text/html"), "/binding.js": ("binding.js", "text/javascript"),
          "/relay.png": ("relay.png","image/png"),
          "/binding.css": ("binding.css", "text/css")}


def dispatch(handler, method, host):
    path = urlsplit(handler.path).path
    if path not in assets and not path.startswith("/api/binding/"):
        return False

    def send(code, payload):
        handler.reply(json.dumps(payload, ensure_ascii=False).encode(), "application/json", code)

    if handler.headers.get("Host") != host:
        send(403, {})
    elif method == "GET" and path in assets:
        filename, mime = assets[path]
        handler.reply((WEB / filename).read_bytes(), mime + "; charset=utf-8")
    elif method == "GET" and path == "/api/binding/state":
        try:
            send(200, dict(runtime.request("sample"), ticket=ticket))
        except RuntimeError as exc:
            send(503, dict(error=str(exc)))
    elif method == "POST" and path == "/api/binding/action":
        if handler.headers.get("Origin") != "http://" + host or handler.headers.get("X-Exhibit") != ticket:
            send(403, {})
            return True
        try:
            size = int(handler.headers.get("Content-Length", "0"))
            if not 0 < size <= 160:
                raise ValueError("请求大小无效")
            body = json.loads(handler.rfile.read(size))
            if not isinstance(body, dict) or set(body) != {"action", "slot"} or body["action"] not in ACTIONS:
                raise ValueError("未知操作")
            send(200, runtime.request(body["action"], body["slot"]))
        except (ValueError, UnicodeError) as exc:
            send(409, dict(error=str(exc)))
        except RuntimeError as exc:
            send(503, dict(error=str(exc)))
    else:
        send(404, {})
    return True
