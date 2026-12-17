"""Passive USB monitor. Simulation runs in a new temporary directory only."""
import argparse
import json
import os
import tempfile
import time
from zipfile import ZipFile
from pathlib import Path

VERSION = "ts-monitor/1.0"
KEYS = ("GM","S01","S02","S03")
LIMITS = {"dbm":(-150,0),"loss_pct":(0,100),"rtt_ms":(0,60000)}
ROOT = Path(__file__).resolve().parents[1]


def num(x, low, high):
    return type(x) in (float,int) and low <= x <= high


def valid_ids(ids):
    return (isinstance(ids,list) and len(ids)==4 and
            all(type(x) is int and 1<=x<=239 for x in ids) and len(set(ids))==4)


def clean(raw, ids, now):
    if not valid_ids(ids):
        raise ValueError("Invalid system map")
    sanitized = {}
    for key in (*KEYS, "route"):
        row = raw.get(key)
        if not isinstance(row,dict):
            continue
        at = row.get("at")
        if type(at) not in (float,int) or not now-3 < at <= now:
            continue
        if key=="route":
            target = row.get("target")
            sid = row.get("sysid")
            if target in KEYS[1:] and type(sid) is int and sid==ids[KEYS.index(target)]:
                sanitized[key] = dict(at=at,target=target,sysid=sid)
            continue
        values = {k:row[k] for k,bounds in LIMITS.items() if num(row.get(k),*bounds)}
        if values:
            sanitized[key] = dict(at=at,**values)
    return sanitized


def publish(directory, raw, ids, source, now=None):
    now = time.time() if now is None else now
    path = directory / "links.local.json"
    snap = dict(clean(raw,ids,now), source=source, version=VERSION)
    with tempfile.NamedTemporaryFile("w", dir=directory, delete=False, encoding="utf-8") as file:
        tmp = Path(file.name)
        json.dump(snap, file, allow_nan=False)
        file.flush()
        os.fsync(file.fileno())
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return snap


def fixture(data, at):
    if data["version"] != VERSION or data["source"]!="synthetic":
        raise ValueError("Expected a synthetic v1 fixture")
    raw = {k:dict(v,at=at) for k,v in data["hops"].items()}
    raw["route"] = dict(data["route"],at=at)
    return raw


def load_sample():
    if hasattr(__loader__, "archive"):
        with ZipFile(__loader__.archive) as bundle:
            return json.loads(bundle.read("configs/sample.json"))
    return json.loads((ROOT/"configs/sample.json").read_text("utf-8"))


class Port:
    def __init__(self):
        self.boot = self.seq = self.row = self.offset = None
        self.buffer = bytearray()
        self.discard = False
        self.status = {}

    def decode(self, line, now):
        self.status = {}
        try:
            record = json.loads(line)
        except (ValueError,RecursionError):
            self.row = None
            return
        required = ("v","boot","seq","ms","valid","present","ready")
        if (not isinstance(record,dict) or any(type(record.get(k)) is not int or
                not 0<=record[k]<=4294967295 for k in required) or record["v"]!=1):
            self.row = None
            return
        self.status = {k:record[k] for k in ("ready","present","baud","channels","crc_errors","lq_pct","snr_db")
                       if type(record.get(k)) is int}
        if record["boot"] != self.boot:
            self.boot, self.seq, self.row = record["boot"], None, None
            self.offset = now - record["ms"]/1000
        if record["ready"]!=1 or record["present"]!=1 or record["valid"]!=1:
            self.row = None
            return
        if self.seq is not None and not 0 < (record["seq"]-self.seq) % (2**32) < 2**31:
            return
        self.seq = record["seq"]
        self.row = None
        if (not num(record.get("age_ms"),0,2999) or not num(record.get("lq_pct"),1,100)
                or not num(record.get("dbm"),-150,-1)):
            return
        sent = record["ms"]/1000
        self.offset = min(self.offset,now-sent)
        at = min(now,self.offset+sent) - record["age_ms"]/1000
        if now-3 < at <= now:
            self.row = dict(at=at,dbm=record["dbm"])

    def feed(self, data, now):
        for byte in data:
            if byte==10:
                if not self.discard:
                    self.decode(self.buffer,now)
                self.buffer.clear()
                self.discard=False
            elif len(self.buffer)<512:
                self.buffer.append(byte)
            else:
                self.discard=True
                self.row=None


def watch(config, once=False):
    import serial
    cfg = json.loads(config.read_text("utf-8-sig"))
    ports, ids = cfg["ports"], cfg["systems"]
    if (cfg["version"]!=VERSION or not valid_ids(ids) or not isinstance(ports,dict)
            or not set(ports)<=set(KEYS) or any(not isinstance(v,str) or not v for v in ports.values())
            or len({p.upper() for p in ports.values()})!=len(ports)):
        raise ValueError("Invalid configuration")
    dest = (config.parent / cfg["output"]).resolve()
    dest.mkdir(parents=True,exist_ok=True)
    with (dest/".ts-monitor.lock").open("a+b") as lock:
        if os.name=="nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        path = dest/"links.local.json"
        if path.exists() and json.loads(path.read_text("utf-8-sig")).get("source")!="ts-usb":
            raise ValueError("Foreign source in destination")
        devices, decoders, retry = {}, {}, {}
        previous = None
        try:
            while True:
                for key,name in ports.items():
                    if time.monotonic()<retry.get(key,0):
                        continue
                    try:
                        if key not in devices:
                            dev = serial.Serial(port=None,baudrate=115200,timeout=0)
                            dev.dtr = dev.rts = False
                            dev.port=name
                            dev.open()
                            devices[key]=dev
                            decoders[key]=Port()
                            dev.reset_input_buffer()
                        dev=devices[key]
                        if dev.in_waiting>1024:
                            dev.reset_input_buffer()
                            decoders[key]=Port()
                        decoder=decoders[key]
                        before=decoder.status
                        decoder.feed(dev.read(1024),time.time())
                        if before!=decoder.status:
                            print(json.dumps(dict(port=key,diagnostics=decoder.status)),flush=True)
                    except (OSError,serial.SerialException) as exc:
                        print(key, "UNKNOWN", str(exc),flush=True)
                        if key in devices:
                            devices.pop(key).close()
                        decoders.pop(key,None)
                        retry[key]=time.monotonic()+2
                now=time.time()
                rows=clean({k:d.row for k,d in decoders.items()},ids,now)
                if rows!=previous:
                    print(json.dumps(publish(dest,rows,ids,"ts-usb",now)),flush=True)
                    previous=rows
                if once:
                    return
                time.sleep(.05)
        finally:
            for dev in devices.values():
                dev.close()
            if not once:
                publish(dest,{},ids,"ts-usb")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--config",type=Path)
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    if args.config:
        watch(args.config,args.once)
    else:
        data=load_sample()
        with tempfile.TemporaryDirectory() as d:
            print(json.dumps(publish(Path(d),fixture(data,time.time()),data["ids"],"synthetic")))
