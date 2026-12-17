# SPDX-License-Identifier: GPL-3.0-only
import base64
import hashlib
import os
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from .engine import Exhibit, NODES
from .simulator import VirtualRadio, UPSTREAM


class ExhibitionTests(unittest.TestCase):
    def test_unmodified_upstream(self):
        hashes = {
            "csrfsimulator.lua":"0231feb0c475e1c04366db8a99eecfc58bfc28d833890a79d567a34f2d2707fd",
            "msp.lua":"136ac35744d56daa05801ccb0a2d8ce75e3441c3ebd8d82a968f1ab74e1ca7df",
            "shim.lua":"2be9007d6949917184c04a620c42f14c797b47ca8a41685db8a19efcfdea7346"}
        for name, expected in hashes.items():
            self.assertEqual(hashlib.sha256((UPSTREAM/name).read_bytes()).hexdigest(), expected)

    def test_mismatched_readback_rejects_binding(self):
        sim = VirtualRadio()
        with patch.object(sim, "discover", return_value={"tx_uid":"a","rx_uid":"b"}):
            with self.assertRaises(RuntimeError):
                sim.bind("S01")

    def test_three_process_exhibition(self):
        show = Exhibit()
        self.addCleanup(show.close)
        self.assertIsNone(show.request("sample")["selected"])
        with self.assertRaises(ValueError):
            show.request("bind","S01")
        state = show.request("scan")
        self.assertEqual(len({os.getpid(),state["relay_pid"],state["endpoint_pid"]}), 3)
        self.assertEqual(tuple(state["nodes"]), NODES)
        seen = set()
        for slot in NODES:
            before = state["nodes"][slot]
            self.assertEqual(before["rx"], "Bob 2400RX")
            self.assertNotEqual(before["tx_uid"], before["rx_uid"])
            bound = show.request("bind",slot)["nodes"][slot]
            self.assertEqual(bound["tx_uid"], bound["rx_uid"])
            seen.add(bound["rx_uid"])
            echo = show.request("pulse",slot)["echo"]
            self.assertEqual(echo["slot"],slot)
            self.assertEqual(len(echo["marker"]),6)
            with self.assertRaises(ValueError):
                show.request("bind",next(s for s in NODES if s != slot))
            one = show.request("sample")
            two = show.request("sample")
            self.assertEqual(two["sample"]["slot"], slot)
            self.assertGreater(two["sample"]["number"], one["sample"]["number"])
            self.assertEqual(two["relayed_frames"], 2)
            self.assertTrue(0 <= two["sample"]["values"]["RQly"] <= 100)
            jpeg = base64.b64decode(two["sample"]["jpeg"],validate=True)
            self.assertEqual(cv2.imdecode(np.frombuffer(jpeg,np.uint8),1).shape, (204,480,3))
            self.assertEqual(two["relayed_bytes"]-one["relayed_bytes"], len(jpeg))
            show.request("pause",slot)
            with self.assertRaises(ValueError):
                show.request("pulse",slot)
            paused = show.request("sample")
            self.assertIsNone(paused["sample"])
            self.assertEqual(paused["relayed_bytes"], two["relayed_bytes"])
            show.request("resume",slot)
            self.assertGreater(show.request("sample")["relayed_frames"], 2)
            state = show.request("unbind",slot)
            self.assertIsNone(state["selected"])
            self.assertNotEqual(state["nodes"][slot]["tx_uid"],state["nodes"][slot]["rx_uid"])
        self.assertEqual(len(seen),3)
