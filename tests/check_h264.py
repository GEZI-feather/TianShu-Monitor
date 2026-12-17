"""Offline end-to-end check. Run with both requirements files installed."""
# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import json
import tempfile
from pathlib import Path

import cv2
from openhd_ground import Ground
from openhd_sample import Sample, packet


def check():
    sim = Sample()
    ground = Ground(sim.config)
    logs = []
    try:
        with tempfile.TemporaryDirectory() as td:
            for row in sim.config["routes"]:
                out = sim.rx[row["slot"], "video"]
                out.settimeout(1)
                stream = bytearray()
                count = 0
                for frame in range(10):
                    for i, nal in enumerate(sim.nals):
                        sent = packet(count, row["ssrc"], nal, i == len(sim.nals)-1, frame*9000)
                        sim.send(row,"video",sent)
                        ground.step(1)
                        received = out.recv(65535)
                        assert received == sent
                        body = received[12:]
                        if body[0] & 31 == 28:
                            if body[1] & 128:
                                stream.extend(b"\0\0\0\1"+bytes([(body[0]&224) | (body[1]&31)]))
                            stream.extend(body[2:])
                        else:
                            stream.extend(b"\0\0\0\1"+body)
                        count += 1
                path = Path(td)/"received.h264"
                path.write_bytes(stream)
                cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
                decoded = 0
                try:
                    while True:
                        ok, image = cap.read()
                        if not ok:
                            break
                        assert image.shape == (180,320,3) and image.std() > 20
                        decoded += 1
                finally:
                    cap.release()
                assert decoded == 10
                logs.append(dict(slot=row["slot"], identical_packets=count, decoded=decoded,
                                 size=[320,180], annex_b_sha256=hashlib.sha256(stream).hexdigest()))
    finally:
        ground.close()
        sim.close()
    return dict(source="synthetic",software="PASS",hardware="UNKNOWN",streams=logs)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not disable assertions")
    print(json.dumps(check(), indent=2))
