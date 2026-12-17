#include "../firmware/monitor/crsf.h"
#include <assert.h>
#include <stdio.h>

int main() {
  Decoder d;
  uint8_t stats[] = {0xc8,12,0x14,53,71,97,0xfe,1,0,0,0,0,0,0};
  const uint8_t test[] = "123456789";
  assert(Decoder::checksum(test,9)==0xbc);
  auto send = [&](uint32_t at) {
    stats[13] = Decoder::checksum(stats+2,11);
    for (auto byte : stats) d.feed(byte,at);
  };
  d.feed(0xc8,0);
  d.feed(62,1);
  send(100);
  assert(d.stats.valid && d.stats.dbm==-71 && d.stats.snr==-2);
  stats[13]^=1;
  for (auto byte : stats) d.feed(byte,110);
  assert(d.crcErrors==1 && d.stats.seq==1);
  d.expire(3100);
  assert(!d.stats.valid && !d.validFrames);
  stats[7]=0;
  send(3500);
  assert(d.stats.dbm==-53 && d.stats.valid);
  stats[5]=0;
  send(3700);
  assert(!d.stats.valid);
  uint8_t slots[26]={0xc8,24,0x16};
  memset(slots+3,0x55,22);
  slots[25]=Decoder::checksum(slots+2,23);
  for(auto b: slots) d.feed(b,3900);
  assert(d.channelCount==16);
  d.expire(4900);
  assert(d.channelCount==0);
  puts("PASS CRC8, resync, antenna selection, invalid LQ, stale and 16-slot presence");
}
