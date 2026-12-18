# SPDX-License-Identifier: GPL-3.0-only
import io
import json
import time
import unittest
from pathlib import Path

from crsf_input import Reader,pump
from relay import (Bench, Gate, SLOTS, LANES, LOCAL, check, channels, crc8, crsf,
                   envelope, heartbeat, mav, packet, parse_crsf, udp)

RC = bytes.fromhex("c81816e0031ff8c0073ef0810f7ce0031ff8c0073ef0810f7cad")
LINK = crsf(0x14,bytes([60,72,96,252,1,1,2,66,93,8]))


class Protocol(unittest.TestCase):
    def test_reference_and_boundaries(self):
        self.assertEqual(crc8(b"123456789"),0xbc)
        self.assertEqual(channels([992]*16),RC)
        values=[0,2047,1,2,3,4,5,6,7,8,9,10,11,12,13,14]
        self.assertEqual(parse_crsf("rc",channels(values)),values)
        for v in ([1],[-1]*16,[2048]*16,[True]*16):
            with self.assertRaises(ValueError):
                channels(v)

    def test_antenna_and_wrong_lane(self):
        self.assertEqual(parse_crsf("link",LINK),dict(dbm=-72,lq=96,snr=-4))
        for raw in (RC,LINK[:-1],LINK+b"x",crsf(0x14,bytes([101]*10)),
                    crsf(0x15,LINK[3:-1])):
            self.assertIsNone(parse_crsf("link",raw))
        self.assertIsNone(parse_crsf("rc",LINK))

    def test_fragmented_serial(self):
        reader=Reader()
        stream=b"junk"+RC[:7]+RC+LINK+RC[:-1]+b"x"+LINK+RC[:2]
        read=[frame for b in stream for frame in reader.feed(bytes([b]))]
        self.assertEqual(read,[("rc",RC),("link",LINK),("link",LINK)])
        self.assertEqual(bytes(reader.buf),RC[:2])
        self.assertGreater(reader.bad,0)

    def test_invalid_mapping(self):
        cfg=json.loads((Path(__file__).parents[1]/"configs/relay.example.json").read_bytes())
        for port in [14551,14550,cfg["link_in"],5600,True]:
            with self.assertRaises(ValueError):
                check(dict(cfg,rc_in=port))
        with self.assertRaises(ValueError):
            check(dict(cfg,route=dict(cfg["route"],ssrc=None)))


class Transport(unittest.TestCase):
    def setUp(self):
        self.b=Bench()
        self.addCleanup(self.b.close)

    def test_byte_exact_bidirectional(self):
        for slot in SLOTS:
            self.b.reset(slot)
            data=dict(rc=RC,link=LINK,mav=heartbeat(self.b.spec["sysid"]),
                      video=packet(1,self.b.spec["ssrc"],self.b.nals[0]))
            for lane,body in data.items():
                self.b.inject(lane,body,time.monotonic())
            self.b.relay()
            self.assertEqual({k:v for k,_,v in self.b.consume()},data)
            self.assertEqual(self.b.received,dict.fromkeys(LANES,1))

    def test_wrong_sysid_ssrc_crc_and_command(self):
        cmd=mav.MAVLink_command_long_message(2,1,400,0,0,0,0,0,0,0,0).pack(mav.MAVLink(None,srcSystem=2,srcComponent=1))
        for k,body in (("mav",heartbeat(3)),("video",packet(1,7302,self.b.nals[0])),
                       ("rc",RC[:-1]+b"x"),("rc",LINK),("mav",cmd)):
            self.b.inject(k,body,time.monotonic())
        self.b.relay()
        self.assertFalse(list(self.b.consume()))
        self.assertEqual(self.b.hub.drop,5)
        self.b.inject("mav",heartbeat(2)+cmd+heartbeat(3),time.monotonic())
        self.b.relay()
        self.assertEqual(list(self.b.consume()),[("mav",3,heartbeat(2))])

    def test_replay_old_session_and_direction(self):
        b=self.b
        p=envelope(b.session,"S01","rc",1,time.monotonic(),RC)
        b.ground.send(p)
        b.ground.send(p)
        b.child.send(p)
        b.relay()
        self.assertEqual(list(b.consume()),[("rc",1,RC)])
        self.assertEqual(b.hub.drop,2)
        b.reset("S02")
        b.ground.send(p)
        b.mother_c.send(p)
        b.relay()
        self.assertFalse(list(b.consume()))
        self.assertEqual(b.report()["reject"],2)
        self.assertIsNone(b.report()["channels"])

    def test_expired_future_corrupt(self):
        g=Gate(1,self.b.spec)
        for stamp in (0,2,float("nan")):
            self.assertIsNone(g.accept(envelope(1,"S01","rc",1,stamp,RC),1))
        wire=envelope(1,"S01","rc",1,1,RC)
        self.assertIsNone(g.accept(wire[:-1]+bytes([wire[-1]^1]),1))
        self.assertIsNone(g.accept(envelope(1,"S03","rc",1,1,RC),1))
        self.assertIsNotNone(g.accept(wire,1))
        self.assertIsNone(g.accept(wire,1))

    def test_silence_clears_rc(self):
        b=self.b
        b.step()
        self.assertEqual(len(b.report()["channels"]),16)
        self.assertTrue(b.act("rc"))
        time.sleep(.34)
        b.step()
        self.assertIsNone(b.report()["channels"])
        self.assertEqual(b.report()["state"]["mav"],"LIVE")
        self.assertEqual(b.received["rc"],1)
        b.act("rc")
        time.sleep(.05)
        b.step()
        self.assertEqual(b.received["rc"],2)

    def test_config_external_udp_and_file(self):
        tmp=[udp() for _ in range(6)]
        for sock in tmp:
            self.addCleanup(sock.close)
        rc,link,m,v,mo,vo=[s.getsockname()[1] for s in tmp]
        for s in tmp[:4]:
            s.close()
        c=dict(http=8123,rc_in=rc,link_in=link,
               route=dict(self.b.spec,mav_in=m,video_in=v,mav_out=mo,video_out=vo))
        live=Bench(c)
        self.addCleanup(live.close)
        self.assertFalse(live.act("S02"))
        self.assertFalse(live.act("rc"))
        self.assertEqual(pump(io.BytesIO(RC+LINK),c,replay=True)["rc"],1)
        with udp() as sender:
            video=packet(1,7301,self.b.nals[0])
            sender.sendto(video,(LOCAL,v))
            sender.sendto(heartbeat(2),(LOCAL,m))
        live.step()
        for sock,blob in zip(tmp[4:],(heartbeat(2),video)):
            sock.settimeout(.5)
            self.assertEqual(sock.recv(65535),blob)
        self.assertEqual(live.report()["channels"],[992]*16)
        self.assertEqual(live.report()["stats"]["lq"],96)
        self.assertEqual(live.report()["source"],"local-udp")
        self.assertEqual(live.received,dict.fromkeys(LANES,1))
