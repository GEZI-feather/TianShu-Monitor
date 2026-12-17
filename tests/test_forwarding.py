# SPDX-License-Identifier: GPL-3.0-only
import base64
import json
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from elrs_demo.engine import Exhibit, test_picture as picture
from elrs_demo.forwarding import Forwarder, observations


class ForwardingTests(unittest.TestCase):
    def bind(self, **options):
        demo = Exhibit(**options)
        self.addCleanup(demo.close)
        demo.request("scan")
        demo.request("bind","S01")
        return demo

    def test_independent_channels(self):
        demo=self.bind()
        demo.request("video_off","S01")
        s=demo.request("sample")
        self.assertIsNone(s["sample"]["jpeg"])
        self.assertIn("1RSS",s["sample"]["values"])
        self.assertEqual(s["forwarding"]["skipped"],1)
        self.assertEqual(s["relayed_bytes"],0)
        demo.request("telemetry_off","S01")
        demo.request("video_on","S01")
        s=demo.request("sample")
        self.assertEqual(s["sample"]["values"],{})
        self.assertEqual(s["forwarding"]["telemetry_count"],1)
        raw=base64.b64decode(s["sample"]["jpeg"])
        self.assertEqual(s["sample"]["crc"],f"{zlib.crc32(raw):08X}")
        self.assertEqual(s["relayed_frames"],1)
        self.assertNotIn("session",s["sample"])
        self.assertNotIn("session",s)

    def test_routing_and_new_session(self):
        demo=self.bind()
        with self.assertRaises(ValueError):
            demo.request("video_off","S02")
        demo.request("telemetry_off","S01")
        state=demo.request("pulse","S01")
        self.assertGreaterEqual(state["forwarding"]["local_rtt_ms"],0)
        self.assertEqual(state["forwarding"]["pulses"],1)
        demo.request("unbind","S01")
        state=demo.request("bind","S02")
        self.assertIsNone(state["echo"])
        self.assertTrue(state["forwarding"]["telemetry"])
        self.assertEqual(state["forwarding"]["pulses"],0)
        self.assertEqual(demo.request("sample")["sample"]["number"],1)

    def test_no_duplicate_or_corrupt_video(self):
        stream=Forwarder()
        jpg=picture("S01",1)
        packet=dict(slot="S01",session="one",number=1,values={},jpeg=jpg,crc=zlib.crc32(jpg))
        for k in (dict(session="old"),dict(slot="S03"),dict(number=True)):
            self.assertIsNone(stream.accept(packet|k,"S01","one"))
        self.assertEqual(stream.accept(packet,"S01","one")["jpeg"],jpg)
        self.assertIsNone(stream.accept(packet,"S01","one"))
        self.assertIsNone(stream.accept(packet|dict(number=2,crc=0),"S01","one")["jpeg"])
        self.assertEqual(stream.rejected,5)
        self.assertEqual(stream.frames,1)

    def test_clip_loop(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        video=root/"test.avi"
        writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*"MJPG"),5,(320,180))
        self.assertTrue(writer.isOpened())
        for level in [30,200]:
            writer.write(np.full((180,320,3),level,np.uint8))
        writer.release()
        demo=self.bind(video=video)
        frames=[demo.request("sample")["sample"] for _ in range(3)]
        self.assertEqual(frames[0]["source"],"file")
        self.assertEqual(frames[0]["crc"],frames[2]["crc"])
        self.assertNotEqual(frames[0]["crc"],frames[1]["crc"])

    def test_usb_isolation(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        path=root/"links.local.json"
        demo=self.bind(usb=path)
        valid=dict(source="ts-usb",version="ts-monitor/1.0",S02=dict(at=time.time(),dbm=-58))
        path.write_text(json.dumps(valid))
        state=demo.request("sample")
        self.assertEqual(state["usb"],{"S02":valid["S02"]})
        self.assertEqual(state["sample"]["slot"],"S01")
        for fields in [dict(source='synthetic'),dict(version='???'),dict(route=dict(source="synthetic")),dict(S02=dict(at=0,dbm=-1)),
                       dict(S02=dict(at=time.time()+30,dbm=-50)), dict(S02=dict(source="synthetic",at=time.time(),dbm=-60))]:
            path.write_text(json.dumps(valid|fields))
            self.assertEqual(demo.request("sample")["usb"],{})
        path.write_bytes(b'{"source":123,"source":"ts-usb"}')
        self.assertEqual(observations(path),{})
        path.unlink()
        self.assertEqual(demo.request("sample")["usb"],{})

    def test_usb_expires_at_three_seconds(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        path=root/"links.local.json"
        path.write_text(json.dumps(dict(source="ts-usb",version="ts-monitor/1.0",GM=dict(at=10,dbm=-50))))
        with patch("elrs_demo.forwarding.time.time",return_value=13):
            self.assertEqual(observations(path),{})
