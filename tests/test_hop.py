# SPDX-License-Identifier: GPL-3.0-only
import sys, unittest, json, socket, serial, time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from openhd_hop import Hop, validate, bind, LOCAL
from openhd_sample import packet,pattern,heartbeat
from openhd_ground import mav
from crsf_input import Reader,parse_crsf


class Test(unittest.TestCase):
    def setUp(self):
        self.c=validate(json.loads((root/'configs/b02.example.json').read_bytes()))
        self.uart=serial.serial_for_url('loop://',timeout=.05)
        self.addCleanup(self.uart.close)
        self.a=Hop('ground',self.c,True,self.uart)
        self.b=Hop('air',self.c,True)
        self.peer=(self.c['ground_ip'],self.c['ground_port'])
        self.nal=next(pattern())
        self.video=packet(5,101,self.nal)
        self.out=[]
        self.send=lambda raw:self.out.append(raw) or len(raw)

    def test_ports(self):
        for name,value in [('ground_ip','0.0.0.0'),('air_ip',self.c['ground_ip']),
                           ('video_in',14551),('air_port',5600),('serial_tx','COM1'),('serial_tx','/dev/ttyUSB0/../../null'),('ground_ip',3232297217),('sysid',True)]:
            with self.assertRaises(ValueError):
                validate(dict(self.c,**{name:value}))

    def test_passive(self):
        a=Hop('ground',self.c)
        a.forward('video',self.video,(LOCAL,1),1,self.send)
        a.forward('mav',heartbeat(2),(LOCAL,1),1,self.send)
        self.assertEqual(a.status(1)['rtp'],'LIVE')
        self.assertEqual((a.uart_tx,self.out),(0,[]))

    def test_video(self):
        self.b.forward('video',self.video,('192.168.241.2',18561),1,self.send)
        self.b.forward('video',self.video,(self.peer[0],12),1,self.send)
        self.b.forward('video',b'bad',self.peer,1,self.send)
        self.b.forward('video',self.video,self.peer,1,self.send)
        self.b.forward('video',self.video,self.peer,1,self.send)
        self.b.forward('video',packet(6,102,self.nal),self.peer,1,self.send)
        self.assertEqual(self.out,[self.video])
        self.assertEqual(self.b.peer_reject,2)
        self.assertEqual(self.b.status(1)['video_drop'],3)
        self.assertEqual(self.b.status(3)['rtp'],'STALE')
        self.b.forward('video',packet(0,101,self.nal),self.peer,3,self.send)
        self.assertEqual(self.b.status(3)['rtp'],'LIVE')

    def test_serial_mav(self):
        enc=mav.MAVLink(None,srcSystem=2,srcComponent=1)
        cmd=mav.MAVLink_command_long_message(2,1,400,0,0,0,0,0,0,0,0).pack(enc)
        att=mav.MAVLink_attitude_message(1,1,2,3,4,5,6).pack(enc)
        bad=bytearray(heartbeat(2));bad[-1]^=1
        for raw in (att,bad,cmd,heartbeat(1),heartbeat(2,5)):
            self.a.forward("mav",raw,(LOCAL,1),0,self.send)
        self.assertEqual(self.uart.in_waiting,0)
        self.a.forward("mav",heartbeat(2)+cmd+att,(LOCAL,1),1,self.send)
        self.assertEqual(self.uart.read(256),heartbeat(2)+att)
        self.a.forward("mav",att,(LOCAL,1),4,self.send)
        self.assertEqual(self.uart.in_waiting,0)
        self.assertEqual(self.a.status(4)['heartbeat'],'STALE')
        self.a.forward("mav",heartbeat(2),(LOCAL,1),5,self.send)
        self.assertEqual(self.uart.read(256),heartbeat(2))
        self.assertEqual(self.out,[])

    def test_missing_serial_does_not_block_video(self):
        partial=Hop("ground",self.c,True)
        partial.forward("mav",heartbeat(2),(LOCAL,1),1,self.send)
        partial.forward("video",self.video,(LOCAL,1),1,self.send)
        self.assertTrue(partial.halted)
        self.assertEqual((partial.uart_tx,self.out),(0,[self.video]))

    def test_serial_lock(self):
        self.uart.close()
        self.a.forward("mav",heartbeat(2),(LOCAL,1),0,self.send)
        self.assertTrue(self.a.halted)
        self.a.forward("video",self.video,(LOCAL,1),1,self.send)
        self.assertEqual(self.out,[self.video])

    def test_receiver_capture(self):
        r=Reader()
        sample=bytes.fromhex("c81816e0031ff8c0073ef0810f7ce0031ff8c0073ef0810f7cad")
        self.assertEqual(list(r.feed(b"noise"+sample[:-1]+b"x"+sample[:4])),[])
        self.assertEqual([parse_crsf(k,b) for k,b in r.feed(sample[4:])],[[992]*16])

    def test_passive_return(self):
        from witness import ReturnReader
        from relay import crsf
        r=ReturnReader()
        fixture=crsf(8,bytes.fromhex("00a200290000575d"))
        r.feed(b"noise"+fixture[:-1]+bytes([fixture[-1]^1])+fixture[:4],0)
        self.assertFalse(r.report(0)["fresh"])
        r.feed(fixture[4:]+crsf(0x14,bytes(10))+crsf(7,b"\x00\x09"),.05)
        self.assertEqual(r.report(.1)["payload_hex"],dict(battery="00a200290000575d",vario="0009"))
        self.assertEqual(r.count,2)
        self.assertEqual(r.report(1.05)["payload_hex"],{})

    def test_real_udp(self):
        with bind(LOCAL,0) as tx,bind(LOCAL,0) as rx,bind(LOCAL,0) as dst:
            rx.settimeout(.5);dst.settimeout(.5)
            # Bypass production address validation ONLY inside this loopback fixture.
            b=Hop('air',dict(self.c,ground_ip=LOCAL,ground_port=tx.getsockname()[1]),True)
            nals=list(pattern())
            for i in range(70):
                blob=packet(i,54,nals[i%len(nals)],i%len(nals)==6,i//7*9000)
                self.a.forward("video",blob,(LOCAL,1),i/50,lambda d:tx.sendto(d,rx.getsockname()))
                data,peer=rx.recvfrom(65535)
                b.forward("video",data,peer,i/50,lambda d:rx.sendto(d,dst.getsockname()))
                self.assertEqual(dst.recv(65535),blob)
            self.assertEqual(b.video_tx,70)


if __name__=="__main__":
    unittest.main(verbosity=2)
