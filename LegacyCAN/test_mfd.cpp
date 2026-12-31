#include "guest_display.hpp"
#include <initializer_list>
#include <cassert>
#include "dcan_tx.h"
extern "C" unsigned mfd_offer(unsigned, unsigned *);
extern "C" void mfd_read(unsigned, unsigned, const unsigned *);
int main() {
  GuestDisplay display;
  display.receive({0x681,2,{0x30,1}},17000);
  display.tick(17000);
  assert(!display.frames && !display.rendered[0]);
  display.receive({0x66c,8,{0x4c,0x55,1,'A',3,'F','M','2'}},18000);
  for(unsigned t=18000;t<26000;t+=10) display.tick(t);
  const auto &audio=display.h.sim.channel(cluster_sim::ChannelId::Audio);
  assert(display.rendered[0] && audio.hasText("FM2") && !audio.protocolErrors);
  display.receive({0x67d,3,{0x4c,0x91,1}},26000);
  display.receive({0x67d,7,{0x4c,0x94,4,'P','i','n','e'}},26000);
  for(unsigned t=26000;t<34000;t+=10) display.tick(t);
  const auto &nav=display.h.sim.channel(cluster_sim::ChannelId::Nav);
  assert(display.rendered[1] && nav.hasText("Pine") && !nav.protocolErrors);
  unsigned obj[5]={0,0xa0000000u|(0x66cu<<18),0x888};
  assert(dcan_tx_request(0xb7,obj)==0x66c);
  assert(dcan_tx_request(0x84,obj)==0x66c);
  assert(dcan_tx_request(0xf3,obj)==-1 && dcan_tx_request(0x3f,obj)==-1);
  obj[1]|=0x40000000;
  assert(dcan_tx_request(0xb7,obj)==-1);
  obj[1]=0x80000000;
  assert(dcan_tx_request(0x84,obj)==-1);
  unsigned slots[65][5]={};
  for(unsigned i : {9u, 64u}) {
    unsigned *o=slots[i];
    o[1]=0xb0d80000;
    o[2]=0x888;
    o[3]=0x12345678;
    o[4]=0xabcdef01;
    dcan_flags(0xb7,o);
  }
  assert(dcan_bank(slots,0x80)==256 && dcan_bank(slots,0x84)==0x80000000);
  assert(dcan_bank(slots,0xe4)==0x80000000);
  assert(!dcan_retire(slots,3) && !dcan_irq(slots));
  assert(dcan_retire(slots,2)==9 && dcan_retire(slots,2)==64);
  assert(!dcan_retire(slots,2) && dcan_irq(slots)==9);
  assert(!dcan_bank(slots,0x80) && dcan_bank(slots,0xc0)==256);
  assert(slots[9][2]==0x2888 && slots[9][3]==0x12345678 && slots[9][4]==0xabcdef01);
  dcan_flags(8,slots[9]);
  assert(dcan_irq(slots)==64);
  dcan_flags(0x88,slots[64]);
  assert(!dcan_irq(slots));
  slots[9][2]=0x8088;
  dcan_flags(0x84,slots[9]);
  assert(dcan_retire(slots,2)==9 && !dcan_irq(slots) && slots[9][2]==0x88);
  unsigned reads[2]={}, keys=0, dimmer=0;
  for(unsigned t=4500;t<=24000;++t) {
    unsigned f[4];
    if (!mfd_offer(t,f)) continue;
    switch (f[0]) {
    case 0x635: assert(f[2]==0xd00064); ++dimmer; break;
    case 0x5c1: assert(f[2]==2 && f[1]==4); ++keys; break;
    case 0x681: ++reads[0]; break;
    case 0x683: ++reads[1]; break;
    default: assert(false);
    }
    mfd_read(f[0]<<18,f[1],f+2);
  }
  assert(dimmer==1 && keys==1 && reads[0]>=10 && reads[1]>=10);
}
