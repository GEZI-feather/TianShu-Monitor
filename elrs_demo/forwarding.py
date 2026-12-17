"""Read-only local data plane. No command, radio or network transport."""
# SPDX-License-Identifier: GPL-3.0-only
import json
import time
import zlib
from pathlib import Path

KEYS = ("GM", "S01", "S02", "S03")
LIMIT = 2 * 1024 * 1024


def unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate key")
    return row


def observations(path):
    """An optional independent USB feed, never inferred from demo selection."""
    if not path:
        return None
    try:
        with Path(path).open("rb") as f:
            raw = f.read(8193)
        if len(raw) > 8192:
            return {}
        obj = json.loads(raw, object_pairs_hook=unique)
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(obj, dict) or obj.get("source") != "ts-usb" or obj.get("version") != "ts-monitor/1.0":
        return {}
    if isinstance(obj.get("route"),dict) and any(
            obj["route"].get(k,obj[k]) != obj[k] for k in ("source","version")):
        return {}
    now = time.time()
    result = {}
    for key in KEYS:
        row = obj.get(key)
        if not isinstance(row, dict):
            continue
        if any(row.get(k, obj[k]) != obj[k] for k in ("source", "version")):
            return {}
        at, value = row.get("at"), row.get("dbm")
        if (type(at) in (int,float) and now - 3 < at <= now
                and type(value) in (int,float) and -150 <= value < 0):
            result[key] = {"at": at, "dbm": value}
    return result


class Clip:
    def __init__(self, path):
        self.path = path
        self.cap = None

    def next_frame(self):
        import cv2
        if self.cap is None:
            self.cap = cv2.VideoCapture(str(self.path), cv2.CAP_FFMPEG)
        ok, frame = self.cap.read()
        if not ok:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.cap.read()
        if not ok:
            return None
        h, w = frame.shape[:2]
        scale = min(960 / w, 540 / h, 1)
        if scale < 1:
            frame = cv2.resize(frame, (max(1,round(w*scale)), max(1,round(h*scale))))
        ok, image = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY,85])
        return image.tobytes() if ok and image.nbytes <= LIMIT else None

    def close(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class Forwarder:
    """Independent channel switches. Only monotonically newer, current-session frames pass."""
    def __init__(self):
        self.video = self.telemetry = True
        self.seq = self.rejected = self.stats = self.discarded = 0
        self.frames = self.volume = self.pulses = 0
        self.rtt = None

    def accept(self, packet, slot, session):
        seq = packet.get("number")
        if (not slot or not session or packet.get("session") != session or
                packet.get("slot") != slot or type(seq) != int or seq <= self.seq):
            self.rejected += 1
            return None
        self.seq = seq
        out = dict(slot=slot, number=seq, values={}, jpeg=None, source=packet.get("source"))
        if self.telemetry:
            out["values"] = packet["values"]
            self.stats += 1
        blob = packet.get("jpeg")
        if not self.video:
            self.discarded += 1
        elif (not isinstance(blob,bytes) or len(blob)>LIMIT or not blob.startswith(b"\xff\xd8")
              or not blob.endswith(b"\xff\xd9") or zlib.crc32(blob)!=packet.get("crc")):
            self.rejected += 1
        else:
            self.frames += 1
            self.volume += len(blob)
            out.update(jpeg=blob, crc=f"{packet['crc']:08X}")
        return out

    def report(self):
        return dict(video=self.video, telemetry=self.telemetry, rejected=self.rejected,
                    telemetry_count=self.stats, skipped=self.discarded, pulses=self.pulses,
                    local_rtt_ms=self.rtt, sequence=self.seq)
