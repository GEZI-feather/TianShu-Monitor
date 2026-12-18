"""Exercise both OpenHD adapter processes. No RF, network interface or hardware UART."""
# SPDX-License-Identifier: GPL-3.0-only
import contextlib
import json
import multiprocessing as mp
from pathlib import Path
import socket
import tempfile
import time

import cv2
import serial
from openhd_ground import LOCAL, mav
from openhd_hop import run_node, validate
from openhd_sample import heartbeat, pattern, packet


def node(role, config, status, stop, capture):
    @contextlib.contextmanager
    def serial_fixture(*args,**kwargs):
        with serial.serial_for_url("loop://", baudrate=115200, timeout=.2) as port:
            class Capture:
                out_waiting = 0

                def write(self, raw):
                    count = port.write(raw)
                    capture.send_bytes(port.read(count))
                    return count
            yield Capture()
    run_node(role,config,True,status,stop,serial_fixture)


def wait(path,condition,timeout=8):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            data=json.loads(path.read_bytes())
            if condition(data):
                return data
        except OSError:
            pass
        time.sleep(.03)
    raise AssertionError("Status timeout: "+path.name)


def exercise(directory):
    # Explicit test-only transport. Production configuration rejects loopback peers.
    root=Path(__file__).resolve().parents[1]
    c=validate(json.loads((root/"configs/b02.example.json").read_bytes()))
    c.update(ground_ip=LOCAL,air_ip=LOCAL,ssrc=7301)
    config_ports=("video_in","ground_port","air_port","telemetry_in","video_out")
    ports=[]
    for key in config_ports:
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        s.bind((LOCAL,0))
        c[key]=s.getsockname()[1]
        ports.append(s)
    destination=ports.pop()
    destination.settimeout(2)
    src=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    src.bind((LOCAL,0))
    for s in ports:
        s.close()
    ctx=mp.get_context("spawn")
    receive,send=ctx.Pipe(duplex=False)
    stop=ctx.Event()
    a,b=directory/"a.json",directory/"b.json"
    processes=[]
    try:
        for role,path in (("air",b),("ground",a)):
            p=ctx.Process(target=node,args=(role,c,path,stop,send))
            p.start()
            processes.append(p)
            wait(path,lambda d:d["enabled"] and d["role"]==role,20)
        def put(blob,kind="video_in"):
            src.sendto(blob,(LOCAL,c[kind]))
        nals=list(pattern())
        put(packet(0,7300,nals[0]))
        put(packet(0,7301,nals[0]),"air_port")
        put(heartbeat(3),"telemetry_in")
        encoder=mav.MAVLink(None,srcSystem=2,srcComponent=1)
        forbidden=mav.MAVLink_command_long_message(2,1,400,0,0,0,0,0,0,0,0).pack(encoder)
        sample=mav.MAVLink_global_position_int_message(0,0,0,0,25000,0,0,0,65535).pack(encoder)
        put(heartbeat(2)+forbidden+sample,"telemetry_in")
        for expected in (heartbeat(2),sample):
            assert receive.poll(2) and receive.recv_bytes()==expected
        media=bytearray()
        count=0
        for frame in range(10):
            for i,nal in enumerate(nals):
                data=packet(count,7301,nal,i==len(nals)-1,frame*9000)
                put(data)
                got=destination.recv(65535)
                assert data==got
                count+=1
                payload=got[12:]
                if payload[0]&31==28:
                    if payload[1]&128:
                        media.extend(b"\0\0\0\1"+bytes([(payload[0]&224)|(payload[1]&31)]))
                    media.extend(payload[2:])
                else:
                    media.extend(b"\0\0\0\1"+payload)
        active=wait(a,lambda d:d["packets_out"]==count and d["heartbeat"]=="LIVE")
        assert active["frames_out"]==2 and active["video_drop"]==active["mav_drop"]==1
        assert wait(b,lambda d:d["packets_out"]==count)["peer_reject"]==1
        path=directory/"output.h264"
        path.write_bytes(media)
        cap=cv2.VideoCapture(str(path),cv2.CAP_FFMPEG)
        decoded=0
        try:
            while True:
                ok,pixels=cap.read()
                if not ok:
                    break
                assert pixels.shape==(180,320,3) and pixels.std()>20
                decoded+=1
        finally:
            cap.release()
        assert decoded==10
        wait(a,lambda d:d["rtp"]==d["heartbeat"]=="STALE")
        wait(b,lambda d:d["rtp"]=="STALE")
        put(sample,"telemetry_in")
        put(packet(0,7301,nals[0]))
        assert destination.recv(65535)==packet(0,7301,nals[0])
        wait(a,lambda d:d["rtp"]=="LIVE" and d["heartbeat"]=="STALE")
        assert not receive.poll(.1)
        put(heartbeat(2),"telemetry_in")
        assert receive.poll(2) and receive.recv_bytes()==heartbeat(2)
        assert wait(a,lambda d:d["heartbeat"]=="LIVE")["frames_out"]==3
        return dict(source="synthetic",software="PASS",hardware="UNKNOWN",adapter_processes=2,
                    uart="pyserial loop://",verified_mavlink_frames=3,video_packets=count,
                    decoded_frames=decoded,wrong_peer_rejected=True,independent_recovery=True)
    finally:
        stop.set()
        for p in processes:
            p.join(3)
            if p.is_alive():
                p.terminate()
                p.join()
        destination.close()
        src.close()
        send.close()
        receive.close()
        assert all(p.exitcode==0 for p in processes)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Do not disable assertions")
    with tempfile.TemporaryDirectory() as td:
        print(json.dumps(exercise(Path(td)),indent=2))
