"""Two-hop protocol bench. Only localhost, no UART writes or radio drivers."""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
import json
import math
import secrets
import struct
import threading
import time
import webbrowser
import zlib
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from pathlib import Path

from openhd_ground import LOCAL, Route, Status, frames, mav, state, udp, unique, validate
from openhd_sample import heartbeat, packet, pattern

LANES = ("rc", "link", "mav", "video")
TTL = dict(rc=.30, link=2, mav=3, video=2)
SLOTS = ("S01", "S02", "S03")
HEADER = struct.Struct("!4sQBBBQd")
LANE_OFFSET = struct.calcsize("!4sQB")
CRC = struct.Struct("!I")


def crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ (0xD5 if crc & 128 else 0)) & 255
    return crc


def crsf(kind, payload):
    body = bytes([kind]) + payload
    return bytes([0xc8, len(body)+1]) + body + bytes([crc8(body)])


def channels(values):
    if len(values) != 16 or any(type(v) is not int or not 0 <= v <= 2047 for v in values):
        raise ValueError("16 unsigned 11-bit channels required")
    return crsf(0x16, sum(v << (11*i) for i,v in enumerate(values)).to_bytes(22, "little"))


def parse_crsf(lane, raw):
    size, kind = (26, 0x16) if lane == "rc" else (14, 0x14)
    if (len(raw) != size or raw[:3] != bytes([0xc8,size-2,kind])
            or crc8(raw[2:-1]) != raw[-1]):
        return None
    if lane == "rc":
        value = int.from_bytes(raw[3:-1], "little")
        return [(value >> (11*i)) & 2047 for i in range(16)]
    a, b, quality, snr, antenna, _, _, _, down, _ = struct.unpack("!BBBbBBBBBb", raw[3:-1])
    if antenna > 1 or max(quality,down) > 100:
        return None
    strength = (a,b)[antenna]
    return dict(dbm=-strength if 0 < strength <= 150 else None, lq=quality, snr=snr)


def check(config):
    if not isinstance(config,dict) or set(config) != {"http","route","rc_in","link_in"}:
        raise ValueError("expected http, route, rc_in, link_in")
    r = config["route"]
    validate(dict(http=config["http"], routes=[r]))
    if r["slot"] not in SLOTS or r["ssrc"] is None:
        raise ValueError("explicit child and SSRC required")
    used = {14551, r["video_in"],r["video_out"],r["mav_in"],r["mav_out"]}
    for port in (config["rc_in"],config["link_in"]):
        if type(port) is not int or not 1024 <= port <= 65535 or port in used:
            raise ValueError("invalid or overlapping CRSF port")
        used.add(port)
    return config


def envelope(session, slot, lane, seq, stamp, body):
    data = HEADER.pack(b"LY13", session, SLOTS.index(slot), LANES.index(lane),
                       int(lane == "rc"), seq, stamp) + body
    return data + CRC.pack(zlib.crc32(data))


class Gate:
    """Each hop validates its own session, freshness, sequence and protocol."""
    def __init__(self, session, spec):
        self.session = session
        self.route = Route(spec)
        self.last = dict.fromkeys(LANES, 0)
        self.drop = 0

    def accept(self, wire, now):
        self.drop += 1
        if (len(wire) <= HEADER.size + CRC.size or
                CRC.unpack(wire[-4:])[0] != zlib.crc32(wire[:-4])):
            return
        magic, session, slot, code, direction, seq, stamp = HEADER.unpack_from(wire)
        if (magic != b"LY13" or session != self.session or code >= len(LANES)
                or slot != SLOTS.index(self.route.spec["slot"])):
            return
        lane = LANES[code]
        if (direction != int(lane == "rc") or seq <= self.last[lane]
                or not 0 <= now-stamp < min(TTL[lane], 1.0)):
            return
        body = wire[HEADER.size:-4]
        if lane in ("rc","link"):
            if parse_crsf(lane, body) is None:
                return
        elif lane == "mav":
            body = b"".join(self.route.telemetry(body,now))
            if not body:
                return
        elif not list(self.route.video(body,now)):
            return
        self.last[lane] = seq
        self.drop -= 1
        return lane,seq,stamp,body


