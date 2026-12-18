// SPDX-License-Identifier: GPL-3.0-only
// Exercise the actual sketch, not a separate implementation of its routing.
#include "../firmware/mother_bridge/mother_bridge.ino"
#include <algorithm>
using Bytes=std::vector<uint8_t>;
Bytes makeFrame(uint8_t addr,uint8_t type,Bytes payload){
  Bytes f={addr,uint8_t(payload.size()+2),type};
  f.insert(f.end(),payload.begin(),payload.end());
  f.push_back(ly::crc8(f.data()+2,(unsigned)payload.size()+1));
  return f;
}
Bytes rc(uint16_t throttle=172){
  Bytes values(22);
  for(int i=0;i<16;i++){
    unsigned v=i==2?throttle:i==4?172:992;
    for(int k=0;k<11;k++)if(v&(1u<<k))values[(11*i+k)/8]|=1u<<((11*i+k)%8);
  }
  return makeFrame(0xc8,0x16,values);
}
void step(unsigned wait=1){clock_ms+=wait;loop();}
void feed(Port &port,Bytes data,unsigned wait=1){port.append(data);step(wait);}
void enable(){
  pin[4]=true;
  step();step(65);
  feed(Serial1,makeFrame(0xc8,0x14,{60,62,97,8,0,2,1,72,96,7}));
  for(int i=0;i<5;i++)feed(Serial1,rc(),8);
  assert(!guard.running && guard.good==5);
  pin[4]=false;step();
  assert(guard.running);
}
int main(){
  setup();
  assert(Serial1.baud==420000 && Serial1.tx==15 && Serial1.rx==18 && !Serial1.invert);
  assert(Serial2.baud==400000 && Serial2.invert && Serial2.rx==16 && Serial2.tx==17);
  assert(pin[5]);
  Serial2.echo=true;
  const auto battery=makeFrame(0xea,8,{0,162,0,41,0,0,87,93});
  feed(Serial2,battery);
  assert(Serial1.writes.empty());
  enable();
  feed(Serial2,battery);
  assert(Serial1.writes.empty());
  feed(Serial1,rc());
  auto out=rc();out[0]=0xee;
  assert(Serial2.writes.size()==1 && Serial2.writes[0]==out && pin[5]);
  step();assert(feedback.verified==1);
  puts("PASS real sketch setup, enable, channel transport and bus echo");
  auto first=Bytes(battery.begin(),battery.begin()+6);
  auto last=Bytes(battery.begin()+6,battery.end());
  feed(Serial2,first);
  feed(Serial1,rc(),21);step();
  feed(Serial2,last);
  for(auto f:{makeFrame(0xea,7,{0,9}),makeFrame(0xea,0x1e,{0,1,0,2,0,3})})feed(Serial2,f);
  assert(Serial1.writes.size()==3 && returned==3);
  auto expected=battery;expected[0]=0xc8;
  assert(Serial1.writes[0]==expected && Serial1.writes[1][2]==7 && Serial1.writes[2][2]==30);
  feed(Serial2,makeFrame(0xea,20,{60,62,85,8,0,2,1,72,96,7}));
  assert(feedback.quality==85 && guard.quality==97);
  puts("PASS split battery across two polls, vario, attitude and isolated link statistics");
  feed(Serial2,makeFrame(0xea,0x32,{1,2}));
  feed(Serial2,makeFrame(0xea,0x16,Bytes(22)));
  feed(Serial2,makeFrame(0xea,8,{1,2}));
  auto bad=battery;bad.back()^=1;feed(Serial2,bad);
  assert(Serial1.writes.size()==3 && feedback.filtered==3 && feedback.parser.bad==1);
  feed(Serial1,rc(),21);Serial2.fifo.front()^=1;step();
  assert(!guard.running && feedback.mismatches==1 && pin[5]);
  feed(Serial2,battery);
  assert(Serial1.writes.size()==3);
  puts("PASS command rejection, echo mismatch, invalid CRC and no forwarding after lock");
  enable();Serial2.echo=false;feed(Serial1,rc());step(13);
  assert(!guard.running && feedback.mismatches==2);
  enable();feed(Serial1,rc(1200));
  assert(!guard.running);
  enable();pin[6]=true;feed(Serial1,rc());pin[6]=false;
  assert(!guard.running && busy==1);
  enable();Serial1.error(1);step();assert(!guard.running);
  step(251);
  assert(Serial.diagnostic.find("ly-b02/1")!=std::string::npos);
  puts("PASS echo timeout, first-frame throttle, bus busy and UART fault");
  std::printf("%s",Serial.diagnostic.c_str());
  for(const auto &wire:Serial1.writes){
    std::printf("RXA ");
    for(uint8_t b:wire)std::printf("%02x",unsigned(b));
    std::puts("");
  }
}
