// SPDX-License-Identifier: GPL-3.0-only
// ESP32-S3-DevKitC-1. No wireless stack. See wiring before applying power.
#include <Arduino.h>
#include "bridge.h"
#include "driver/gpio.h"

constexpr int PRESS=4, DISABLE=5, BUS=6, RX_A=18, TX_A=15, RX_B=16, TX_B=17;
ly::Parser decoder;
ly::Guard guard;
ly::ReturnPath feedback;
uint32_t returned=0, battery=0, attitude=0, vario=0;
uint32_t tx=0, busy=0, lastReport=0, upSince=0;
bool stableUp=false, previouslyUp=false;
volatile bool overrun=false;

void setup() {
  gpio_set_level(GPIO_NUM_5,1);
  pinMode(DISABLE,OUTPUT);
  digitalWrite(DISABLE,HIGH);
  pinMode(PRESS,INPUT_PULLUP);
  pinMode(BUS,INPUT);
  Serial.setTxBufferSize(1024);
  Serial.begin(115200);
  Serial1.setRxBufferSize(512);
  Serial1.begin(420000,SERIAL_8N1,RX_A,TX_A,false);
  Serial1.onReceiveError([](hardwareSerial_error_t){overrun=true;});
  Serial2.setRxBufferSize(512);
  Serial2.begin(400000,SERIAL_8N1,RX_B,TX_B,true);
  Serial2.onReceiveError([](hardwareSerial_error_t){overrun=true;});
}

bool clearBus() {
  const uint32_t start=micros();
  do {
    if (digitalRead(BUS)) return false;
  } while (micros()-start<45);
  return true;
}

void sendOne(const uint8_t *frame) {
  if (!clearBus()) { busy++; guard.fault("BUS_BUSY"); return; }
  if (digitalRead(PRESS) || overrun) { guard.fault("INHIBIT"); return; }
  if (feedback.pending() || Serial2.available()) { guard.fault("ECHO_BUSY"); return; }
  feedback.expect(frame,millis());
  digitalWrite(DISABLE,LOW);
  const size_t n=Serial2.write(frame,26);
  Serial2.flush(true);
  digitalWrite(DISABLE,HIGH);
  if (n==26) tx++;
  else guard.fault("WRITE");
}

void readReturn() {
  uint32_t now=millis();
  if (feedback.expired(now)) guard.fault("ECHO_TIMEOUT");
  int available=Serial2.available();
  if (available>192 || overrun) {
    feedback.reset();
    guard.fault("RETURN_BACKLOG");
    while (available-->0) Serial2.read();
    return;
  }
  if (!guard.running) feedback.reset();
  while (available-->0) {
    int c=Serial2.read();
    if (c<0) break;
    now=millis();
    if (!guard.running || !guard.healthy(now) || digitalRead(PRESS) || overrun) {
      feedback.reset(); continue;
    }
    uint8_t out[64];
    const int n=feedback.push((uint8_t)c,now,out);
    if (n<0) { guard.fault("ECHO_MISMATCH"); continue; }
    if (n>0) {
      if (Serial1.availableForWrite()<n || Serial1.write(out,n)!=(size_t)n) {
        guard.fault("RETURN_WRITE"); continue;
      }
      returned++;
      if (out[2]==0x08) battery++;
      if (out[2]==0x07) vario++;
      if (out[2]==0x1e) attitude++;
    }
  }
}

void loop() {
  uint32_t now=millis();
  bool up=digitalRead(PRESS);
  if (up && !previouslyUp) upSince=now;
  previouslyUp=up;
  // Opening the switch immediately disconnects the hardware buffer.
  if (up) {
    if (guard.running) guard.stop("RELEASED");
    stableUp=now-upSince>=60;
    if (stableUp) guard.poll(now,false);
    else guard.poll(now,guard.wasDown);
  } else {
    guard.poll(now,true);
    stableUp=false;
  }
  readReturn();
  int available=Serial1.available();
  if (overrun || available>96) {
    overrun=false;
    feedback.reset();
    guard.fault("UART_BACKLOG");
    decoder.discard();
    while (available-->0) Serial1.read();
    return;
  }
  while (available-->0) {
    int c=Serial1.read();
    if (c<0) break;
    uint8_t output[26];
    now=millis();
    guard.poll(now,up ? guard.wasDown : true);
    if (decoder.push((uint8_t)c,now) && guard.accept(decoder.buf,now,output)) {
      if (!up) sendOne(output);
    }
  }
  now=millis();
  if (now-lastReport>=250 && Serial.availableForWrite()>=420) {
    lastReport=now;
    Serial.printf("{\"v\":\"ly-b02/1\",\"ms\":%lu,\"run\":%d,\"ready\":%d,\"why\":\"%s\","
      "\"rc\":%lu,\"link\":%lu,\"lq\":%d,\"tx\":%lu,\"bad\":%lu,\"busy\":%lu,"
      "\"echo\":%lu,\"mismatch\":%lu,\"return\":%lu,\"filtered\":%lu,\"bad_return\":%lu,"
      "\"battery\":%lu,\"attitude\":%lu,\"vario\":%lu,\"lq_b\":%d}\n",
      (unsigned long)now,int(guard.running),int(guard.healthy(now)&&guard.good>=5&&guard.released),
      guard.reason,(unsigned long)guard.count,(unsigned long)guard.stats,
      guard.link ? int(guard.quality) : -1,(unsigned long)tx,
      (unsigned long)(guard.rejected+decoder.bad),(unsigned long)busy,
      (unsigned long)feedback.verified,(unsigned long)feedback.mismatches,(unsigned long)returned,
      (unsigned long)feedback.filtered,(unsigned long)feedback.parser.bad,
      (unsigned long)battery,(unsigned long)attitude,(unsigned long)vario,
      guard.running && now-feedback.lastStats<700 ? feedback.quality : -1);
  }
  delay(1);
}
