"""Isolated local RTP and heartbeat sources plus independent UDP sinks."""
# SPDX-License-Identifier: GPL-3.0-only
import socket
import struct
import time
from pathlib import Path

from pymavlink.dialects.v20 import ardupilotmega as mav


def heartbeat(sysid, component=1, v1=False):
    encoder = mav.MAVLink(None, srcSystem=sysid, srcComponent=component)
    return bytes(mav.MAVLink_heartbeat_message(2, 3, 0, 4, 3, 3).pack(encoder, force_mavlink1=v1))


def pattern():
    data = Path(__file__).with_name("configs").joinpath("pattern.h264").read_bytes()
    for nal in data.split(b"\0\0\0\1")[1:]:
        if len(nal) <= 1000:
            yield nal
            continue
        for pos in range(1, len(nal), 998):
            fu = (nal[0] & 31) | (128 if pos == 1 else 0) | (64 if pos + 998 >= len(nal) else 0)
            yield bytes([(nal[0] & 224) | 28, fu]) + nal[pos:pos+998]


def packet(seq, ssrc, nal, mark=True, ts=0, pt=96):
    return struct.pack("!BBHII", 128, (128 if mark else 0) | pt,
                       seq % 65536, ts % 2**32, ssrc) + nal


class Sample:
    def __init__(self):
        from openhd_ground import LOCAL, udp
        self.tx = udp()
        self.rx, self.count = {}, {}
        self.local = LOCAL
        routes = []
        reserved = []
        with socket.socket() as s:
            s.bind((LOCAL, 0))
            http = s.getsockname()[1]
        for i, slot in enumerate(("GM", "S01")):
            row = dict(slot=slot, sysid=i+1, pt=96, ssrc=7100+i)
            for kind in ("video", "mav"):
                src, dst = udp(), udp()
                reserved.append(src)
                row[kind+"_in"] = src.getsockname()[1]
                row[kind+"_out"] = dst.getsockname()[1]
                self.rx[slot, kind] = dst
                self.count[slot+"_"+kind] = 0
            routes.append(row)
        self.config = dict(http=http, routes=routes)
        for src in reserved:
            src.close()
        self.nals = list(pattern())
        self.start = time.monotonic()
        self.tick = -1
        self.phase = ""

    def send(self, row, kind, data):
        self.tx.sendto(data, (self.local, row[kind+"_in"]))

    def step(self):
        for key, sock in self.rx.items():
            while True:
                try:
                    sock.recvfrom(65535)
                    self.count["_".join(key)] += 1
                except BlockingIOError:
                    break
        tick = int((time.monotonic() - self.start) * 10)
        if tick == self.tick:
            return
        self.tick = tick
        sec = tick // 10 % 24
        self.phase = ("S01 图传中断" if 6 <= sec < 11 else "GM 心跳中断" if 14 <= sec < 20
                      else "双路接收")
        for row in self.config["routes"]:
            if not (row["slot"] == "GM" and 14 <= sec < 20):
                if tick % 5 == 0:
                    self.send(row, "mav", heartbeat(row["sysid"]))
            if row["slot"] == "S01" and 6 <= sec < 11:
                continue
            for i, nal in enumerate(self.nals):
                self.send(row, "video", packet(tick*len(self.nals)+i, row["ssrc"], nal,
                                               i == len(self.nals)-1, tick*9000))

    def stats(self):
        return dict(phase=self.phase, received=self.count.copy())

    def close(self):
        self.tx.close()
        for sock in self.rx.values():
            sock.close()
