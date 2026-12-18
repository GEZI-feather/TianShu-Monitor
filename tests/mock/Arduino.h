// SPDX-License-Identifier: GPL-3.0-only
// Host-only pin and UART doubles. No physical device access.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cassert>
#include <deque>
#include <vector>
#include <cstdarg>
#include <string>

using hardwareSerial_error_t=int;
constexpr int HIGH=1, LOW=0, OUTPUT=2, INPUT=3, INPUT_PULLUP=4, SERIAL_8N1=5;
bool pin[32]={};
uint32_t clock_ms=0, clock_us=0;
void pinMode(int,int){}
void digitalWrite(int p,int v) {pin[p]=v;}
int digitalRead(int p) {return pin[p];}
uint32_t millis() {return clock_ms;}
uint32_t micros() {return clock_us++;}
void delay(uint32_t n){clock_ms+=n;}

struct Port {
  int baud=0, rx=-1, tx=-1;
  bool invert=false, echo=false;
  std::vector<std::vector<uint8_t>> writes;
  std::deque<uint8_t> fifo;
  std::string diagnostic;
  void (*error)(int)=nullptr;
  void begin(int rate,int=0,int r=-1,int t=-1,bool inv=false){
    baud=rate;rx=r;tx=t;invert=inv;
  }
  void onReceiveError(void (*f)(int)){error=f;}
  void setRxBufferSize(int){}
  void setTxBufferSize(int){}
  void flush(bool){}
  int availableForWrite(){return 1024;}
  int available(){return (int)fifo.size();}
  int read(){if(fifo.empty())return -1;int v=fifo.front();fifo.pop_front();return v;}
  void append(const std::vector<uint8_t> &data){fifo.insert(fifo.end(),data.begin(),data.end());}
  size_t write(const uint8_t *p,size_t n){
    if(tx==17)assert(!pin[5] && !pin[4]);
    writes.emplace_back(p,p+n);
    if(echo)append(writes.back());
    return n;
  }
  void printf(const char *fmt,...){
    char buf[512]={};
    va_list ap;va_start(ap,fmt);vsnprintf(buf,sizeof(buf),fmt,ap);va_end(ap);
    diagnostic=buf;
  }
} Serial,Serial1,Serial2;
