// Host-only DDP cluster simulator & screen content regression tests.
// Integrates with legacy::Session strictly via its public API.
#include "cluster_sim.hpp"

#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace cluster_sim;

namespace {

// Helper to build a BAP 0x66C/0x67D single-frame or multi-frame sequence.
std::vector<Frame> makeBap(uint32_t canId, uint8_t opcode, uint8_t node,
                           uint8_t port, const std::vector<uint8_t> &payload,
                           uint8_t channel = 0) {
  std::vector<Frame> frames;
  const uint16_t hdr =
      static_cast<uint16_t>(((opcode & 0x07u) << 12) | ((node & 0x3Fu) << 6) |
                            (port & 0x3Fu));
  if (payload.size() <= 6) {
    Frame f{canId, static_cast<uint8_t>(2 + payload.size()), {}};
    f.buf[0] = static_cast<uint8_t>(hdr >> 8);
    f.buf[1] = static_cast<uint8_t>(hdr & 0xFF);
    if (!payload.empty())
      std::memcpy(f.buf + 2, payload.data(), payload.size());
    frames.push_back(f);
    return frames;
  }

  // Multi-frame start: 0x80 | (ch << 4) | (len >> 8), len & 0xFF, hdrHi, hdrLo, data[0..3]
  const uint16_t total = static_cast<uint16_t>(payload.size());
  Frame start{canId, 0, {}};
  start.buf[0] = static_cast<uint8_t>(0x80u | ((channel & 3u) << 4) |
                                      ((total >> 8) & 0x0Fu));
  start.buf[1] = static_cast<uint8_t>(total & 0xFFu);
  start.buf[2] = static_cast<uint8_t>(hdr >> 8);
  start.buf[3] = static_cast<uint8_t>(hdr & 0xFF);
  const size_t firstChunk = total < 4 ? total : 4;
  std::memcpy(start.buf + 4, payload.data(), firstChunk);
  start.len = static_cast<uint8_t>(4 + firstChunk);
  frames.push_back(start);

  size_t pos = firstChunk;
  uint8_t seq = 0;
  while (pos < total) {
    const size_t chunk = (total - pos) > 7 ? 7 : (total - pos);
    Frame cont{canId, static_cast<uint8_t>(1 + chunk), {}};
    cont.buf[0] = static_cast<uint8_t>(0xC0u | ((channel & 3u) << 4) |
                                       (seq & 0x0Fu));
    std::memcpy(cont.buf + 1, payload.data() + pos, chunk);
    frames.push_back(cont);
    pos += chunk;
    seq = static_cast<uint8_t>((seq + 1) & 0x0F);
  }
  return frames;
}

void feedAll(Harness &h, const std::vector<Frame> &frames) {
  for (const auto &f : frames)
    h.feedRadio(f);
}

std::vector<uint8_t> port21Payload(const std::string &first,
                                   const std::string &second = "",
                                   const std::string &third = "") {
  std::vector<uint8_t> out;
  out.push_back(static_cast<uint8_t>(first.size()));
  out.insert(out.end(), first.begin(), first.end());
  if (!second.empty() || !third.empty()) {
    out.push_back(static_cast<uint8_t>(second.size()));
    out.insert(out.end(), second.begin(), second.end());
    if (!third.empty()) {
      out.push_back(static_cast<uint8_t>(third.size()));
      out.insert(out.end(), third.begin(), third.end());
    }
  }
  return out;
}

void testAudioScreenAndDynamicRedraw() {
  Harness h;
  h.start(100);
  // Default waiting text before any BAP arrives.
  assert(h.advanceUntil(8000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  const auto &aud = h.sim.channel(ChannelId::Audio);
  assert(!h.session.overflow);
  assert(aud.protocolErrors == 0);
  assert(aud.boundTitle == "Audio");
  assert(aud.drawsCommitted == 1);
  assert(aud.clears.size() == 1);
  assert(aud.hasTextAt(0x03, 0x18, "AUDIO"));
  assert(aud.hasTextAt(0x03, 0x34, "Waiting radio"));

  // Advance past the 60 s cold-start window so dynamic redraws run immediately.
  h.now += 61000;
  h.step(20);

  // FM station + frequency via BAP 0x66C port 21 (node 49, opcode 4).
  feedAll(h, makeBap(0x66C, 4, 49, 21, port21Payload("99.7 MHz", "KROQ FM")));
  assert(h.advanceUntil(3000, 20, [](const Harness &x) {
    return x.sim.channel(ChannelId::Audio).drawsCommitted >= 2 &&
           x.session.audioVisible();
  }));
  assert(aud.protocolErrors == 0);
  assert(aud.hasTextAt(0x03, 0x18, "KROQ FM"));
  assert(aud.hasTextAt(0x03, 0x34, "99.7 MHz"));

  // Multi-frame media track & artist via BAP 0x66C port 21.
  feedAll(h, makeBap(0x66C, 4, 49, 21,
                     port21Payload("Artist Name", "Long Track Title")));
  assert(h.advanceUntil(3000, 20, [](const Harness &x) {
    return x.sim.channel(ChannelId::Audio).drawsCommitted >= 3 &&
           x.session.audioVisible();
  }));
  assert(aud.hasTextAt(0x03, 0x18, "Long Track Title"));
  assert(aud.hasTextAt(0x03, 0x34, "Artist Name"));

  // Source-only label clears line 2.
  feedAll(h, makeBap(0x66C, 4, 49, 21, port21Payload("Apple CarPlay")));
  assert(h.advanceUntil(3000, 20, [](const Harness &x) {
    return x.sim.channel(ChannelId::Audio).drawsCommitted >= 4 &&
           x.session.audioVisible();
  }));
  assert(aud.hasTextAt(0x03, 0x18, "Apple CarPlay"));
  assert(aud.hasTextAt(0x03, 0x34, ""));

  // Steering seek rewrite works only when Audio is visible, and clear releases
  // even if the page hides before the button is released.
  Frame up{0x5C1, 4, {0x22, 0, 0, 0}};
  assert(h.session.localInput(up) && up.buf[0] == 0x02);
  h.sim.sendAreaStatus(ChannelId::Audio, false);
  h.deliverClusterReplies();
  assert(!h.session.audioVisible());
  Frame clear{0x5C1, 4, {0x00, 0, 0, 0}};
  assert(h.session.localInput(clear));
  Frame down{0x5C1, 4, {0x23, 0, 0, 0}};
  assert(!h.session.localInput(down));
}

void testNavTextAndAllArrowShapes() {
  Harness h;
  h.sim.channel(ChannelId::Nav).cfg.sendRenderComplete = true;
  h.start(100);
  assert(h.advanceUntil(8000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));

  // Advance past the 60 s cold-start window so arrow transitions draw promptly.
  h.now += 61000;
  h.step(20);

  // Activate navigation route (port 17 = 1), distance 500 ft (port 16),
  // next street "Oak Ave" (port 20), and maneuver Straight (0x0D, 0x00).
  feedAll(h, makeBap(0x67D, 4, 50, 17, {0x01}));
  feedAll(h, makeBap(0x67D, 4, 50, 16, {0x01, 0xF4, 0x00})); // 500 ft
  const std::string street = "Oak Ave";
  std::vector<uint8_t> stPayload{static_cast<uint8_t>(street.size())};
  stPayload.insert(stPayload.end(), street.begin(), street.end());
  feedAll(h, makeBap(0x67D, 4, 50, 20, stPayload));
  feedAll(h, makeBap(0x67D, 4, 50, 23, {0x0D, 0x00, 0x00, 0x00})); // Straight

  assert(h.advanceUntil(8000, 20, [](Harness &x) {
    return x.session.navVisible();
  }));
  const auto &nav = h.sim.channel(ChannelId::Nav);
  assert(!h.session.overflow);
  assert(!h.session.audioVisible());
  assert(nav.protocolErrors == 0);
  assert(nav.boundTitle == "Nav");
  // Text clear + graphic draw = 2 committed draws; arrow temporarily replaces both text lines.
  assert(nav.drawsCommitted >= 2);
  assert(nav.texts.empty());
  assert(nav.rects.size() == 3); // Straight arrow has 3 rectangles
  assert(nav.litPixels() > 0);
  const uint32_t straightCenter = nav.litPixelsInBox(13, 10, 28, 46);
  assert(straightCenter == nav.litPixels());

  struct ArrowCase {
    uint8_t mainEl;
    uint8_t dir;
    uint16_t dist;
    const char *distText;
    size_t expectedRects;
    uint8_t probeX0, probeY0, probeX1, probeY1;
  };
  const ArrowCase cases[] = {
      // Left arrow: tip extends to x=3..14
      {0x0D, 0x40, 0, "NOW", 5, 3, 18, 14, 31},
      // Right arrow: tip extends to x=29..40
      {0x0F, 0xC0, 2640, "0.5 mi", 5, 29, 18, 40, 31},
      // U-turn left: left downward tip around x=8..21, y=24..33
      {0x19, 0x40, 5280, "1.0 mi", 5, 8, 24, 21, 33},
      // U-turn right: right downward tip around x=22..35, y=24..33
      {0x19, 0xC0, 150, "150 ft", 5, 22, 24, 35, 33},
  };

  for (const auto &tc : cases) {
    const uint32_t before = nav.drawsCommitted;
    feedAll(h, makeBap(0x67D, 4, 50, 16,
                       {static_cast<uint8_t>(tc.dist >> 8),
                        static_cast<uint8_t>(tc.dist & 0xFF), 0x00}));
    feedAll(h, makeBap(0x67D, 4, 50, 23, {tc.mainEl, tc.dir, 0x00, 0x00}));
    assert(h.advanceUntil(4000, 20, [&](Harness &x) {
      return x.sim.channel(ChannelId::Nav).drawsCommitted >= before + 2 &&
             x.session.navVisible();
    }));
    assert(nav.protocolErrors == 0);
    assert(nav.texts.empty());
    assert(nav.rects.size() == tc.expectedRects);
    assert(nav.litPixelsInBox(tc.probeX0, tc.probeY0, tc.probeX1, tc.probeY1) >
           0);
  }

  // Arrived (mainElement = 0x03) -> NavArrowShape::None: text moves to x=0x03,
  // no rectangles drawn.
  const uint32_t beforeArrived = nav.drawsCommitted;
  feedAll(h, makeBap(0x67D, 4, 50, 16, {0x00, 0x00, 0x00}));
  feedAll(h, makeBap(0x67D, 4, 50, 23, {0x03, 0x00, 0x00, 0x00}));
  assert(h.advanceUntil(4000, 20, [&](Harness &x) {
    return x.sim.channel(ChannelId::Nav).drawsCommitted >= beforeArrived + 1 &&
           x.session.navVisible();
  }));
  assert(nav.drawsCommitted == beforeArrived + 1);
  assert(nav.hasTextAt(0x03, 0x18, "Oak Ave"));
  assert(nav.hasTextAt(0x03, 0x34, "NOW"));
  assert(nav.rects.empty());
  assert(nav.litPixels() == 0);

  // End route (port 17 = 0) -> returns to Audio cleanly.
  feedAll(h, makeBap(0x67D, 4, 50, 17, {0x00}));
  assert(h.advanceUntil(8000, 20, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  assert(!h.session.navVisible());
  assert(h.sim.channel(ChannelId::Audio).protocolErrors == 0);
}

void testBidirectionalAckFragmentedAndKeepalive() {
  Harness h;
  auto &cfg = h.sim.channel(ChannelId::Audio).cfg;
  cfg.useAckRequiredReplies = true;
  cfg.fragmentStatusReplies = true;
  cfg.sendRenderComplete = true;

  h.start(100);
  assert(h.advanceUntil(8000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));

  const auto &aud = h.sim.channel(ChannelId::Audio);
  assert(!h.session.overflow);
  assert(aud.protocolErrors == 0);
  assert(aud.badAcksFromRadio == 0);
  // Cluster sent multi-frame ACK-required replies; radio must have ACKed all.
  assert(aud.acksFromRadio >= 6);
  assert(aud.expectedRadioAcks.empty());

  // Keepalive in Ready: radio sends 0xA3 after >1000 ms, cluster replies 0xA1.
  const uint32_t kaBefore = aud.keepalivesRx;
  h.step(1200);
  assert(aud.keepalivesRx > kaBefore);
  assert(h.session.audioVisible());

  // Cluster-initiated 0xA3 keepalive -> radio replies 0xA1 without losing Ready.
  h.sim.sendKeepalive(ChannelId::Audio);
  h.deliverClusterReplies();
  assert(h.session.audioVisible());
  assert(aud.protocolErrors == 0);

  // Hide page AFTER >60 s (past DDP_SESSION_STUCK_TIMEOUT_MS): must stay alive
  // with keepalives, NOT suspend, and recover immediately on area available.
  h.now += 65000;
  h.sim.sendAreaStatus(ChannelId::Audio, false);
  h.deliverClusterReplies();
  assert(!h.session.audioVisible());
  const uint32_t kaHidden = aud.keepalivesRx;
  h.step(1100);
  h.step(1100);
  assert(aud.keepalivesRx > kaHidden);

  // Return to Audio page -> immediate draw without 5 s cold-start delay.
  const uint32_t tReturn = h.now;
  h.sim.sendAreaStatus(ChannelId::Audio, true);
  h.deliverClusterReplies();
  assert(h.advanceUntil(500, 10, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  assert(h.now - tReturn < 500);
  assert(aud.protocolErrors == 0);
  assert(aud.badAcksFromRadio == 0);
}

void testBackpressureDisconnectAndTimeoutRecovery() {
  Harness h;
  auto &cfg = h.sim.channel(ChannelId::Audio).cfg;
  cfg.injectBackpressureOnNextDraw = true;
  h.start(100);

  // First draw hits 0x9x backpressure: session must NOT complete prematurely,
  // must time out, reconnect, and succeed on the next attempt.
  assert(h.advanceUntil(15000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  const auto &aud = h.sim.channel(ChannelId::Audio);
  assert(aud.connects >= 2);
  assert(aud.drawsCommitted >= 1);
  assert(aud.protocolErrors == 0);

  // Cluster sends 0xA8 disconnect in Ready -> audioVisible drops, then recovers.
  const uint32_t connectsBefore = aud.connects;
  h.sim.sendDisconnect(ChannelId::Audio);
  h.deliverClusterReplies();
  assert(!h.session.audioVisible());
  assert(h.advanceUntil(10000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  assert(aud.connects > connectsBefore);
  assert(aud.protocolErrors == 0);
}

void testMalformedAndAdversarialInputs() {
  Harness h;
  h.start(100);
  assert(h.advanceUntil(8000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  assert(!h.session.overflow);

  // 1. Zero-length, >8-byte length, and unrelated CAN IDs: ignored safely.
  h.feedRadio(Frame{0x681, 0, {}});
  h.feedRadio(Frame{0x681, 9, {0x30, 0x23, 0x00, 0x00, 0x00}});
  h.feedRadio(Frame{0x123, 8, {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF}});
  assert(h.session.audioVisible());

  // 2. Wrong-channel DDP reply (0x683 while Audio active): ignored.
  h.feedRadio(Frame{0x683, 1, {0xA8}});
  h.feedRadio(Frame{0x683, 5, {0x30, 0x23, 0x00, 0x00, 0x00}});
  assert(h.session.audioVisible());

  // 3. Invalid 0x23 area ID (0x10 on Audio) and invalid availability byte (2): ignored.
  h.feedRadio(Frame{0x681, 5, {0x30, 0x23, 0x10, 0x00, 0x00}});
  h.feedRadio(Frame{0x681, 5, {0x31, 0x23, 0x00, 0x02, 0x00}});
  assert(h.session.audioVisible());

  // 4. Truncated/oversized BAP multi-frame & stray continuation: ignored safely.
  h.feedRadio(Frame{0x66C, 1, {0x4C}});
  h.feedRadio(Frame{0x66C, 3, {0x80, 0x05, 0x4C}}); // start len < 4
  h.feedRadio(Frame{0x66C, 8, {0x80, 0x60, 0x4C, 0x55, 1, 2, 3, 4}}); // >72 bytes
  h.feedRadio(Frame{0x66C, 5, {0xC0, 'X', 'Y', 'Z', '!'}}); // stray continuation
  assert(h.session.audioVisible());

  // 5. Malformed dimming 0x635 (wrong DLC) and out-of-range localInput frames.
  Frame badDim{0x635, 2, {0x00, 0x00}};
  assert(!h.session.localInput(badDim));
  Frame zeroLen{0x5C1, 0, {}};
  assert(!h.session.localInput(zeroLen));
  Frame overLen{0x5C1, 9, {0x22}};
  assert(!h.session.localInput(overLen));

  // 6. Out-of-sequence multi-frame cluster TP fragment forces clean reconnect.
  const uint32_t connectsBefore = h.sim.channel(ChannelId::Audio).connects;
  h.feedRadio(Frame{0x681, 4, {0x20, 0x23, 0x00, 0x01}}); // seq 0, not last
  h.feedRadio(Frame{0x681, 3, {0x35, 0x00, 0x00}});       // wrong seq 5!
  assert(!h.session.audioVisible());
  assert(h.advanceUntil(10000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  assert(h.sim.channel(ChannelId::Audio).connects > connectsBefore);

  // 7. Oversized (>80 byte) cluster TP payload triggers clean reconnect.
  const uint32_t connectsBeforeBig = h.sim.channel(ChannelId::Audio).connects;
  for (uint8_t i = 0; i < 12; ++i) { // 12 * 7 = 84 > 80
    h.feedRadio(Frame{0x681, 8, {static_cast<uint8_t>(0x20 | (i & 0x0F)),
                                 0x20, 1, 2, 3, 4, 5, 6}});
  }
  assert(!h.session.audioVisible());
  assert(h.advanceUntil(10000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  assert(h.sim.channel(ChannelId::Audio).connects > connectsBeforeBig);

  // 8. Unsolicited 0x23 / 0x27 during WaitDisplayParams is ignored.
  Harness h2;
  h2.start(100);
  // Step until SendConnect -> WaitConnect -> SendIdentify -> WaitDisplayParams.
  h2.step(10); // SendConnect -> 0xA0 -> 0xA1 -> SendIdentify
  // Intercept before params reply by sending unsolicited 0x23 on 0x681.
  h2.feedRadio(Frame{0x681, 5, {0x30, 0x23, 0x00, 0x01, 0x00}});
  h2.feedRadio(Frame{0x681, 4, {0x31, 0x27, 0x00, 0x00}});
  assert(h2.advanceUntil(8000, 50, [](const Harness &x) {
    return x.session.audioVisible();
  }));
  assert(!h2.session.overflow);
  assert(h2.sim.channel(ChannelId::Audio).protocolErrors == 0);
}

// ---------------------------------------------------------------------------
// 6. CarPlay & Android Auto PQ Patches BAP -> DDP integration
// ---------------------------------------------------------------------------
void testCarPlayAndAndroidAutoBapToDdp() {
  Harness h;
  h.start(100);
  const auto &aud = h.sim.channel(ChannelId::Audio);
  const auto &nav = h.sim.channel(ChannelId::Nav);

  // 1. Wait for Audio channel ready.
  assert(h.advanceUntil(8000, 20, [&](const Harness &) {
    return aud.drawsCommitted >= 1 && aud.protocolErrors == 0;
  }));

  // 2. CarPlay CurrentStationInfo (LSG 49 fct 21): Title + Artist.
  const uint8_t cpAudio[] = {
      12, 'B', 'o', 'h', 'e', 'm', 'i', 'a', 'n', ' ', 'R', 'h', 'a',
      5,  'Q', 'u', 'e', 'e', 'n',
  };
  assert(h.session.observeProperty(h.now, 49, 21, cpAudio, sizeof(cpAudio)));
  uint32_t prevAud = aud.drawsCommitted;
  assert(h.advanceUntil(7000, 20, [&](const Harness &) {
    return aud.drawsCommitted > prevAud;
  }));
  assert(aud.hasText("Queen") && aud.hasText("Bohemian Rha"));

  // 3. Android Auto CurrentStationInfo (LSG 49 fct 21): Title + Artist.
  const uint8_t aaAudio[] = {
      10, 'S', 't', 'a', 'i', 'r', 'w', 'a', 'y', ' ', 'T',
      12, 'L', 'e', 'd', ' ', 'Z', 'e', 'p', 'p', 'e', 'l', 'i', 'n',
  };
  assert(h.session.observeProperty(h.now, 49, 21, aaAudio, sizeof(aaAudio)));
  prevAud = aud.drawsCommitted;
  assert(h.advanceUntil(7000, 20, [&](const Harness &) {
    return aud.drawsCommitted > prevAud;
  }));
  assert(aud.hasText("Led Zeppelin") && aud.hasText("Stairway T"));

  // 4. CarPlay / Android Auto Nav via PQ BAP:
  //    - fct 17 RouteGuidanceStatus (1 = active)
  //    - fct 18 DistanceToNextManeuver (7-byte PQ format: 500 ft, unit=3)
  //    - fct 20 TurnToInfo ("Oak Ave")
  //    - fct 23 ManeuverDescriptor with 4-byte BAP StatusArray header + Turn Left (0x0D, 0x40)
  const uint8_t rgOn[] = {0x01};
  const uint8_t dist500ft[] = {0xF4, 0x01, 0x00, 0x00, 0x03, 0x00, 0x00};
  const uint8_t streetOak[] = {7, 'O', 'a', 'k', ' ', 'A', 'v', 'e'};
  const uint8_t manArrayLeft[] = {0x00, 0x00, 0x00, 0x01, 0x0D, 0x40, 0x00, 0x00};
  assert(h.session.observeProperty(h.now, 50, 17, rgOn, sizeof(rgOn)));
  assert(h.session.observeProperty(h.now, 50, 18, dist500ft, sizeof(dist500ft)));
  assert(h.session.observeProperty(h.now, 50, 20, streetOak, sizeof(streetOak)));
  assert(h.session.observeProperty(h.now, 50, 23, manArrayLeft, sizeof(manArrayLeft)));

  assert(h.advanceUntil(10000, 20, [&](const Harness &) {
    return nav.drawsCommitted >= 2 && nav.texts.empty() &&
           nav.litPixelsInBox(0, 0, 44, 91) > 10;
  }));

  // 5. MFD Up/Down steering seek works on the Nav page too (0x22->0x02, 0x23->0x03).
  assert(h.session.navVisible());
  Frame navUp{0x5C1, 4, {0x22, 0, 0, 0}};
  assert(h.session.localInput(navUp) && navUp.buf[0] == 0x02);
  Frame navClear{0x5C1, 4, {0x00, 0, 0, 0}};
  assert(h.session.localInput(navClear));
  Frame navDown{0x5C1, 4, {0x23, 0, 0, 0}};
  assert(h.session.localInput(navDown) && navDown.buf[0] == 0x03);
  assert(h.session.localInput(navClear));

  // 6. Clear arrow (mainElement=0x00) and update distance in miles (1.5 mi) ->
  //    2-line condensed Nav layout shows Street on line 1, Distance on line 2.
  const uint8_t noArrow[] = {0x00, 0x00, 0x00, 0x00};
  assert(h.session.observeProperty(h.now, 50, 23, noArrow, sizeof(noArrow)));
  const uint8_t dist15mi[] = {0x0F, 0x00, 0x00, 0x00, 0x04, 0x00, 0x00};
  assert(h.session.observeProperty(h.now, 50, 18, dist15mi, sizeof(dist15mi)));
  uint32_t prevNav = nav.drawsCommitted;
  assert(h.advanceUntil(7000, 20, [&](const Harness &) {
    return nav.drawsCommitted > prevNav;
  }));
  assert(nav.hasTextAt(0x03, 0x18, "Oak Ave"));
  assert(nav.hasTextAt(0x03, 0x34, "1.5 mi"));

  // 6. Guidance ends (fct 17 = 0) -> returns cleanly to Audio page with Android Auto track.
  const uint8_t rgOff[] = {0x00};
  assert(h.session.observeProperty(h.now, 50, 17, rgOff, sizeof(rgOff)));
  prevAud = aud.drawsCommitted;
  assert(h.advanceUntil(10000, 20, [&](const Harness &) {
    return aud.drawsCommitted > prevAud;
  }));
  assert(h.session.audioVisible() && aud.hasText("Led Zeppelin"));
  assert(aud.protocolErrors == 0 && nav.protocolErrors == 0);
}

} // namespace

int main() {
  testAudioScreenAndDynamicRedraw();
  testNavTextAndAllArrowShapes();
  testBidirectionalAckFragmentedAndKeepalive();
  testBackpressureDisconnectAndTimeoutRecovery();
  testMalformedAndAdversarialInputs();
  testCarPlayAndAndroidAutoBapToDdp();
  std::puts("PASS cluster_sim_test (6 suites)");
  return 0;
}
