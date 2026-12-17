"""Loopback downlink adapter. No serial, RF or control transmit path."""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
import json
import selectors
import socket
import struct
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pymavlink.dialects.v20 import ardupilotmega as mav
from elrs_demo.forwarding import KEYS, observations, unique

LOCAL = "127.0.0.1"
VIDEO_TTL, HEART_TTL = 2, 3
UDP_KEYS = ("video_in", "video_out", "mav_in", "mav_out")
FIELDS = {"slot", "sysid", "pt", "ssrc", *UDP_KEYS}
ALLOWED = {0, 1, 24, 30, 33, 74}  # HEARTBEAT, SYS_STATUS, GPS_RAW_INT, ATTITUDE, GLOBAL_POSITION_INT, VFR_HUD


def validate(config):
    if (not isinstance(config, dict) or set(config) != {"routes", "http"} or
            not isinstance(config["routes"], list) or not 1 <= len(config["routes"]) <= len(KEYS)):
        raise ValueError("expected http and 1..4 routes")
    used = {14551}  # never use the Ground uplink
    slots, ids = set(), set()
    for r in config["routes"]:
        if (not isinstance(r, dict) or set(r) != FIELDS or r["slot"] not in KEYS or
                r["slot"] in slots or type(r["sysid"]) != int or not 1 <= r["sysid"] <= 255 or
                r["sysid"] in ids or type(r["pt"]) != int or not 96 <= r["pt"] <= 127 or
                (r["ssrc"] is not None and (type(r["ssrc"]) != int or not 0 <= r["ssrc"] < 2**32))):
            raise ValueError("invalid or duplicate route")
        slots.add(r["slot"])
        ids.add(r["sysid"])
        for key in UDP_KEYS:
            port = r[key]
            if type(port) != int or not 1024 <= port <= 65535 or port in used:
                raise ValueError("invalid, reserved or overlapping UDP port")
            used.add(port)
    if type(config["http"]) != int or not 1024 <= config["http"] <= 65535:
        raise ValueError("invalid HTTP port")
    return config


def rtp(data, pt):
    """Validate RTP framing and common RFC 6184 packetization mode 1 payloads."""
    if len(data) < 13 or data[0] >> 6 != 2 or data[1] & 127 != pt:
        return None
    start = 12 + 4 * (data[0] & 15)
    end = len(data)
    if data[0] & 32:
        if not data[-1]:
            return None
        end -= data[-1]
    if data[0] & 16:
        if start + 4 > end:
            return None
        start += 4 + 4 * int.from_bytes(data[start+2:start+4], "big")
    if start >= end or data[start] & 128:
        return None
    typ = data[start] & 31
    if typ == 28:  # FU-A
        if end - start < 3:
            return None
        h = data[start+1]
        if h & 32 or h & 192 == 192 or not 1 <= h & 31 <= 23:
            return None
    elif typ == 24:  # STAP-A
        pos = start + 1
        if pos >= end:
            return None
        while pos < end:
            size = int.from_bytes(data[pos:pos+2], "big")
            pos += 2
            if (size < 1 or pos + size > end or data[pos] & 128
                    or not 1 <= data[pos] & 31 <= 23):
                return None
            pos += size
    elif not 1 <= typ <= 23:
        return None
    return struct.unpack_from("!H", data, 2)[0], struct.unpack_from("!I", data, 8)[0]


def frames(raw):
    """Accept complete unsigned MAVLink v1/v2 frames, never stitch UDP sources."""
    decoder = mav.MAVLink(None)
    pos = 0
    while pos + 8 <= len(raw):
        first, size = raw[pos:pos+2]
        if first not in (253, 254):
            return
        v2 = first == 253
        flags = raw[pos+2] if v2 else 0
        end = pos + size + (12 if v2 else 8) + (13 if flags & 1 else 0)
        if end > len(raw):
            return
        chunk = raw[pos:end]
        pos = end
        msgid = int.from_bytes(chunk[7:10], "little") if v2 else chunk[5]
        if flags or msgid not in ALLOWED or not 0 < size <= mav.mavlink_map[msgid].unpacker.size:
            continue
        try:
            msg = decoder.decode(bytearray(chunk))
        except (mav.MAVError, ValueError, struct.error):
            continue
        if msg.get_msgId() == msgid:
            yield msg, chunk


def state(at, now, ttl):
    return "WAIT" if at is None else "LIVE" if now - at < ttl else "STALE"


