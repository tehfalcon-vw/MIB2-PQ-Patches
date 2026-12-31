// Independent host-only VW PQ Red MFD (DDP over TP2.0) cluster simulator.
// Integrates with legacy::Session strictly through its public API.
// Host-only test fixture: no target execution, firmware access, or live CAN bus.
#pragma once

#include "session.hpp"

#include <cstdint>
#include <cstring>
#include <deque>
#include <string>
#include <vector>

namespace cluster_sim {

using legacy::Frame;
using legacy::Session;

enum class ChannelId : uint8_t { Audio = 0, Nav = 1 };

struct TextDraw {
  uint8_t x = 0;
  uint8_t y = 0;
  std::string text;
};

struct RectDraw {
  uint8_t x = 0;
  uint8_t y = 0;
  uint8_t w = 0;
  uint8_t h = 0;
};

struct ClearOp {
  uint8_t x = 0;
  uint8_t y = 0;
  uint8_t w = 0;
  uint8_t h = 0;
};

struct ChannelConfig {
  bool useAckRequiredReplies = false;
  bool fragmentStatusReplies = false;
  bool sendRenderComplete = false;
  bool areaAvailable = true;
  bool injectBackpressureOnNextDraw = false;
  bool dropNextDrawAck = false;
};

struct ChannelState {
  static constexpr uint8_t kFbWidth = 110;
  static constexpr uint8_t kFbHeight = 91;

  uint32_t rxCanId = 0x680; // radio -> cluster
  uint32_t txCanId = 0x681; // cluster -> radio
  uint8_t expectedDeviceId = 0x52;
  uint8_t centralAreaId = 0x00;

  ChannelConfig cfg{};

  bool connected = false;
  bool identified = false;
  bool areaRequested = false;
  bool bound = false;
  bool shown = false;

  uint8_t rxSeq = 0;
  uint8_t txSeq = 0;
  std::deque<uint8_t> expectedRadioAcks;

  std::vector<uint8_t> rxBuf;

  // Decoded screen model
  std::string boundTitle;
  std::vector<TextDraw> texts;
  std::vector<RectDraw> rects;
  std::vector<ClearOp> clears;
  uint8_t fb[kFbHeight][kFbWidth]{};

  // Counters
  uint32_t connects = 0;
  uint32_t disconnects = 0;
  uint32_t keepalivesRx = 0;
  uint32_t acksFromRadio = 0;
  uint32_t badAcksFromRadio = 0;
  uint32_t drawsCommitted = 0;
  uint32_t protocolErrors = 0;

  void clearScreen() {
    texts.clear();
    rects.clear();
    std::memset(fb, 0, sizeof(fb));
  }

  void fillRect(uint8_t x, uint8_t y, uint8_t w, uint8_t h) {
    for (unsigned dy = 0; dy < h; ++dy) {
      unsigned py = static_cast<unsigned>(y) + dy;
      if (py >= kFbHeight)
        break;
      for (unsigned dx = 0; dx < w; ++dx) {
        unsigned px = static_cast<unsigned>(x) + dx;
        if (px >= kFbWidth)
          break;
        fb[py][px] = 1;
      }
    }
  }

  uint32_t litPixels() const {
    uint32_t total = 0;
    for (unsigned y = 0; y < kFbHeight; ++y) {
      for (unsigned x = 0; x < kFbWidth; ++x) {
        total += fb[y][x] != 0 ? 1u : 0u;
      }
    }
    return total;
  }

  uint32_t litPixelsInBox(uint8_t x0, uint8_t y0, uint8_t x1, uint8_t y1) const {
    uint32_t total = 0;
    for (unsigned y = y0; y < y1 && y < kFbHeight; ++y) {
      for (unsigned x = x0; x < x1 && x < kFbWidth; ++x) {
        total += fb[y][x] != 0 ? 1u : 0u;
      }
    }
    return total;
  }

  bool hasText(const std::string &needle) const {
    for (const auto &t : texts) {
      if (t.text == needle)
        return true;
    }
    return false;
  }

