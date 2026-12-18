// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <stdint.h>
#include <string.h>

namespace ly {
inline uint8_t crc8(const uint8_t *p, unsigned n) {
  uint8_t crc = 0;
  while (n--) {
    crc ^= *p++;
    for (int i=0;i<8;i++)
      crc = (crc & 128) ? uint8_t((crc << 1)^0xd5) : uint8_t(crc << 1);
  }
  return crc;
}

struct Parser {
  uint8_t buf[64]={};
  unsigned n=0;
  uint32_t bad=0, last=0;
  uint8_t address=0xc8;
  uint32_t gap=4;
  void discard() { n=0; }
  bool push(uint8_t c,uint32_t now) {
    if (n && now-last>gap) { bad++; discard(); }
    last=now;
    if (!n && c!=address) return false;
    buf[n++]=c;
    if (n==2 && (c<2 || c>62)) {
      bad++; n=c==address ? 1 : 0;
      return false;
    }
    if (n>=4 && n==unsigned(buf[1])+2) {
      bool ok=crc8(buf+2,n-3)==buf[n-1];
      if (!ok) bad++;
      discard();
      return ok;
    }
    return false;
  }
};

inline unsigned ch(const uint8_t* frame,unsigned index) {
  unsigned bit=index*11, val=0;
  for (unsigned i=0;i<11;i++,bit++)
    val |= ((frame[3+bit/8]>>(bit%8))&1u)<<i;
  return val;
}

// The only way into RUN is a fresh press following an observed release.
// There is no host command, channel generator, or replay buffer.
struct ReturnPath {
  Parser parser;
  uint8_t echo[26]={};
  unsigned pos=26;
  uint32_t since=0, verified=0, mismatches=0, filtered=0, stats=0;
  uint32_t lastStats=0;
  bool confirmed=false;
  int quality=-1;
  ReturnPath() {
    parser.address=0xea;
    // The module can split telemetry between handset polling windows.
    parser.gap=80;
  }
  void reset() {
    pos=26; parser.discard(); quality=-1; confirmed=false;
  }
  bool pending() const { return pos<26; }
  void expect(const uint8_t *sent,uint32_t now) {
    memcpy(echo,sent,26); pos=0; since=now;
  }
  bool expired(uint32_t now) {
    if (!pending() || now-since<12) return false;
    mismatches++; reset(); return true;
  }
  // -1 = bad echo, 0 = no return, >0 = length to send to receiver A.
  int push(uint8_t c,uint32_t now,uint8_t *out) {
    if (pending()) {
      if (c!=echo[pos]) { mismatches++; reset(); return -1; }
      if (++pos==26) { verified++; confirmed=true; }
      return 0;
    }
    if (!confirmed || !parser.push(c,now)) return 0;
    const uint8_t *f=parser.buf;
    const uint8_t len=f[1], kind=f[2];
    if (kind==0x14 && len==12 && f[5]<=100 && f[7]<=1 && f[11]<=100) {
      stats++; lastStats=now; quality=f[5];
      return 0; // Never replace hop A statistics with those from hop B.
    }
    if (!((kind==0x08 && len==10) || (kind==0x07 && len==4) ||
          (kind==0x1e && len==8))) { filtered++; return 0; }
    memcpy(out,f,len+2);
    out[0]=0xc8; // Standard FC-facing serial sync. Not covered by the CRC.
    return len+2;
  }
};

struct Guard {
  bool first=true, running=false, released=false, wasDown=true, seen=false, link=false;
  uint32_t rcAt=0, linkAt=0, lastTx=0, count=0, rejected=0, stats=0;
  uint8_t quality=0, good=0;
  const char *reason="BOOT";
  void stop(const char *why) {
    running=false; released=false; good=0; reason=why;
  }
  void fault(const char *why) {
    stop(why); seen=false; link=false;
  }
  bool healthy(uint32_t now) const {
    return seen && now-rcAt<100 && link && quality && now-linkAt<700;
  }
  void poll(uint32_t now,bool down) {
    if (seen && now-rcAt>=100) { seen=false; stop("RC_TIMEOUT"); }
    if (link && now-linkAt>=700) { link=false; stop("LINK_TIMEOUT"); }
    if (!down) {
      if (running) stop("RELEASED");
      released=true;
    } else if (!wasDown) {
      if (released && healthy(now) && good>=5) {
        first=true; running=true; reason="ENABLED"; lastTx=now-20;
      } else stop("NOT_READY");
      released=false;
    }
    wasDown=down;
  }

  // Input must be a complete, CRC-checked receiver frame.
  bool accept(const uint8_t *frame,uint32_t now,uint8_t *out) {
    if (frame[2]==0x14 && frame[1]==12) {
      stats++;
      quality=frame[5];
      if (!quality || quality>100 || frame[7]>1 || frame[11]>100) {
        link=false; stop("BAD_LINK"); return false;
      }
      link=true; linkAt=now;
      return false;
    }
    if (frame[2]!=0x16 || frame[1]!=24) return false;
    for (unsigned i=0;i<5;i++) {
      unsigned v=ch(frame,i);
      if (v<100 || v>1900) { rejected++; fault("RANGE"); return false; }
    }
    if (ch(frame,4)>400) { rejected++; stop("AUX1_HIGH"); return false; }
    if (!seen || now-rcAt>=100) good=0;
    seen=true; rcAt=now; count++;
    if (ch(frame,2)<=300 && healthy(now)) { if (good<5) good++; }
    else good=0;
    if (!running || !healthy(now) || now-lastTx<20) return false;
    if (first && ch(frame,2)>300) { stop("START_THROTTLE"); return false; }
    first=false;
    memcpy(out,frame,26);
    out[0]=0xee; // module address is outside the CRSF CRC
    lastTx=now;
    return true;
  }
};
} // namespace ly
