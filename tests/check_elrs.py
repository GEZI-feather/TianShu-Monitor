"""Check bytes from the sketch against pinned upstream ExpressLRS UART parsing.
Requires Python, a C++17 compiler and either local upstream files or explicit --fetch.
The host stub counts the enqueue boundary, not radio transmission.
"""
# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import urllib.request
from witness import ReturnReader

REV = "ee188b4efb9a707f682e8b2d966cd670de92ab50"
FILES = {
    "Telemetry/telemetry.cpp": "2f1c9a32d8e4bd7f278e9190d25549a078d72b3c1df41b1fa89be3d5b8cd9d43",
    "CRC/crc.cpp": "291d6b198b9002518b53266c4332f5214279cd945502654809d3af7c14ab06b7",
    "CRC/crc.h": "5c5fb78090f969ade35e0734d28dba7ddef4519bbf77e2ce29e397256ff189ea",
}
HOST = """
#include "crc.cpp"
#include <cassert>
#include <vector>
constexpr unsigned CRSF_SYNC_BYTE=0xc8, CRSF_ADDRESS_RADIO_TRANSMITTER=0xea,
    CRSF_ADDRESS_CRSF_RECEIVER=0xec, CRSF_MAX_PACKET_LEN=64,
    CRSF_FRAME_NOT_COUNTED_BYTES=2, CRSF_TELEMETRY_LENGTH_INDEX=1, CRSF_TELEMETRY_CRC_LENGTH=1;
GENERIC_CRC8 crsf_crc(0xd5);
struct Telemetry {
    enum { TELEMETRY_IDLE,RECEIVING_LENGTH,RECEIVING_DATA } telemetry_state=TELEMETRY_IDLE;
    unsigned currentTelemetryByte=0,accepted=0;
    uint8_t CRSFinBuffer[64]={};
    bool RXhandleUARTin(uint8_t data);
    void AppendTelemetryPackage(uint8_t*){accepted++;}
    void CheckCrsfBatterySensorDetected(){}
    void CheckCrsfBaroSensorDetected(){}
};
"""
CHECK = """
int main(){
    Telemetry rx;
    unsigned i=0;
    for(auto packet:packets){
        for(auto b:packet)rx.RXhandleUARTin(b);
        if(rx.accepted!=++i)return 1;
        packet.back()^=1;
        for(auto b:packet)rx.RXhandleUARTin(b);
        if(rx.accepted!=i)return 1;
    }
    return rx.accepted==3 ? 0 : 1;
}
"""


def check(root,local,work):
    for name,digest in FILES.items():
        f=Path(name).name
        if local:
            data=(local/f).read_bytes()
        else:
            url="https://raw.githubusercontent.com/ExpressLRS/ExpressLRS/"+REV+"/src/lib/"+name
            with urllib.request.urlopen(url,timeout=25) as resp:
                data=resp.read()
        data=data.replace(b"\r\n",b"\n")
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError("Unexpected upstream source: "+name)
        (work/f).write_bytes(data)
    src=(work/"telemetry.cpp").read_text("utf8")
    start=src.index("bool Telemetry::RXhandleUARTin(")
    parser=src[start:src.index("\n}",start)+2]
    (work/"targets.h").write_text("#define ICACHE_RAM_ATTR\n",encoding="ascii")
    env=dict(os.environ,TEMP=str(work),TMP=str(work))
    def build(source,exe,include):
        if os.name=="nt":
            cmd=["cl","/nologo","/EHsc","/std:c++17","/I"+str(include),str(source),"/Fe:"+exe+".exe"]
        else:
            cmd=["c++","-std=c++17","-I",str(include),str(source),"-o",exe]
        subprocess.run(cmd,cwd=work,env=env,check=True,stdout=subprocess.PIPE)
        return subprocess.check_output([str(work/(exe+(".exe" if os.name=="nt" else "")))],cwd=work)
    log=build(root/"tests/sketch.cpp","sketch",root/"tests/mock")
    frames=[bytes.fromhex(x[4:].decode()) for x in log.splitlines() if x.startswith(b"RXA ")]
    if [f[2] for f in frames]!=[8,7,30]:
        raise AssertionError("Unexpected frame sequence")
    tap=ReturnReader()
    for f in frames:
        tap.feed(f,0)
    if tap.count!=3 or tap.bad:
        raise AssertionError("Independent reader failed")
    packets="std::vector<std::vector<uint8_t>> packets={"+",".join(
        "{"+",".join(map(str,f))+"}" for f in frames)+"};"
    test=work/"verify.cpp"
    test.write_text(HOST+parser+"\n"+packets+CHECK,encoding="utf8")
    build(test,"verify",work)
    return dict(revision=REV,accepted=3,rejected_crc=3,return_payloads=tap.report(0)["payload_hex"],
                endpoint="RXhandleUARTin before RF queue",hardware="UNKNOWN",software="PASS")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--fetch",action="store_true")
    source.add_argument("--local",type=Path)
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(check(Path(__file__).resolve().parents[1],args.local,Path(temp)),indent=2))