  bool hasTextAt(uint8_t x, uint8_t y, const std::string &needle) const {
    for (const auto &t : texts) {
      if (t.x == x && t.y == y && t.text == needle)
        return true;
    }
    return false;
  }
};

class ClusterSim {
public:
  ClusterSim() {
    ch_[0].rxCanId = 0x680;
    ch_[0].txCanId = 0x681;
    ch_[0].expectedDeviceId = 0x52;
    ch_[0].centralAreaId = 0x00;

    ch_[1].rxCanId = 0x682;
    ch_[1].txCanId = 0x683;
    ch_[1].expectedDeviceId = 0x4D;
    ch_[1].centralAreaId = 0x10;
  }

  ChannelState &channel(ChannelId id) {
    return ch_[static_cast<uint8_t>(id)];
  }
  const ChannelState &channel(ChannelId id) const {
    return ch_[static_cast<uint8_t>(id)];
  }

  bool hasOutgoing() const { return !txQueue_.empty(); }
  size_t outgoingCount() const { return txQueue_.size(); }

  Frame popOutgoing() {
    Frame f = txQueue_.front();
    txQueue_.pop_front();
    return f;
  }

  void pushRawReply(const Frame &f) { txQueue_.push_back(f); }

  void sendAreaStatus(ChannelId id, bool available) {
    auto &c = channel(id);
    c.cfg.areaAvailable = available;
    const uint8_t payload[] = {0x23, c.centralAreaId,
                               static_cast<uint8_t>(available ? 0x01 : 0x00),
                               0x00};
    enqueueTpPayload(c, payload, sizeof(payload));
  }

  void sendKeepalive(ChannelId id) {
    auto &c = channel(id);
    txQueue_.push_back(Frame{c.txCanId, 1, {0xA3}});
  }

  void sendDisconnect(ChannelId id) {
    auto &c = channel(id);
    c.connected = false;
    c.rxBuf.clear();
    txQueue_.push_back(Frame{c.txCanId, 1, {0xA8}});
  }

  void receiveFromRadio(const Frame &f) {
    ChannelState *c = nullptr;
    if (f.id == ch_[0].rxCanId)
      c = &ch_[0];
    else if (f.id == ch_[1].rxCanId)
      c = &ch_[1];
    else
      return;

    if (f.len == 0 || f.len > 8) {
      c->protocolErrors++;
      return;
    }

    const uint8_t ctrl = f.buf[0];
    const uint8_t hi = ctrl & 0xF0;
    const uint8_t seq = ctrl & 0x0F;

    if (ctrl == 0xA0) {
      if (!c->rxBuf.empty())
        c->protocolErrors++;
      c->rxBuf.clear();
      c->connected = true;
      c->rxSeq = 0;
      c->txSeq = 0;
      c->expectedRadioAcks.clear();
      c->connects++;
      txQueue_.push_back(
          Frame{c->txCanId, 6, {0xA1, 0x04, 0x59, 0xFF, 0x32, 0xFF}});
      return;
    }

    if (ctrl == 0xA1) {
      // Response to cluster-initiated keepalive (0xA3).
      return;
    }

    if (ctrl == 0xA3) {
      c->keepalivesRx++;
      txQueue_.push_back(Frame{c->txCanId, 1, {0xA1}});
      return;
    }

    if (ctrl == 0xA8) {
      c->connected = false;
      c->rxBuf.clear();
      c->disconnects++;
      return;
    }

    if (hi == 0xB0) {
      if (!c->expectedRadioAcks.empty() && seq == c->expectedRadioAcks.front()) {
        c->acksFromRadio++;
        c->expectedRadioAcks.pop_front();
      } else {
        c->badAcksFromRadio++;
      }
      return;
    }

    if (hi == 0x00 || hi == 0x10 || hi == 0x20 || hi == 0x30) {
      if (!c->connected) {
        c->protocolErrors++;
        return;
      }
      if (f.len < 2 || seq != c->rxSeq) {
        c->protocolErrors++;
        c->rxBuf.clear();
        return;
      }
      c->rxSeq = static_cast<uint8_t>((c->rxSeq + 1) & 0x0F);
      for (uint8_t i = 1; i < f.len; ++i) {
        c->rxBuf.push_back(f.buf[i]);
      }

      const bool ackReq = (hi == 0x00 || hi == 0x10);
      const bool last = (hi == 0x10 || hi == 0x30);

      if (!last) {
        if (ackReq) {
          txQueue_.push_back(
              Frame{c->txCanId, 1, {static_cast<uint8_t>(0xB0 | c->rxSeq)}});
        }
        return;
      }

      const bool isDraw = !c->rxBuf.empty() && c->rxBuf[0] == 0x09;
      if (ackReq) {
        if (isDraw && c->cfg.dropNextDrawAck) {
          c->cfg.dropNextDrawAck = false;
        } else if (isDraw && c->cfg.injectBackpressureOnNextDraw) {
          c->cfg.injectBackpressureOnNextDraw = false;
          // TP2.0 0x9x signals not-ready/backpressure; do NOT ack yet.
          txQueue_.push_back(
              Frame{c->txCanId, 1, {static_cast<uint8_t>(0x90 | c->rxSeq)}});
          c->rxBuf.clear();
          return;
        } else {
          txQueue_.push_back(
              Frame{c->txCanId, 1, {static_cast<uint8_t>(0xB0 | c->rxSeq)}});
        }
      }

      handleDdpCommand(*c, c->rxBuf);
      c->rxBuf.clear();
      return;
    }

    c->protocolErrors++;
  }

private:
  ChannelState ch_[2]{};
  std::deque<Frame> txQueue_;

