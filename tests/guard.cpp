#include "../firmware/mother_bridge/bridge.h"
#include <cstdio>
#include <cassert>
using namespace ly;
uint8_t rc[26]={0xc8,24,0x16}, link[14]={0xc8,12,0x14,60,61,98,4,0,1,3,69,97,3}, out[26];
void pack(unsigned throttle=172,unsigned aux=172) {
  memset(rc+3,0,22);
  for (int i=0;i<16;i++) {
    int v=(i==2?throttle:i==4?aux:992);
    for(int j=0;j<11;j++) if(v & (1<<j)) rc[3+(11*i+j)/8] |= (1<<((11*i+j)%8));
  }
  rc[25]=crc8(rc+2,23);
}
void qualify(Guard &g, uint32_t t) {
  pack(); g.poll(t,false); g.accept(link,t,out);
  for(int i=0;i<5;i++) assert(!g.accept(rc,t+i*10,out));
  g.poll(t+41,true);
  assert(g.running);
}
int main(){
  pack();
  link[13]=crc8(link+2,11);
  assert(crc8((const uint8_t*)"123456789",9)==0xbc);
  Parser parser;
  unsigned valid=0;
  for (auto v:rc) valid+=parser.push(v,20);
  assert(valid==1 && !memcmp(parser.buf,rc,26));
  rc[25]^=1;
  for(auto v:rc) assert(!parser.push(v,21));
  assert(parser.bad==1);
  parser.push(0xc8,22); parser.push(24,35);
  assert(parser.bad==2);
  for(unsigned i=0;i<100000;i++)parser.push(uint8_t(17*i+23),i/10);
  puts("PASS CRC, lengths, silence reset and noise");
  Guard g;
  pack();
  g.poll(0,true); g.accept(link,0,out);
  for(int i=0;i<9;i++)assert(!g.accept(rc,i*10,out));
  assert(!g.running);
  qualify(g,100);
  assert(g.accept(rc,142,out) && out[0]==0xee && !memcmp(rc+1,out+1,25));
  assert(!g.accept(rc,150,out));
  assert(g.accept(rc,162,out));
  g.poll(163,false);
  assert(!g.running && !g.accept(rc,190,out));
  puts("PASS held at boot, manual enable, 50 Hz cap, bit preservation and release");
  qualify(g,200);
  g.poll(340,true); assert(!g.running);
  assert(!g.accept(rc,341,out));
  g.poll(342,true); assert(!g.running);
  qualify(g,400);
  for(int i=450;i<1100;i+=20){g.poll(i,true);g.accept(rc,i,out);}
  g.poll(1100,true); assert(!g.running);
  qualify(g,1200); link[5]=0;g.accept(link,1250,out);link[5]=98;
  assert(!g.running);
  puts("PASS loss of RC, loss of link stats, zero LQ, no automatic restart");
  qualify(g,1300);
  pack(172,1811); assert(!g.accept(rc,1350,out) && !g.running);
  pack(1100);
  g.poll(1360,false);for(int i=0;i<8;i++)g.accept(rc,1360+i*10,out);
  g.poll(1440,true); assert(!g.running);
  qualify(g,1500); pack(0);assert(!g.accept(rc,1550,out) && !g.running);
  qualify(g,0xfffffff0u);assert(g.accept(rc,30,out));
  g.fault("UART_BACKLOG");assert(!g.accept(rc,60,out));
  puts("PASS AUX1, throttle, invalid range, clock wrap and fault latch");
}
