"""Read MCU diagnostics or passively observe child receiver data. No UART writes."""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
import json
import time
import serial
from crsf_input import Reader,parse_crsf
from relay import crc8


class ReturnReader:
    """Passive tap at the input of receiver A, not proof of over-the-air delivery."""
    def __init__(self):
        self.buf=bytearray()
        self.bad=0
        self.latest={}
        self.count=0

    def feed(self, data, now):
        self.buf.extend(data)
        while len(self.buf)>=3:
            if self.buf[0]!=0xc8:
                del self.buf[0]
                continue
            n=self.buf[1]+2
            sensor={(12,8):"battery",(6,7):"vario",(10,30):"attitude"}.get((n,self.buf[2]))
            if not sensor:
                self.bad+=1
                del self.buf[0]
                continue
            if len(self.buf)<n:
                break
            raw=self.buf[:n]
            if crc8(raw[2:-1])!=raw[-1]:
                self.bad+=1
                del self.buf[0]
                continue
            del self.buf[:n]
            self.latest[sensor]=(now,raw[3:-1].hex())
            self.count+=1

    def report(self,now):
        data={k:v for k,(at,v) in self.latest.items() if 0<=now-at<1}
        return dict(fresh=bool(data),count=self.count,invalid=self.bad,payload_hex=data)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("role",choices=["bridge","receiver","return"])
    p.add_argument("port")
    a=p.parse_args()
    reader=Reader()
    sensors=ReturnReader()
    total=0
    rc_at=link_at=last=None
    tick=0
    value=link=None
    with serial.Serial(a.port,115200 if a.role=="bridge" else 420000,timeout=.05) as ser:
        while True:
            if a.role=="bridge":
                raw=ser.read_until(b"\n",512)
                try:
                    msg=json.loads(raw)
                    if isinstance(msg,dict) and msg.get("v")=="ly-b02/1":
                        value=msg
                        last=time.monotonic()
                except (ValueError,UnicodeError):
                    pass
            elif a.role=="return":
                sensors.feed(ser.read(min(max(1,ser.in_waiting),1024)),time.monotonic())
            else:
                for lane,frame in reader.feed(ser.read(min(max(1,ser.in_waiting),1024))):
                    last=time.monotonic()
                    if lane=="rc":
                        value=parse_crsf(lane,frame)
                        rc_at=last
                        total+=1
                    else:
                        link=parse_crsf(lane,frame)
                        link_at=last
            now=time.monotonic()
            if now>=tick:
                fresh=last is not None and now-last<1
                if a.role=="bridge":
                    row=dict(fresh=fresh,bridge=value if fresh else None)
                elif a.role=="return":
                    row=sensors.report(now)
                else:
                    row=dict(fresh=fresh,count=total,invalid=reader.bad,
                             channels=value if rc_at is not None and now-rc_at<.1 else None,
                             link=link if link_at is not None and now-link_at<.7 else None)
                print(json.dumps(dict(at=time.time(),**row)),flush=True)
                tick=now+.2


if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