  void enqueueTpPayload(ChannelState &c, const uint8_t *data, size_t len) {
    const size_t maxChunk = c.cfg.fragmentStatusReplies && len > 2 ? 2 : 7;
    size_t pos = 0;
    while (pos < len) {
      const size_t remain = len - pos;
      const size_t chunk = remain > maxChunk ? maxChunk : remain;
      const bool last = (pos + chunk) >= len;
      uint8_t hi = 0;
      if (c.cfg.useAckRequiredReplies) {
        hi = last ? 0x10 : 0x00;
      } else {
        hi = last ? 0x30 : 0x20;
      }
      Frame f{c.txCanId, static_cast<uint8_t>(chunk + 1), {}};
      f.buf[0] = static_cast<uint8_t>(hi | (c.txSeq & 0x0F));
      std::memcpy(f.buf + 1, data + pos, chunk);
      c.txSeq = static_cast<uint8_t>((c.txSeq + 1) & 0x0F);
      if (c.cfg.useAckRequiredReplies) {
        c.expectedRadioAcks.push_back(c.txSeq);
      }
      txQueue_.push_back(f);
      pos += chunk;
    }
  }

  void handleDdpCommand(ChannelState &c, const std::vector<uint8_t> &p) {
    if (p.empty()) {
      c.protocolErrors++;
      return;
    }

    switch (p[0]) {
    case 0x00: { // Identify
      if (p.size() < 4 || p[1] != c.expectedDeviceId) {
        c.protocolErrors++;
        return;
      }
      c.identified = true;
      const uint8_t params[] = {0x20, 0x01, 0x6E, 0x5B};
      enqueueTpPayload(c, params, sizeof(params));
      return;
    }
    case 0x01: { // Central area request
      if (p.size() < 2 || p[1] != 0x12) {
        c.protocolErrors++;
        return;
      }
      c.areaRequested = true;
      const uint8_t params[] = {0x21, 0x12, c.centralAreaId};
      enqueueTpPayload(c, params, sizeof(params));
      return;
    }
    case 0x02: { // Bind area
      if (p.size() < 5 || p[1] != 0x70 || p[2] != c.expectedDeviceId ||
          p[3] != 0x12) {
        c.protocolErrors++;
        return;
      }
      c.bound = true;
      c.boundTitle.assign(reinterpret_cast<const char *>(p.data() + 4),
                          p.size() - 4);
      const uint8_t status[] = {0x23, c.centralAreaId, 0x01, 0x00};
      enqueueTpPayload(c, status, sizeof(status));
      return;
    }
    case 0x0C: { // Show central area
      if (p.size() < 2 || p[1] != c.centralAreaId) {
        c.protocolErrors++;
        return;
      }
      c.shown = true;
      const uint8_t status[] = {
          0x23, c.centralAreaId,
          static_cast<uint8_t>(c.cfg.areaAvailable ? 0x01 : 0x00), 0x00};
      enqueueTpPayload(c, status, sizeof(status));
      return;
    }
    case 0x09: { // Draw operations terminated by 0x08
      if (p.size() < 3 || p[1] != c.centralAreaId) {
        c.protocolErrors++;
        return;
      }
      if (!parseDrawOps(c, p)) {
        c.protocolErrors++;
        return;
      }
      c.drawsCommitted++;
      if (c.cfg.sendRenderComplete) {
        const uint8_t done[] = {0x27, c.centralAreaId, 0x00};
        enqueueTpPayload(c, done, sizeof(done));
      }
      return;
    }
    default:
      c.protocolErrors++;
      return;
    }
  }

