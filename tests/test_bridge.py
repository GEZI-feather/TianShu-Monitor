import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"ground-station"))
import bridge

IDS = [1,2,3,4]


def packet(**fields):
    msg = dict(v=1,boot=100,ms=500,seq=7,present=1,ready=1,valid=1,age_ms=10,lq_pct=97,dbm=-62)
    msg.update(fields)
    return json.dumps(msg).encode()+b"\n"


class BridgeTests(unittest.TestCase):
    def test_ranges(self):
        raw=bridge.fixture(bridge.load_sample(),100)
        raw["GM"].update(at=101)
        raw["S03"].update(at=97)
        raw["S02"].update(loss_pct=True,rtt_ms=float("inf"),dbm=-151)
        raw["route"]["sysid"]=3
        self.assertEqual(set(bridge.clean(raw,IDS,100)),{"S01"})
        with self.assertRaises(ValueError):
            bridge.clean(raw,[1,2,2,4],100)

    def test_fragment_repeat_and_reboot(self):
        p=bridge.Port()
        p.feed(packet()[:5],100)
        self.assertIsNone(p.row)
        p.feed(packet()[5:],100)
        self.assertEqual(p.row,dict(at=99.99,dbm=-62))
        p.feed(packet(ms=750,age_ms=260),100.25)
        self.assertEqual(p.row["at"],99.99)
        self.assertFalse(bridge.clean({"GM":p.row},IDS,103))
        p.feed(packet(boot=101,seq=1),105)
        self.assertEqual(p.row["at"],104.99)
        p.feed(packet(boot=101,valid=0),106)
        self.assertIsNone(p.row)

    def test_reject_bad_lines(self):
        for bad in [b"broken\n",b"1"*700+b"\n",packet(v=2),packet(age_ms=-2),
                    packet(lq_pct=0),packet(dbm=True),packet(age_ms=3000)]:
            p=bridge.Port()
            p.feed(bad,100)
            self.assertIsNone(p.row)
            p.feed(packet(seq=8),101)
            self.assertEqual(p.row["dbm"],-62)

    def test_no_device_and_source_lock(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=Path(d)/"monitor.json"
            cfg.write_text(json.dumps(dict(version=bridge.VERSION,ports={},systems=IDS,output=".")))
            bridge.watch(cfg,True)
            self.assertEqual(json.loads((Path(d)/"links.local.json").read_text())["source"],"ts-usb")
            bridge.publish(Path(d),{},IDS,"synthetic")
            with self.assertRaises(ValueError):
                bridge.watch(cfg,True)

    def test_serial_reader(self):
        with tempfile.TemporaryDirectory() as d, patch("serial.Serial") as serial:
            cfg=Path(d)/"monitor.json"
            cfg.write_text(json.dumps(dict(version=bridge.VERSION,ports={"GM":"TEST"},systems=IDS,output=".")))
            serial.return_value.in_waiting=40
            serial.return_value.read.return_value=packet()
            bridge.watch(cfg,True)
            serial.return_value.write.assert_not_called()
            got=json.loads((Path(d)/"links.local.json").read_text())
            self.assertEqual(got["GM"]["dbm"],-62)
            self.assertNotIn("route",got)
            self.assertNotIn("rtt_ms",got["GM"])

    def test_disconnect_and_reconnect(self):
        class Done(Exception):
            pass
        with tempfile.TemporaryDirectory() as d, patch("serial.Serial") as serial:
            cfg=Path(d)/"monitor.json"
            cfg.write_text(json.dumps(dict(version=bridge.VERSION,ports={"GM":"TEST"},systems=IDS,output=".")))
            old,new=MagicMock(),MagicMock()
            old.in_waiting=new.in_waiting=60
            old.read.side_effect=[packet(),OSError("disconnected")]
            new.read.return_value=packet(boot=101,seq=1,dbm=-78)
            serial.side_effect=[old,new]
            values=[]
            def sample(_):
                snap=json.loads((Path(d)/"links.local.json").read_text())
                values.append(snap.get("GM",{}).get("dbm"))
                if len(values)==4:
                    raise Done()
            with patch.object(bridge.time,"sleep",sample), patch.object(
                    bridge.time,"monotonic",side_effect=[0,0.1,0.1,1,2.2]), self.assertRaises(Done):
                bridge.watch(cfg)
            self.assertEqual(values,[-62,None,None,-78])
            self.assertNotIn("GM",json.loads((Path(d)/"links.local.json").read_text()))
            for dev in (old,new):
                dev.write.assert_not_called()
                dev.close.assert_called_once()
