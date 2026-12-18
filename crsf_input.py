"""Receive-only CRSF capture adapter for the isolated local monitor."""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
import json
import socket
import time
from pathlib import Path

from relay import LOCAL, check, parse_crsf, unique


class Reader:
    def __init__(self):
        self.buf = bytearray()
        self.bad = 0

    def feed(self, data):
        self.buf.extend(data)
        while self.buf:
            start = self.buf.find(0xc8)
            if start < 0:
                self.buf.clear()
                break
            del self.buf[:start]
            if len(self.buf) < 3:
                break
            lane = {(24,0x16):"rc", (12,0x14):"link"}.get(tuple(self.buf[1:3]))
            if lane:
                size = self.buf[1]+2
                if len(self.buf) < size:
                    break
                frame = bytes(self.buf[:size])
                if parse_crsf(lane,frame) is not None:
                    del self.buf[:size]
                    yield lane,frame
                    continue
            self.bad += 1
            del self.buf[0]


def pump(stream, config, *, replay=False):
    reader = Reader()
    counts = {"rc":0, "link":0}
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as out:
        out.bind((LOCAL,0))
        while True:
            chunk = stream.read(1024 if replay else min(1024,max(1,stream.in_waiting)))
            if not chunk:
                if replay:
                    break
                continue
            for lane,raw in reader.feed(chunk):
                out.sendto(raw, (LOCAL,config[lane+"_in"]))
                counts[lane] += 1
                if replay:
                    time.sleep(.02)
    return dict(**counts,invalid=reader.bad,tail_bytes=len(reader.buf))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,required=True)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--file",type=Path)
    src.add_argument("--serial")
    parser.add_argument("--baud",type=int,choices=(416666,420000))
    args = parser.parse_args()
    config = check(json.loads(args.config.read_text("utf-8-sig"),object_pairs_hook=unique))
    if args.file:
        if args.baud:
            parser.error("--baud applies to --serial only")
        print("FILE REPLAY / synthetic timing",flush=True)
        with args.file.open("rb") as stream:
            print(pump(stream,config,replay=True))
    else:
        if not args.baud:
            parser.error("Specify the verified --baud")
        import serial
        with serial.Serial(args.serial,args.baud,timeout=.05) as port:
            pump(port,config)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
