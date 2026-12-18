"""B02: one way Ground A -> Air B. Direct isolated Ethernet + one-way UART."""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
import ipaddress
import json
import os
import re
from pathlib import Path
import selectors
import socket
import time
from openhd_ground import Route, unique, LOCAL, state
import serial

FIELDS = {"ground_ip","air_ip","ground_port","air_port","video_in","video_out",
          "telemetry_in","sysid","ssrc","serial_tx"}


def validate(c):
    if not isinstance(c,dict) or set(c)!=FIELDS:
        raise ValueError("B01 fields")
    if any(not isinstance(c[k],str) for k in ("ground_ip","air_ip")):
        raise ValueError("use dotted IPv4 addresses")
    ips = [ipaddress.IPv4Address(c[k]) for k in ("ground_ip","air_ip")]
    if ips[0]==ips[1] or any(ip not in ipaddress.ip_network("192.168.241.0/30") for ip in ips):
        raise ValueError("use a dedicated point-to-point /30")
    if {int(ip)&3 for ip in ips}!={1,2}:
        raise ValueError("use the two hosts")
    ports = [c[k] for k in ("ground_port","air_port","video_in","video_out","telemetry_in")]
    if (len(set(ports))!=5 or any(type(p)!=int or p==14551 or not 1024<=p<=65535 for p in ports)
            or c["video_out"]!=5500 or type(c["sysid"])!=int or not 1<=c["sysid"]<=255
            or c["ssrc"] is not None and (type(c["ssrc"])!=int or not 0<=c["ssrc"]<2**32)
            or not isinstance(c["serial_tx"],str) or not re.fullmatch(
                r"/dev/(?:tty(?:USB|ACM)[0-9]+|serial/by-id/[a-zA-Z0-9_][a-zA-Z0-9_.:+-]*)",c["serial_tx"])):
        raise ValueError("check ports, system ID, fixed SSRC and serial adapter")
    return c


def bind(addr,port):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        s.bind((addr,port))
        s.setblocking(False)
        return s
    except Exception:
        s.close()
        raise


class Hop:
    def __init__(self,role,c,active=False,uart=None):
        if role not in ("air","ground"):
            raise ValueError("invalid node role")
        self.role=role
        self.c=c
        self.active=active
        self.uart=uart
        self.route=Route(dict(pt=96,ssrc=c["ssrc"],sysid=c["sysid"]))
        self.peer_reject=0
        self.errors=0
        self.video_tx=0
        self.uart_tx=0
        self.halted=role=="ground" and active and uart is None
        if self.halted:
            self.errors+=1

    def forward(self,kind,raw,peer,now,send):
        if kind not in ("video","mav") or (self.role=="air" and kind!="video"):
            self.peer_reject+=1
            return
        if (self.role=="air" and peer!=(self.c["ground_ip"],self.c["ground_port"])
                or self.role=="ground" and peer[0]!=LOCAL):
            self.peer_reject+=1
            return
        if kind=="video":
            for blob in self.route.video(raw,now):
                if self.active:
                    try:
                        if send(blob)!=len(blob):
                            raise OSError("short UDP send")
                        self.video_tx+=1
                    except OSError:
                        self.errors+=1
            return
        for frame in self.route.telemetry(raw,now):
            if self.active and not self.halted:
                try:
                    if self.uart.out_waiting+len(frame)>512 or self.uart.write(frame)!=len(frame):
                        raise OSError("TX congestion")
                    self.uart_tx+=1
                except (OSError,serial.SerialException):
                    self.halted=True
                    self.errors+=1
                    break

    def status(self,now):
        return dict(v="ly-ohd-b02/1",role=self.role,enabled=self.active,
                    at=time.time(),rtp=state(self.route.video_at,now,2),
                    ssrc=self.route.ssrc,packets_out=self.video_tx,
                    heartbeat=state(self.route.heart_at,now,3) if self.role=="ground" else None,
                    frames_out=self.uart_tx,serial_halted=self.halted,
                    peer_reject=self.peer_reject,errors=self.errors,
                    video_drop=self.route.count["video_drop"],mav_drop=self.route.count["mav_drop"],
                    gaps=self.route.count["gaps"])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("role",choices=("ground","air"))
    p.add_argument("--config",type=Path,default=Path(__file__).parent/"configs"/"b02.example.json")
    p.add_argument("--enable",action="store_true",help="enable physical downlink outputs")
    p.add_argument("--status",type=Path)
    args=p.parse_args()
    if os.getenv("MAV_IGNORE_CRC"):
        p.error("MAV_IGNORE_CRC must be unset")
    c=validate(json.loads(args.config.read_text("utf-8-sig"),object_pairs_hook=unique))
    if args.enable and args.config.name=="b02.example.json":
        p.error("copy the example and verify the physical mapping before enabling outputs")
    if args.status and args.status.resolve()==args.config.resolve():
        p.error("status must not replace configuration")
    run_node(args.role,c,args.enable,args.status)


def run_node(role,c,enabled,target=None,stop=None,serial_factory=serial.Serial):
    """One physical node. main validates the dedicated network before entry."""
    import contextlib
    with contextlib.ExitStack() as stack:
        sel=stack.enter_context(selectors.DefaultSelector())
        def endpoint(ip,port,kind=None):
            s=stack.enter_context(bind(ip,port))
            if kind:
                sel.register(s,selectors.EVENT_READ,kind)
            return s
        uart=None
        if role=="ground":
            endpoint(LOCAL,c["video_in"],"video")
            endpoint(LOCAL,c["telemetry_in"],"mav")
            tx=endpoint(c["ground_ip"],c["ground_port"])
            dest=(c["air_ip"],c["air_port"])
            if enabled:
                try:
                    uart=stack.enter_context(serial_factory(c["serial_tx"],115200,timeout=0,
                                                            write_timeout=0,exclusive=True))
                except (OSError,serial.SerialException) as e:
                    print("UART unavailable, serial output latched off:",e,flush=True)
        else:
            endpoint(c["air_ip"],c["air_port"],"video")
            tx=endpoint(LOCAL,0)
            dest=(LOCAL,c["video_out"])
        hop=Hop(role,c,enabled,uart)
        tick=0
        while stop is None or not stop.is_set():
            for key,_ in sel.select(.05):
                try:
                    data,peer=key.fileobj.recvfrom(65535)
                except (BlockingIOError,ConnectionResetError):
                    continue
                hop.forward(key.data,data,peer,time.monotonic(),lambda blob: tx.sendto(blob,dest))
            now=time.monotonic()
            if now>=tick:
                tick=now+.5
                line=json.dumps(hop.status(now))
                if target:
                    temp=target.with_name(target.name+".tmp")
                    try:
                        temp.write_text(line,encoding="ascii")
                        temp.replace(target)
                    except OSError as e:
                        print("Status write failed:",e,flush=True)
                else:
                    print(line,flush=True)


if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
