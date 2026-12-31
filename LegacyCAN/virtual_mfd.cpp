// In-process peer for the disposable plugin. One synthetic ms per M3 round.
// No bus, driver or firmware writes. Only IF2-consumed replies reach Session.
#include "guest_display.hpp"
#include <cstdlib>
#include <string>
using legacy::Frame;
using legacy::Session;

namespace {
Session radio;
GuestDisplay guestDisplay;
Frame queue[8];
unsigned head, tail, now, nextOffer, batch, indexOut, stage, draws, seq;
bool outstanding;
std::string payload;
void require(bool ok) {
  if (!ok) {
    fprintf(stderr,"MFD fixture rejected stage=%u round=%u\n",stage,now);
    std::abort();
  }
}
void enqueue(Frame f) {
  require(tail-head < 8);
  queue[tail++ % 8] = f;
}
void cluster(const Frame &f) {
  const unsigned reply = f.id + 1;
  const uint8_t area = f.id == 0x680 ? 0 : 16;
  const auto control = f.buf[0];
  fprintf(stderr,"MFD model tx=%x ctl=%x len=%u\n",f.id,control,f.len);
  if (control == 0xa8) return;
  if (control == 0xa0) {
    require(payload.empty());
    seq = 0;
    enqueue({reply,6,{0xa1,4,0x59,0xff,0x32,0xff}});
    return;
  }
  if (control == 0xa3) {
    enqueue({reply,1,{0xa1}});
    return;
  }
  require((control & 15) == seq && (control >> 4 == 1 || control >> 4 == 2));
  seq = (seq+1)&15;
  payload.append(reinterpret_cast<const char *>(f.buf+1),f.len-1);
  require(payload.size() <= 256);
  if (control >> 4 == 2) return;
  require(!payload.empty());
  enqueue({reply,1,{uint8_t(0xb0|seq)}});
  switch (payload[0]) {
  case 0: case 1:
    enqueue({reply,2,{uint8_t(0x30+payload[0]),1}});
    break;
  case 2: case 12:
    enqueue({reply,5,{uint8_t(payload[0]==2 ? 0x32 : 0x33),0x23,area,1,0}});
    break;
  case 9:
    require(payload.size()>2 && payload[1]==area && draws<2 && area==16*draws);
    require(payload.find(area ? "Main" : "FM1")!=std::string::npos);
    ++draws;
    fprintf(stderr,"MFD model draw=%x validated\n",f.id);
    break;
  default: require(false);
  }
  payload.clear();
}
}

extern "C" unsigned mfd_offer(unsigned round, unsigned *words) {
  now = round;
  guestDisplay.tick(round);
  if (!stage) {
    radio.start(now);
    radio.observe(now,{0x66c,8,{0x4c,0x55,1,'A',3,'F','M','1'}});
    enqueue({0x635,3,{100}});
    stage=1;
  }
  if (outstanding || now<nextOffer) return 0;
  if (head==tail && stage==1 && radio.audioVisible()) {
    enqueue({0x5c1,4,{0x22}});
    stage=2;
  } else if (head==tail && stage==2) {
    radio.observe(now,{0x67d,3,{0x4c,0x91,1}});
    radio.observe(now,{0x67d,7,{0x4c,0x94,4,'M','a','i','n'}});
    stage=3;
  } else if (head==tail && stage==3 && draws==2) {
    require(radio.navVisible() && !radio.audioVisible());
    fprintf(stderr,"MFD model both ready round=%u\n",round);
    stage=4;
  }
  if (stage==4) return 0;
  if (head==tail) {
    if (!radio.count) {
      radio.tick(now);
      require(!radio.overflow);
      batch=now;
    }
    while (indexOut<radio.count && now-batch>=radio.pending[indexOut].afterMs)
      cluster(radio.pending[indexOut++].frame);
    if (indexOut==radio.count) {
      radio.drained();
      indexOut=0;
    }
  }
  if (head==tail) return 0;
  auto &f=queue[head%8];
  if (f.id==0x635 || f.id==0x5c1) require(radio.localInput(f));
  words[0]=f.id;
  words[1]=f.len;
  memcpy(words+2,f.buf,8);
  outstanding=true;
  return 1;
}

extern "C" void mfd_read(unsigned arb,unsigned ctrl,const unsigned *words) {
  require(outstanding);
  const Frame &f=queue[head++%8];
  require(((arb>>18)&2047)==f.id && (ctrl&15)==f.len && !memcmp(words,f.buf,8));
  radio.observe(now,f);
  outstanding=false;
  nextOffer=now+50;
}

// Only feed actual observed BAP writes into the radio model during the run.
// The deterministic startup data above remains explicitly synthetic.
extern "C" void mfd_guest_tx(unsigned id, unsigned len, const unsigned *words) {
  if (id!=0x66c && id!=0x67d) return;
  require(len<=8);
  Frame frame{id,static_cast<uint8_t>(len),{}};
  memcpy(frame.buf,words,len);
  guestDisplay.receive(frame,now);
}
