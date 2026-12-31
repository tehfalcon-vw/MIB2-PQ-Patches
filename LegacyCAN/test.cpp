#include "session.hpp"
#include <cassert>
#include <string>
using namespace legacy;
struct Bench {
  Session s;
  uint32_t t = 1, tx = 0x680;
  void reply(Frame f) {
    f.id = tx + 1;
    s.observe(t, f);
  }
  std::string transfer(bool ack = true) {
    s.drained();
    s.tick(++t);
    assert(!s.overflow && s.count);
    std::string payload;
    for (unsigned i = 0; i < s.count; i++) {
      auto &f = s.pending[i].frame;
      assert(f.id == tx && f.len >= 1 && f.len <= 8);
      payload.append((const char *)f.buf + 1, f.len - 1);
    }
    t += s.pending[s.count - 1].afterMs;
    auto seq = s.pending[s.count - 1].frame.buf[0];
    assert((seq & 0xf0) == 0x10);
    if (ack) reply({0, 1, {uint8_t(0xb0 | ((seq + 1) & 15))}});
    return payload;
  }
  std::string draw(uint8_t area) {
    s.drained();
    s.tick(++t);
    assert(s.count == 1 && s.pending[0].frame.id == tx &&
           s.pending[0].frame.buf[0] == 0xa0);
    reply({0, 1, {0xa1}});
    transfer();
    reply({0, 2, {0x30, 1}});
    transfer();
    reply({0, 2, {0x31, 1}});
    transfer();
    reply({0, 5, {0x32, 0x23, area, 1, 0}});
    transfer();
    reply({0, 5, {0x33, 0x23, area, 1, 0}});
    t += 5001;
    return transfer();
  }
};
int main(int argc, char **argv) {
  bool replay = argc == 2 && !strcmp(argv[1], "--vectors");
  auto emit = [replay](const Frame &f) {
    if (replay)
      printf("%x %u %u %u %u %u\n", f.id, f.len, f.buf[0], f.buf[1],
             f.buf[2], f.buf[3]);
  };
  Bench b;
  auto &s = b.s;
  for (int i = 0; i < 256; i++) {
    Frame f{0x635, 3, {uint8_t(i)}};
    assert(s.localInput(f));
    int want = i == 0    ? 253
               : i < 26  ? 32
               : i > 100 ? 208
                         : 32 + ((i - 26) * 176 + 37) / 74;
    assert(f.buf[2] == want);
    emit(f);
  }
  Frame normal{0x635, 3, {80, 0, 20}}, up{0x5c1, 4, {0x22}},
      down{0x5c1, 4, {0x23}}, clear{0x5c1, 4, {}};
  assert(!s.localInput(normal) && !s.localInput(up));
  emit(normal);
  emit(up);
  s.start(b.t);
  s.observe(b.t, {0x66c, 8, {0x4c, 0x55, 1, 'A', 3, 'F', 'M', '1'}});
  auto audio = b.draw(0);
  assert(audio.find("FM1") != std::string::npos);
  assert(s.audioVisible() && s.localInput(up) && up.buf[0] == 2);
  assert(s.localInput(clear) && s.localInput(down) && down.buf[0] == 3);
  emit(up);
  emit(clear);
  emit(down);
  s.observe(b.t, {0x67d, 3, {0x4c, 0x91, 1}});
  up = {0x5c1, 4, {0x22}};
  assert(!s.localInput(up) && s.localInput(clear));
  s.observe(b.t, {0x67d, 5, {0x4c, 0x90, 0, 100, 0}});
  s.observe(b.t, {0x67d, 7, {0x4c, 0x94, 4, 'M', 'a', 'i', 'n'}});
  b.tx = 0x682;
  auto nav = b.draw(0x10);
  assert(nav.find("Main") != std::string::npos &&
         nav.find("100") != std::string::npos);
  s.observe(b.t, {0x67d, 3, {0x4c, 0x91, 0}});
  s.observe(b.t, {0x67d, 3, {0x4c, 0x91, 1}});
  s.observe(b.t, {0x67d, 6, {0x4c, 0x97, 15, 1, 0, 0}});
  auto cleared = b.draw(0x10);
  assert(cleared.find("Main") == std::string::npos);
  b.t += 121;
  s.drained();
  s.tick(b.t);
  assert(b.transfer().size() > 10);
  s.observe(b.t, {0x67d, 3, {0x4c, 0x91, 0}});
  b.tx = 0x680;
  b.draw(0);
  assert(s.audioVisible());
  b.reply({0, 5, {0x30, 0x23, 0, 0, 0}});
  assert(!s.localInput(up));
  // A hidden page must not expire or activate the steering translation.
  b.t += 65000;
  s.drained();
  s.tick(b.t);
  assert(!s.audioVisible() && s.count == 1 && s.pending[0].frame.buf[0] == 0xa3);
  s.drained();
  b.reply({0, 3, {0x0f, 0x23, 0}});
  b.reply({0, 3, {0x10, 1, 0}});
  assert(s.count == 2 && s.pending[0].frame.buf[0] == 0xb0 &&
         s.pending[1].frame.buf[0] == 0xb1);
  b.transfer(false);
  auto seq = (s.pending[s.count-1].frame.buf[0]+1)&15;
  b.reply({0, 1, {uint8_t(0xb0 | ((seq+1)&15))}});
  b.reply({0, 1, {uint8_t(0x90 | seq)}});
  s.drained();
  b.reply({0, 1, {0xa3}});
  assert(!s.audioVisible() && s.count == 1 && s.pending[0].frame.buf[0] == 0xa1);
  b.reply({0, 4, {0x31, 0x27, 0, 0}});
  assert(s.audioVisible());
  Frame status{0x5c1, 4, {0x22, 4, 0x56, 0x78}};
  assert(s.localInput(status) && status.len == 4 && status.buf[0] == 2 &&
         status.buf[1] == 4 && status.buf[2] == 0x56 && status.buf[3] == 0x78);
  b.reply({0, 3, {0x22, 0x23, 0}});
  b.reply({0, 1, {0xa8}});
  assert(!s.audioVisible() && s.localInput(clear));
  b.t += 1501;
  b.draw(0);
  assert(s.audioVisible());
  b.reply({0, 3, {0x25, 0x23, 0}});
  b.reply({0, 3, {0x37, 1, 0}});
  assert(!s.audioVisible());
  b.draw(0);
  assert(s.audioVisible());
  b.reply({0, 5, {0x30, 0x23, 0, 0, 0}});
  for (int i=0; i<12; ++i)
    b.reply({0, 8, {uint8_t(0x20+i)}});
  b.draw(0);
  assert(s.audioVisible());
  Bench inter;
  inter.s.start(1);
  inter.s.observe(1, {0x66c, 8, {0x80, 8, 0x4c, 0x55, 1, 'A', 5, 'T'}});
  inter.s.observe(1, {0x67d, 8, {0x80, 7, 0x4c, 0x94, 6, 'A', 'B', 'C'}});
  inter.s.observe(1, {0x66c, 5, {0xc0, 'r', 'a', 'c', 'k'}});
  assert(inter.draw(0).find("Track") != std::string::npos);
  for (unsigned id = 0; id <= 0x7ff; id++) {
    if (id == 0x635 || id == 0x5c1)
      continue;
    Frame other{id, 4, {0x22}};
    assert(!inter.s.localInput(other));
  }
  if (!replay) puts("PASS");
}
