"""Three local processes. Two inherited pipes carry a fixed exhibition protocol."""
# SPDX-License-Identifier: GPL-3.0-only
import base64
import multiprocessing as mp
import os
import secrets
import threading
import time
import zlib
from collections import deque
from .forwarding import Forwarder, Clip, observations

NODES = ("S01", "S02", "S03")
CHANNEL_ACTIONS = ("video_on","video_off","telemetry_on","telemetry_off")
ACTIONS = ("scan", "bind", "unbind", "pause", "resume", "pulse", *CHANNEL_ACTIONS)
ASLEEP = dict(nodes={}, selected=None, paused=False, sample=None, relayed_bytes=0,
              relayed_frames=0, events=[], relay_pid=None, endpoint_pid=None, echo=None)


def test_picture(slot, number):
    import cv2
    import numpy as np
    canvas = np.full((204, 480, 3), (40, 32, 22), np.uint8)
    colors = [(204,204,204),(88,192,198),(192,188,80),(97,170,95),
              (177,98,174),(84,96,192)]
    for i, color in enumerate(colors):
        canvas[12:110, 12+i*76:86+i*76] = color
    x = 12 + (number * 13 % 452)
    cv2.line(canvas, (x, 12), (x, 110), (255,255,255), 3)
    cv2.putText(canvas, slot + "   FRAME " + str(number).zfill(5), (15,150),
                cv2.FONT_HERSHEY_SIMPLEX, .85, (228,230,210), 2, cv2.LINE_AA)
    cv2.putText(canvas, "SYNTHETIC VIDEO  /  OPENCV", (15,182),
                cv2.FONT_HERSHEY_SIMPLEX, .53, (173,190,165), 1, cv2.LINE_AA)
    ok, jpg = cv2.imencode(".jpg", canvas)
    if not ok:
        raise RuntimeError("测试画面编码失败")
    return jpg.tobytes()


def endpoints(pipe, video=None, usb=None):
    from .simulator import VirtualRadio
    radios, inventory = {}, {}
    selected, frame, echo = None, 0, None
    session = None
    clip = Clip(video) if video else None
    try:
        while True:
            action, slot, marker = pipe.recv()
            if action == "stop":
                break
            sample = None
            error = None
            if action == "scan":
                for node in NODES:
                    if node not in radios:
                        radios[node] = VirtualRadio()
                    inventory[node] = radios[node].discover()
            elif action == "bind":
                if selected and selected != slot:
                    error = "请先解绑当前子机"
                elif slot not in inventory:
                    error = "请先发现设备"
                elif selected is None:
                    inventory[slot] = radios[slot].bind(slot)
                    selected, frame, echo = slot, 0, None
                    session = secrets.token_hex(12)
            elif action == "unbind":
                if selected != slot:
                    error = "所选子机未绑定"
                else:
                    radios[slot] = VirtualRadio()
                    inventory[slot] = radios[slot].discover()
                    selected, echo = None, None
                    session = None
                    if clip:
                        clip.close()
            elif action == "pulse":
                if selected != slot:
                    error = "检测对象与已绑定子机不一致"
                else:
                    echo = dict(slot=slot, marker=marker)
            elif action == "sample" and selected:
                frame += 1
                jpg = clip.next_frame() if clip else test_picture(selected,frame)
                sample = dict(slot=selected, number=frame, values=radios[selected].sensors(),
                              jpeg=jpg, session=session, crc=zlib.crc32(jpg) if jpg else None,
                              source="file" if clip else "synthetic")
            pipe.send(dict(nodes=inventory, selected=selected, sample=sample,
                           session=session, usb=observations(usb),
                           endpoint_pid=os.getpid(), error=error, echo=echo))
    except (EOFError, BrokenPipeError):
        pass
    finally:
        if clip:
            clip.close()
        pipe.close()