class Route:
    def __init__(self, spec):
        self.spec = spec
        self.ssrc = spec["ssrc"]
        self.seq = self.video_at = self.heart_at = self.mode = None
        self.count = dict(video_sent=0, video_bytes=0, video_drop=0, gaps=0,
                          mav_sent=0, mav_drop=0, send_errors=0, recoveries=0)

    def video(self, data, now):
        header = rtp(data, self.spec["pt"])
        if header is None or self.ssrc not in (None, header[1]):
            self.count["video_drop"] += 1
            return
        seq, ssrc = header
        if state(self.video_at, now, VIDEO_TTL) == "STALE":
            self.count["recoveries"] += 1
        elif self.seq is not None:
            step = (seq - self.seq) & 65535
            if not 0 < step < 32768:
                self.count["video_drop"] += 1
                return
            self.count["gaps"] += step - 1
        self.seq, self.ssrc, self.video_at = seq, ssrc, now
        yield data

    def telemetry(self, data, now):
        accepted = False
        for msg, chunk in frames(data):
            if msg.get_srcSystem() != self.spec["sysid"] or msg.get_srcComponent() != 1:
                continue
            if msg.get_msgId() == 0:
                if (msg.autopilot != mav.MAV_AUTOPILOT_ARDUPILOTMEGA or
                        msg.type in (mav.MAV_TYPE_GCS, mav.MAV_TYPE_ONBOARD_CONTROLLER) or
                        msg.mavlink_version != 3):
                    continue
                self.heart_at, self.mode = now, msg.custom_mode
            elif state(self.heart_at, now, HEART_TTL) != "LIVE":
                continue
            accepted = True
            yield chunk
        if not accepted:
            self.count["mav_drop"] += 1

    def report(self, now, usb):
        heart = state(self.heart_at, now, HEART_TTL)
        return dict(**self.spec, **self.count, locked_ssrc=self.ssrc,
                    video=state(self.video_at, now, VIDEO_TTL), heartbeat=heart,
                    custom_mode=self.mode if heart == "LIVE" else None,
                    elrs_dbm=usb.get(self.spec["slot"], {}).get("dbm"))


def udp(port=0):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((LOCAL, port))
        sock.setblocking(False)
        return sock
    except Exception:
        sock.close()
        raise


class Ground:
    def __init__(self, config, usb=None):
        self.routes = [Route(r) for r in validate(config)["routes"]]
        self.usb = usb
        self.selector = selectors.DefaultSelector()
        self.sender = None
        try:
            for route in self.routes:
                for kind in ("video", "mav"):
                    self.selector.register(udp(route.spec[kind+"_in"]), selectors.EVENT_READ, (route, kind))
            self.sender = udp()
        except Exception:
            self.close()
            raise

    def step(self, timeout=.03):
        for key, _ in self.selector.select(timeout):
            route, kind = key.data
            for _ in range(32):
                try:
                    raw, peer = key.fileobj.recvfrom(65535)
                except (BlockingIOError, ConnectionResetError):
                    break
                if peer[0] != LOCAL:
                    route.count[kind+"_drop"] += 1
                    continue
                handler = route.video if kind == "video" else route.telemetry
                for payload in handler(raw, time.monotonic()):
                    try:
                        self.sender.sendto(payload, (LOCAL, route.spec[kind+"_out"]))
                    except OSError:
                        route.count["send_errors"] += 1
                        continue
                    route.count[kind+"_sent"] += 1
                    if kind == "video":
                        route.count["video_bytes"] += len(payload)

    def report(self):
        usb = observations(self.usb) or {}
        now = time.monotonic()
        return dict(version="lingyuan-ground/1", source="local-udp",
                    routes=[r.report(now, usb) for r in self.routes])

    def close(self):
        for key in list(self.selector.get_map().values()):
            key.fileobj.close()
        self.selector.close()
        if self.sender:
            self.sender.close()


class Status(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            return self.send_error(403)
        if self.path == "/":
            content, mime = self.server.page, "text/html"
        elif self.path == "/status":
            content, mime = self.server.snapshot, "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", type=Path)
    source.add_argument("--demo", action="store_true")
    parser.add_argument("--observations", type=Path)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    demo = None
    if args.demo:
        if args.observations:
            parser.error("demo cannot read USB observations")
        from openhd_sample import Sample
        demo = Sample()
        config = demo.config
    else:
        config = json.loads(args.config.read_text("utf-8-sig"), object_pairs_hook=unique)
    ground = Ground(config, args.observations)
    try:
        with ThreadingHTTPServer((LOCAL, config["http"]), Status) as server:
            server.page = Path(__file__).with_name("openhd.html").read_bytes()
            addr = f"http://{LOCAL}:{server.server_port}"
            tick = 0
            thread = None
            while True:
                if demo:
                    demo.step()
                ground.step()
                if time.monotonic() >= tick:
                    tick = time.monotonic() + .25
                    data = ground.report()
                    if demo:
                        data.update(source="synthetic", **demo.stats())
                    server.snapshot = json.dumps(data).encode()
                    if thread is None:
                        thread = threading.Thread(target=server.serve_forever, daemon=True)
                        thread.start()
                        print(addr, flush=True)
                        if args.open:
                            webbrowser.open(addr)
    finally:
        ground.close()
        if demo:
            demo.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
