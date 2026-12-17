"""Fixed, local-only demo operations against upstream's Lua CRSF simulator."""
# SPDX-License-Identifier: GPL-3.0-only
import secrets
import time
from pathlib import Path
from lupa.lua52 import LuaRuntime

UPSTREAM = Path(__file__).with_name("upstream")
TX, RX, HANDSET = 0xEE, 0xEC, 0xEA
SLOTS = ("S01", "S02", "S03")


class VirtualRadio:
    def __init__(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.tick = 100
        env = self.lua.globals()
        env.getTime = lambda: max(self.tick, int(time.monotonic() * 100))
        env.getOutputValue = lambda _: 0
        env.print = lambda *_: None
        shim = self.lua.compile((UPSTREAM / "shim.lua").read_text("utf-8"))
        env.loadScript = lambda path: {"/SCRIPTS/CRSFSimulator/shim.lua": shim}[path]
        self.sim = self.lua.execute((UPSTREAM / "csrfsimulator.lua").read_text("utf-8"))
        constants = self.lua.table(FRAMETYPE_MSP_REQ=0x7A, FRAMETYPE_MSP_WRITE=0x7C,
                                   ADDRESS_HANDSET=HANDSET)
        self.msp = self.lua.execute((UPSTREAM / "msp.lua").read_text("utf-8"),
                                    self.lua.table(CONST=constants))
        self.sim.pop()  # Register the consumer before any frames are enqueued.

    def exchange(self, kind, payload):
        self.tick = max(self.tick + 1, int(time.monotonic() * 100) + 1)
        if not self.sim.push(kind, payload):
            raise RuntimeError("模拟发射端忙")
        replies = []
        for _ in range(8):  # The simulator delivers the RX reply after an empty pop.
            frame, data = self.sim.pop()
            if frame is not None:
                replies.append((frame, data))
        return replies

    def uid(self, address):
        for kind, data in self.exchange(*self.msp.encodeUidRead(address, HANDSET)):
            uid = self.lua.table()
            if kind == 0x7B and self.msp.decodeUid(data, uid) == address:
                return ":".join(f"{uid[i]:02X}" for i in range(1, 7))
        raise RuntimeError("未取得 UID 回读")

    def discover(self):
        names = {}
        for kind, data in self.exchange(0x28, self.lua.table_from([0, HANDSET])):
            if kind == 0x29:
                raw = bytes(data[i] for i in range(1, len(data) + 1))
                names[raw[1]] = raw[2:].split(b"\0", 1)[0].decode("ascii")
        if TX not in names or RX not in names:
            raise RuntimeError("设备信息响应不完整")
        return dict(tx=names[TX], rx=names[RX], tx_uid=self.uid(TX), rx_uid=self.uid(RX))

    def bind(self, slot):
        phrase = secrets.token_hex(10) + slot
        for addr in (RX, TX):
            self.exchange(*self.msp.encodePhraseWrite(addr, HANDSET, phrase))
        info = self.discover()
        if info["tx_uid"] != info["rx_uid"]:
            raise RuntimeError("两端 UID 回读不一致")
        return info

    def sensors(self):
        return {key: self.sim.getSensorValue(key) for key in ("1RSS", "RQly", "RSNR", "TQly")}