  static bool parseDrawOps(ChannelState &c, const std::vector<uint8_t> &p) {
    size_t pos = 2;
    bool committed = false;
    while (pos < p.size()) {
      const uint8_t op = p[pos];
      if (op == 0x08) {
        committed = (pos + 1 == p.size());
        break;
      }
      if (op == 0x60) {
        if (pos + 11 > p.size() || p[pos + 1] != 0x09)
          return false;
        const uint8_t sub = p[pos + 2];
        const uint8_t x = p[pos + 3];
        const uint8_t y = p[pos + 5];
        const uint8_t w = p[pos + 7];
        const uint8_t h = p[pos + 9];
        if (p[pos + 4] != 0 || p[pos + 6] != 0 || p[pos + 8] != 0 ||
            p[pos + 10] != 0)
          return false;
        if (sub == 0x00) {
          c.clearScreen();
          c.clears.push_back(ClearOp{x, y, w, h});
        } else if (sub == 0x02) {
          c.rects.push_back(RectDraw{x, y, w, h});
          c.fillRect(x, y, w, h);
        } else {
          return false;
        }
        pos += 11;
        continue;
      }
      if (op == 0x61) {
        if (pos + 8 > p.size())
          return false;
        const uint8_t fieldLen = p[pos + 1];
        if (fieldLen < 6 || p[pos + 2] != 0 || p[pos + 3] != 0 ||
            p[pos + 5] != 0 || p[pos + 7] != 0)
          return false;
        const uint8_t textLen = static_cast<uint8_t>(fieldLen - 6);
        if (pos + 8 + textLen > p.size())
          return false;
        const uint8_t x = p[pos + 4];
        const uint8_t y = p[pos + 6];
        std::string txt(reinterpret_cast<const char *>(p.data() + pos + 8),
                        textLen);
        c.texts.push_back(TextDraw{x, y, txt});
        pos += 8 + textLen;
        continue;
      }
      return false;
    }
    return committed;
  }
};

// Closed-loop host harness connecting legacy::Session (public API only)
// and ClusterSim over monotonic simulated time.
struct Harness {
  Session session;
  ClusterSim sim;
  uint32_t now = 1;

  void start(uint32_t t0 = 1) {
    now = t0;
    session.start(now);
  }

  void feedRadio(const Frame &f) { session.observe(now, f); }

  void pumpPending() {
    if (session.count == 0)
      return;
    const uint32_t batchStart = now;
    uint32_t lastAfter = 0;
    for (unsigned i = 0; i < session.count; ++i) {
      const auto &out = session.pending[i];
      if (out.afterMs > lastAfter)
        lastAfter = out.afterMs;
      sim.receiveFromRadio(out.frame);
    }
    session.drained();
    now = batchStart + lastAfter;
  }

  void deliverClusterReplies(uint32_t spacingMs = 2) {
    while (sim.hasOutgoing()) {
      Frame reply = sim.popOutgoing();
      now += spacingMs;
      session.observe(now, reply);
      // Session may enqueue immediate responses (e.g. 0xBx ACK or 0xA1).
      pumpPending();
    }
  }

  void step(uint32_t dtMs) {
    now += dtMs;
    session.tick(now);
    pumpPending();
    deliverClusterReplies();
  }

  template <typename Pred>
  bool advanceUntil(uint32_t maxMs, uint32_t stepMs, Pred &&pred) {
    const uint32_t limit = now + maxMs;
    while (now <= limit) {
      if (pred(*this))
        return true;
      step(stepMs);
    }
    return pred(*this);
  }
};

} // namespace cluster_sim