def pair(stack):
    left, right = (stack.enter_context(udp()) for _ in range(2))
    left.connect(right.getsockname())
    right.connect(left.getsockname())
    return left,right


def drain(sock):
    for _ in range(256):
        try:
            buf, peer = sock.recvfrom(65535)
        except (BlockingIOError, ConnectionResetError):
            break
        if peer[0] == LOCAL:
            yield buf


class Bench:
    """A local source, mother and monitor endpoint, joined by two UDP hops."""
    def __init__(self, config=None):
        self.config = check(config) if config is not None else None
        self.demo = self.config is None
        self.stack = ExitStack()
        self.inputs = {}
        self.guard = threading.Lock()
        self.token = secrets.token_hex(16)
        try:
            if not self.demo:
                for k in LANES:
                    p = (config if k in ("rc","link") else config["route"])[k+"_in"]
                    self.inputs[k] = self.stack.enter_context(udp(p))
                self.output = self.stack.enter_context(udp())
            self.ground, self.mother_g = pair(self.stack)
            self.child, self.mother_c = pair(self.stack)
            self.nals = list(pattern()) if self.demo else []
            self.reset("S01" if self.demo else config["route"]["slot"])
        except Exception:
            self.close()
            raise

    def close(self):
        self.stack.close()

    def reset(self, slot):
        if slot not in SLOTS or (not self.demo and slot != self.config["route"]["slot"]):
            raise ValueError("slot")
        i = SLOTS.index(slot)
        self.spec = (dict(slot=slot,sysid=2+i,ssrc=7301+i,pt=96) if self.demo
                     else self.config["route"].copy())
        self.session = secrets.randbits(64)
        self.hub, self.sink = (Gate(self.session,self.spec) for _ in range(2))
        self.sent, self.hopped, self.received = (dict.fromkeys(LANES,0) for _ in range(3))
        self.at = dict.fromkeys(LANES)
        self.values = {}
        self.mav_frames = self.errors = self.altitude = 0
        self.altitude_at = None
        self.disabled = set()
        self.start = time.monotonic()
        self.tick = self.link_tick = -1

    def inject(self,lane,body,now):
        if not body or len(body) > 65472:
            self.errors += 1
            return
        seq = self.sent[lane]+1
        buf = envelope(self.session,self.spec["slot"],lane,seq,now,body)
        try:
            (self.ground if lane=="rc" else self.child).send(buf)
            self.sent[lane] = seq
        except OSError:
            self.errors += 1

    def relay(self):
        for src,dst,up in ((self.mother_g,self.mother_c,True),(self.mother_c,self.mother_g,False)):
            for buf in drain(src):
                if len(buf) < HEADER.size or (buf[LANE_OFFSET] == 0) != up:
                    self.hub.drop += 1
                    continue
                item = self.hub.accept(buf,time.monotonic())
                if item is None:
                    continue
                k,seq,stamp,body = item
                if k in self.disabled:
                    continue
                try:
                    dst.send(envelope(self.session,self.spec["slot"],k,seq,stamp,body))
                    self.hopped[k] += 1
                except OSError:
                    self.errors += 1

    def consume(self):
        for sock,up in ((self.child,True),(self.ground,False)):
            for buf in drain(sock):
                now = time.monotonic()
                if len(buf) < HEADER.size or (buf[LANE_OFFSET] == 0) != up:
                    self.sink.drop += 1
                    continue
                item = self.sink.accept(buf,now)
                if item is None:
                    continue
                k,seq,stamp,body = item
                self.received[k] += 1
                self.at[k] = stamp
                if k in ("rc","link"):
                    self.values[k] = parse_crsf(k,body)
                elif k == "mav":
                    for msg,_ in frames(body):
                        self.mav_frames += 1
                        if msg.get_msgId() == 33:
                            self.altitude_at = stamp
                            self.altitude = msg.relative_alt / 1000
                if not self.demo and k in ("mav","video"):
                    try:
                        self.output.sendto(body,(LOCAL,self.spec[k+"_out"]))
                    except OSError:
                        self.errors += 1
                yield k,seq,body

    def simulate(self, now):
        tick = int((now-self.start)*25)
        if tick <= self.tick:
            return
        self.tick = tick
        sid = self.spec["sysid"]
        values = [992+round(470*math.sin(tick/15+i*1.7)) for i in range(16)]
        self.inject("rc",channels(values),now)
        if tick//5 != self.link_tick:
            self.link_tick = tick//5
            self.inject("link",crsf(0x14,bytes([61+sid,72,98,9,0,1,2,66,96,8])),now)
            encoder = mav.MAVLink(None,srcSystem=sid,srcComponent=1)
            alt = 25000+int(2200*math.sin(tick/30))
            msg = mav.MAVLink_global_position_int_message(tick*40 % (1<<32),0,0,alt,alt,0,0,0,65535)
            self.inject("mav",heartbeat(sid)+msg.pack(encoder),now)
            for i,nal in enumerate(self.nals):
                self.inject("video",packet(tick//5*len(self.nals)+i,self.spec["ssrc"],nal,
                                           i==len(self.nals)-1,tick//5*18000),now)

    def step(self):
        with self.guard:
            if self.demo:
                self.simulate(time.monotonic())
            for k,sock in self.inputs.items():
                for data in drain(sock):
                    self.inject(k,data,time.monotonic())
            self.relay()
            for _ in self.consume():
                pass

    def report(self):
        with self.guard:
            now = time.monotonic()
            health = {k:state(self.at[k],now,TTL[k]) for k in LANES}
            health["mav"] = state(self.sink.route.heart_at,now,TTL["mav"])
            return dict(version="lingyuan-relay/1",source="synthetic" if self.demo else "local-udp",
                        slot=self.spec["slot"],sysid=self.spec["sysid"],ssrc=self.spec["ssrc"],
                        sent=self.sent.copy(),relay=self.hopped.copy(),received=self.received.copy(),
                        state=health,paused=sorted(self.disabled),reject=self.hub.drop+self.sink.drop,
                        errors=self.errors,mav_frames=self.mav_frames,
                        altitude_m=self.altitude if health["mav"]=="LIVE" and
                        state(self.altitude_at,now,3)=="LIVE" else None,
                        channels=self.values.get("rc") if health["rc"]=="LIVE" else None,
                        stats=self.values.get("link") if health["link"]=="LIVE" else None)

    def act(self,action):
        with self.guard:
            if not self.demo:
                return False
            if action in SLOTS:
                self.reset(action)
            elif action in LANES:
                self.disabled.symmetric_difference_update([action])
            else:
                return False
            return True


class Handler(Status):
    def do_GET(self):
        self.server.snapshot = json.dumps(self.server.bench.report()).encode()
        super().do_GET()

    def do_POST(self):
        host = f"{LOCAL}:{self.server.server_port}"
        bench = self.server.bench
        if (not bench.demo or self.path != "/simulate" or self.headers.get("Host")!=host
                or self.headers.get("Origin")!="http://"+host
                or self.headers.get("X-Lab") != bench.token):
            return self.send_error(403)
        if self.headers.get("Content-Length") not in ("2","3","4","5"):
            return self.send_error(400)
        if not bench.act(self.rfile.read(int(self.headers["Content-Length"])).decode("ascii","replace")):
            return self.send_error(400)
        self.send_response(204)
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group(required=True)
    flags.add_argument("--demo",action="store_true")
    flags.add_argument("--config",type=Path)
    parser.add_argument("--open",action="store_true")
    args = parser.parse_args()
    config = None if args.demo else check(json.loads(args.config.read_text("utf-8-sig"),object_pairs_hook=unique))
    bench = Bench(config)
    try:
        with ThreadingHTTPServer((LOCAL,0 if args.demo else config["http"]),Handler) as server:
            server.bench = bench
            server.page = Path(__file__).with_name("relay.html").read_bytes().replace(b"__LAB__",bench.token.encode())
            addr = f"http://{LOCAL}:{server.server_port}"
            threading.Thread(target=server.serve_forever,daemon=True).start()
            print(addr,flush=True)
            if args.open:
                webbrowser.open(addr)
            while True:
                bench.step()
                time.sleep(.003)
    finally:
        bench.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
