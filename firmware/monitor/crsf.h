#pragma once
#include <stdint.h>
#include <string.h>

struct Stats {
  uint32_t at = 0, seq = 0;
  int dbm = 0, quality = 0, snr = 0;
  bool valid = false;
};

class Decoder {
  uint8_t buf[64] = {};
  unsigned used = 0;
  uint32_t lastByte = 0;
  void drop() {
    --used;
    memmove(buf, buf + 1, used);
  }
public:
  Stats stats;
  uint32_t crcErrors = 0, validFrames = 0, channelFrames = 0, lastChannel = 0;
  uint32_t lastSeen = 0;
  unsigned channelCount = 0;
  void expire(uint32_t now) {
    if (now - stats.at >= 3000) stats.valid = false;
    if (now - lastChannel >= 1000) channelCount = 0;
    if (now - lastSeen >= 3000) validFrames = 0;
  }
  static uint8_t checksum(const uint8_t* data, int size) {
    uint8_t crc = 0;
    while (size--) {
      crc ^= *data++;
      for (int i=0; i<8; ++i)
        crc = (crc & 0x80) ? (crc << 1) ^ 0xd5 : crc << 1;
    }
    return crc;
  }
  void feed(uint8_t b, uint32_t now) {
    if (now - lastByte > 25) used = 0;
    lastByte = now;
    buf[used++] = b;
    while (used >= 2) {
      if (buf[0] != 0xc8 || buf[1] < 2 || buf[1] > 62) {
        drop();
        continue;
      }
      unsigned n = buf[1] + 2;
      if (used < n) return;
      if (checksum(buf + 2, n - 3) != buf[n - 1]) {
        ++crcErrors;
        drop();
        continue;
      }
      ++validFrames;
      lastSeen = now;
      if (buf[2] == 0x14 && n >= 14) {
        const uint8_t* p = buf + 3;
        stats.seq++;
        stats.at = now;
        stats.quality = p[2];
        stats.snr = int8_t(p[3]);
        stats.dbm = p[4] <= 1 ? -int(p[p[4]]) : 0;
        stats.valid = stats.quality > 0 && stats.quality <= 100 &&
                      stats.dbm < 0 && stats.dbm >= -150;
      } else if (buf[2] == 0x16 && n >= 26) {
        ++channelFrames;
        lastChannel = now;
        channelCount = 0;
        // Count populated slots only. Discard the channel values.
        for (int channel=0; channel<16; ++channel) {
          unsigned value = 0;
          for (int i=0; i<11; ++i) {
            unsigned bit = channel*11 + i;
            value |= ((buf[3 + bit/8] >> (bit%8)) & 1u) << i;
          }
          if (value && value != 2047) ++channelCount;
        }
      }
      used -= n;
      memmove(buf, buf + n, used);
    }
  }
};