def relay(ground, child):
    paused = False
    stream = Forwarder()
    session = None
    events = deque(maxlen=10)
    state = dict(ASLEEP)
    try:
        while True:
            action, slot, marker = ground.recv()
            if action == "stop":
                child.send(("stop", None, None))
                break
            error = None
            state["sample"] = None
            if action in CHANNEL_ACTIONS:
                if not state["selected"] or slot != state["selected"]:
                    error = "请先绑定对应的子机"
                else:
                    channel, enabled = action.split("_")
                    setattr(stream, channel, enabled=="on")
            elif action in ("pause", "resume"):
                if not state["selected"] or slot != state["selected"]:
                    error = "绑定对象已变化"
                else:
                    paused = action == "pause"
                    if paused:
                        state["echo"] = None
                        stream.rtt = None
            elif action == "sample" and paused:
                pass
            elif action == "pulse" and paused:
                error = "中继已暂停"
            elif action in ("scan", "sample", "bind", "unbind", "pulse"):
                previous = state["selected"]
                start = time.perf_counter()
                child.send((action, slot, marker))
                if not child.poll(5):
                    raise TimeoutError("子机进程无回执")
                returned = child.recv()
                returned_session = returned.pop("session")
                if action not in ("bind","unbind") and (returned["selected"]!=previous or returned_session!=session):
                    raise RuntimeError("子机回读会话不匹配")
                state.update(returned)
                error = state.pop("error")
                if action == "unbind" and not error:
                    paused = False
                if state["selected"] != previous:
                    stream = Forwarder()
                    session = returned_session
                if action=="pulse" and not error:
                    if state["echo"] != dict(slot=slot,marker=marker):
                        raise RuntimeError("检测回读不匹配")
                    stream.pulses += 1
                    stream.rtt = round((time.perf_counter()-start)*1000,3)
                sample = state["sample"]
                if sample:
                    state["sample"] = stream.accept(sample,state["selected"],session)
            if action != "sample" and not error:
                events.append(dict(at=time.strftime("%H:%M:%S"), action=action, slot=slot))
            state.update(paused=paused, relayed_frames=stream.frames, relayed_bytes=stream.volume,
                         forwarding=stream.report(),
                         relay_pid=os.getpid(), events=list(events))
            ground.send((error, state))
    except (EOFError, BrokenPipeError):
        pass
    finally:
        ground.close()
        child.close()


class Exhibit:
    def __init__(self, video=None, usb=None):
        self.video, self.usb = video, usb
        self.lock = threading.Lock()
        self.pipe = None
        self.workers = []

    def start(self):
        ctx = mp.get_context("spawn")
        ground, middle = ctx.Pipe()
        uplink, endpoint = ctx.Pipe()
        self.pipe = ground
        try:
            for target, args in [(endpoints, (endpoint,self.video,self.usb)), (relay, (middle, uplink))]:
                proc = ctx.Process(target=target, args=args, daemon=True)
                proc.start()
                self.workers.append(proc)
        finally:
            for pipe in (middle, uplink, endpoint):
                pipe.close()

    def _close(self):
        if self.pipe:
            try:
                self.pipe.send(("stop", None, None))
            except (OSError, EOFError):
                pass
            self.pipe.close()
            self.pipe = None
        for proc in reversed(self.workers):
            proc.join(1)
            if proc.is_alive():
                proc.terminate()
                proc.join(2)
            proc.close()
        self.workers.clear()

    def close(self):
        with self.lock:
            self._close()

    def request(self, action, slot=None):
        with self.lock:
            if action not in (*ACTIONS, "sample") or (
                    action not in ("scan","sample") and slot not in NODES):
                raise ValueError("无效的展台操作")
            try:
                if self.pipe is None:
                    if action == "sample":
                        return dict(ASLEEP)
                    if action != "scan":
                        raise ValueError("请先发现设备")
                    self.start()
                marker = secrets.token_hex(3).upper() if action == "pulse" else None
                self.pipe.send((action, slot, marker))
                if not self.pipe.poll(7):
                    raise TimeoutError("中继进程无回执")
                error, state = self.pipe.recv()
            except (EOFError, OSError, TimeoutError) as exc:
                self._close()
                raise RuntimeError("展台进程已断开，请重新发现设备") from exc
            if error:
                raise ValueError(error)
            if action == "pulse" and state.get("echo") != dict(slot=slot, marker=marker):
                raise RuntimeError("子机返回的检测编号不匹配")
            sample = state["sample"]
            if sample and sample.get("jpeg"):
                sample["jpeg"] = base64.b64encode(sample["jpeg"]).decode("ascii")
            if state.get("usb") is not None:
                now = time.time()
                state["usb"] = {} if state["paused"] else {
                    k:v for k,v in state["usb"].items() if now-3 < v["at"] <= now}
            return state
