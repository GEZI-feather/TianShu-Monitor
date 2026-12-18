"""Two-hop verification with independent receive-side comparison and H.264 decode."""
# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import json
import tempfile
import time
from pathlib import Path

import cv2
from relay import Bench,SLOTS,channels,crsf,heartbeat,mav,packet


def transfer(bench, k, body):
    bench.inject(k, body, time.monotonic())
    bench.relay()
    got = list(bench.consume())
    if got != [(k,bench.sent[k],body)]:
        raise AssertionError((k,bench.sent[k],len(got)))
    return got[0][2]


def check():
    result = []
    bench = Bench()
    try:
        for slot in SLOTS:
            bench.reset(slot)
            sid = bench.spec["sysid"]
            media = bytearray()
            encoder = mav.MAVLink(None,srcSystem=sid,srcComponent=1)
            for tick in range(100):
                expected = [(tick*31+i*7)%2048 for i in range(16)]
                transfer(bench,"rc",channels(expected))
                assert bench.report()["channels"] == expected
                if tick % 10:
                    continue
                transfer(bench,"link",crsf(20,bytes([65,64,95,8,0,2,1,52,99,7])))
                msg = mav.MAVLink_global_position_int_message(tick*10,0,0,0,12000+tick,0,0,0,65535)
                transfer(bench,"mav",heartbeat(sid)+msg.pack(encoder))
                assert bench.report()["altitude_m"] == (12000+tick)/1000
                for i,nal in enumerate(bench.nals):
                    blob = packet(bench.sent["video"],bench.spec["ssrc"],nal,
                                  i==len(bench.nals)-1,tick*900)
                    payload = transfer(bench,"video",blob)[12:]
                    if payload[0]&31 == 28:
                        if payload[1]&128:
                            media.extend(b"\0\0\0\1"+bytes([(payload[0]&224)|(payload[1]&31)]))
                        media.extend(payload[2:])
                    else:
                        media.extend(b"\0\0\0\1"+payload)
            with tempfile.TemporaryDirectory() as td:
                path = Path(td)/"output.h264"
                path.write_bytes(media)
                cap = cv2.VideoCapture(str(path),cv2.CAP_FFMPEG)
                count = 0
                try:
                    while True:
                        ok,frame = cap.read()
                        if not ok:
                            break
                        assert frame.shape == (180,320,3) and frame.std()>20
                        count += 1
                finally:
                    cap.release()
            data = bench.report()
            assert count == 10 and data["reject"] == data["errors"] == 0
            assert data["sent"] == data["relay"] == data["received"]
            result.append(dict(slot=slot,identical=data["received"],mav_frames=data["mav_frames"],
                               decoded=count,sha256=hashlib.sha256(media).hexdigest()))
    finally:
        bench.close()
    return dict(source="synthetic",software="PASS",hardware="UNKNOWN",rounds=result)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    print(json.dumps(check(),indent=2))
