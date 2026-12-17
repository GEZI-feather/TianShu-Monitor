# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import socket
import tempfile
import time
import unittest

from openhd_ground import Ground, Route, mav, rtp, validate
from openhd_sample import Sample, heartbeat, packet


def raw(seq=0, ssrc=7100):
    return packet(seq, ssrc, b"\x65\x01")


class Routing(unittest.TestCase):
    def setUp(self):
        self.sim = Sample()
        self.addCleanup(self.sim.close)
        self.spec = self.sim.config["routes"][0]
        self.route = Route(self.spec)

    def test_config(self):
        validate(self.sim.config)
        other = self.sim.config["routes"][1]
        for field, value in (("mav_out",14551), ("sysid", True), ("sysid",2), ("slot","S01"),
                             ("video_out",other["mav_in"]), ("mav_out",self.spec["video_in"]),
                             ("pt",0), ("ssrc",-1), ("video_in",0), ("host","127.0.0.1")):
            with self.assertRaises(ValueError):
                validate(dict(http=8080, routes=[dict(self.spec, **{field:value}),other]))

    def test_framing(self):
        base = raw()[:12]
        self.assertEqual(rtp(b"\xb1"+base[1:]+b"x"*4+b"\0\0\0\1abcd\x65xx\2",96),(0,7100))
        for nal in (b"\x18\0\1\x65",b"\x7c\x85x",b"\x7c\x45x"):
            self.assertIsNotNone(rtp(base+nal,96))
        for data in (b"",base, b"\x40"+base[1:]+b"xx",b"\x90"+base[1:]+b"xx",
                     b"\xa0"+base[1:]+b"x\0",b"\xa0"+base[1:]+b"x\3",
                     packet(0,1,b"x",pt=97),base+b"\x18\0\2x",base+b"\x7c\xc5x",
                     base+b"\xff",base+b"\x1c",base+b"\x00"):
            self.assertIsNone(rtp(data,96))

    def test_wrap_gap_replay_and_ssrc(self):
        r = Route(dict(self.spec, ssrc=None))
        for seq in [65535,0,3]:
            self.assertEqual(list(r.video(raw(seq),0)),[raw(seq)])
        for blob in [raw(3),raw(2),raw(4,7101),b""]:
            self.assertFalse(list(r.video(blob,1.9)))
        self.assertEqual(r.count["gaps"],2)
        self.assertEqual(r.report(2,{})["video"],"STALE")
        self.assertFalse(list(r.video(raw(5,7101),3)))
        self.assertTrue(list(r.video(raw(1),4)))
        self.assertEqual(r.count["recoveries"],1)

    def test_mav_identity_crc_and_commands(self):
        encoder = mav.MAVLink(None, srcSystem=1, srcComponent=1)
        cmd = mav.MAVLink_command_long_message(1,1,400,0,0,0,0,0,0,0,0).pack(encoder)
        invalid = bytearray(heartbeat(1))
        invalid[-1] ^= 1
        wrong = mav.MAVLink_heartbeat_message(2,12,0,0,3,3).pack(encoder)
        for buf in [invalid,heartbeat(2),heartbeat(1,2),cmd,wrong,heartbeat(1)[:-1],b"abc"]:
            self.assertFalse(list(self.route.telemetry(buf,0)))
        self.assertEqual(self.route.report(0,{})["heartbeat"],"WAIT")
        v1 = heartbeat(1,v1=True)
        self.assertEqual(list(self.route.telemetry(heartbeat(2)+v1+cmd+heartbeat(1),1)),[v1,heartbeat(1)])
        self.assertFalse(list(self.route.telemetry(cmd,2)))

    def test_mav_expiry_independent(self):
        attitude = mav.MAVLink_attitude_message(1,1,2,3,4,5,6).pack(mav.MAVLink(None,srcSystem=1,srcComponent=1))
        r = self.route
        self.assertFalse(list(r.telemetry(attitude,0)))
        self.assertTrue(list(r.telemetry(heartbeat(1),0)))
        self.assertEqual(list(r.telemetry(attitude,2)),[attitude])
        self.assertTrue(list(r.video(raw(),2)))
        self.assertFalse(list(r.telemetry(attitude,3)))
        status = r.report(3,{})
        self.assertEqual((status["video"],status["heartbeat"],status["custom_mode"]),("LIVE","STALE",None))
        self.assertTrue(list(r.telemetry(heartbeat(1),4)))
        status = r.report(4,{})
        self.assertEqual((status["video"],status["heartbeat"]),("STALE","LIVE"))

    def test_udp_isolation_and_usb(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/"links.local.json"
            g = Ground(self.sim.config, path)
            self.addCleanup(g.close)
            for i, row in enumerate(self.sim.config["routes"]):
                self.sim.send(row,"video",raw(4,7101-i))
                self.sim.send(row,"mav",heartbeat(2-i))
                self.sim.send(row,"video",raw(5,7100+i))
                self.sim.send(row,"mav",heartbeat(i+1))
            for _ in range(4):
                g.step(.02)
            for i, slot in enumerate(("GM","S01")):
                for kind, expected in [("mav",heartbeat(i+1)),("video",raw(5,7100+i))]:
                    sock = self.sim.rx[slot,kind]
                    sock.settimeout(.1)
                    self.assertEqual(sock.recv(65535), expected)
                    with self.assertRaises(socket.timeout):
                        sock.recv(65535)
                status = g.report()["routes"][i]
                self.assertEqual((status["video_drop"],status["mav_drop"]),(1,1))
                self.assertIsNone(status["elrs_dbm"])
            for source, age, value in [("synthetic",0,None),("ts-usb",4,None),("ts-usb",0,-72)]:
                path.write_text(json.dumps(dict(source=source,version="ts-monitor/1.0",
                                                GM=dict(at=time.time()-age,dbm=-72))),"utf8")
                status = g.report()["routes"]
                self.assertEqual(status[0]["elrs_dbm"],value)
                self.assertIsNone(status[1]["elrs_dbm"])

    def test_busy_port(self):
        g = Ground(self.sim.config)
        self.addCleanup(g.close)
        with self.assertRaises(OSError):
            Ground(self.sim.config)
