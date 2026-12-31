// Disposable board peer for dcan_probe.py --m30-bridge.
// Connects M30's real DCAN TX/RX (via m30_hook.bin + M30BridgeShm) to ClusterSim.
// In --hmi mode (BRIDGE_CONSOLE_PATH set), streams live J9 BAP properties from console.txt.
#include "cluster_sim.hpp"
#include "m30_bridge.hpp"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

extern "C" void bridge_patch_m30(uint32_t addr, const void *data, unsigned len);

namespace {

bool installed = false;
bool session_started = false;
bool hmi_mode = false;
bool dimmer_sent = false;
bool mfl_sent = false;
bool nav_fed = false;
bool reported = false;
unsigned pending_rx = 0;
unsigned next_offer_round = 0;
unsigned last_tick_round = 0;
unsigned last_poll_round = 0;
unsigned batch_round = 0;
unsigned batch_idx = 0;
unsigned hmi_audio_updates = 0;
unsigned hmi_drawn_stations = 0;
unsigned last_aud_draws = 0;
std::streamoff console_off = 0;
std::string console_path;
std::string console_buf;

legacy::Frame rx_queue[64];
unsigned rx_q_head = 0, rx_q_tail = 0;
legacy::Frame cur_rx{};

legacy::Session session;
cluster_sim::ClusterSim cluster;
m30_bridge::Shm *shm = nullptr;
uint8_t *phys_base = nullptr;

void push_dcan_rx(const legacy::Frame &f) {
  if ((rx_q_tail - rx_q_head) < 64) {
    rx_queue[rx_q_tail++ & 63] = f;
  }
}

void install_hook(uint8_t *physical) {
  const char *bin_path = getenv("BRIDGE_HOOK_BIN");
#ifdef BRIDGE_HOOK_BIN_DEFAULT
  if (!bin_path || !*bin_path) bin_path = BRIDGE_HOOK_BIN_DEFAULT;
#endif
  if (!bin_path || !*bin_path) {
    fprintf(stderr, "BRIDGE ERROR: BRIDGE_HOOK_BIN not set\n");
    std::abort();
  }
  const char *cdir = getenv("BRIDGE_CONSOLE_DIR");
#ifdef BRIDGE_CONSOLE_DIR_DEFAULT
  if (!cdir || !*cdir) cdir = BRIDGE_CONSOLE_DIR_DEFAULT;
#endif
  if (cdir && *cdir) {
    console_path = cdir;
    hmi_mode = true;
  }
  std::ifstream ifs(bin_path, std::ios::binary);
  std::vector<uint8_t> code((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
  if (code.empty() || code.size() > 4096) {
    fprintf(stderr, "BRIDGE ERROR: bad hook binary size=%zu\n", code.size());
    std::abort();
  }
  if (!m30_bridge::verifyOriginalSites(physical)) {
    fprintf(stderr, "BRIDGE ERROR: P0478T M30 hook site mismatch\n");
    std::abort();
  }
  memcpy(physical + m30_bridge::CODE_ADDR, code.data(), code.size());
  shm = reinterpret_cast<m30_bridge::Shm *>(physical + m30_bridge::SHM_ADDR);
  m30_bridge::initShm(shm);
  for (const auto &s : m30_bridge::P0478T_NAV_SITES) {
    uint32_t bl = m30_bridge::encodeThumbBl(s.addr, s.hook_target);
    bridge_patch_m30(s.addr, &bl, 4);
  }
  shm->active = 1;
  installed = true;
  fprintf(stderr, "BRIDGE INSTALLED code=%zu bytes mode=%s\n", code.size(), hmi_mode ? "hmi" : "services");
}

void poll_hmi_console(unsigned round) {
  if (!hmi_mode || console_path.empty()) return;
  namespace fs = std::filesystem;
  if (!fs::is_regular_file(console_path)) {
    std::error_code ec;
    for (const auto &entry : fs::directory_iterator(console_path, ec)) {
      if (entry.is_directory(ec)) {
        auto cand = entry.path() / "console.txt";
        if (fs::is_regular_file(cand, ec)) {
          console_path = cand.string();
          fprintf(stderr, "BRIDGE HMI console attached\n");
          break;
        }
      }
    }
    if (!fs::is_regular_file(console_path, ec)) return;
  }
  std::ifstream ifs(console_path, std::ios::binary);
  if (!ifs.is_open()) return;
  ifs.seekg(console_off, std::ios::beg);
  char chunk[4096];
  while (ifs.read(chunk, sizeof(chunk)) || ifs.gcount() > 0) {
    auto n = ifs.gcount();
    console_buf.append(chunk, static_cast<size_t>(n));
    console_off += n;
  }
  const std::string prefix = "LAB-BAP call requestByteSequence 49 21 7 bytes=";
  size_t nl = 0;
  while ((nl = console_buf.find('\n')) != std::string::npos) {
    std::string line = console_buf.substr(0, nl);
    console_buf.erase(0, nl + 1);
    if (!line.empty() && line.back() == '\r') line.pop_back();
    auto at = line.find(prefix);
    if (at == std::string::npos) continue;
    std::istringstream fields(line.substr(at + prefix.size()));
    unsigned size = 0;
    std::string hex;
    if (!(fields >> size >> hex) || !size || size > 72 || hex.size() != 4 + 2 * size ||
        hex.compare(0, 4, "hex=") != 0)
      continue;
    uint8_t data[72];
    bool ok = true;
    for (unsigned i = 0; i < size; i++) {
      auto hi = hex[4 + i * 2], lo = hex[5 + i * 2];
      auto hexval = [](char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return 10 + (c - 'a');
        if (c >= 'A' && c <= 'F') return 10 + (c - 'A');
        return -1;
      };
      int a = hexval(hi), b = hexval(lo);
      if (a < 0 || b < 0) { ok = false; break; }
      data[i] = static_cast<uint8_t>((a << 4) | b);
    }
    if (ok && session.observeProperty(round, 49, 21, data, size)) {
      ++hmi_audio_updates;
      fprintf(stderr, "BRIDGE HMI Audio21 #%u size=%u round=%u\n", hmi_audio_updates, size, round);
    }
  }
}

void pump_a8_daemon(unsigned round) {
  if (!installed || !shm) return;
  if (!session_started) {
    // In HMI mode, anchor cold-start at t=0 so the 60s cold-start window is
    // already elapsed by the time J9 HMI finishes booting (~round 66000).
    session.start(hmi_mode ? 0u : round);
    if (!hmi_mode) {
      const uint8_t audio21[] = {0x08, '8', '8', '.', '3', ' ', 'F', 'M', 0x00, 0x00, 0x01, 0x01, 0x00};
      session.observeProperty(round, 49, 21, audio21, sizeof(audio21));
    }
    session_started = true;
    last_tick_round = round;
    last_poll_round = round;
  }

  if (hmi_mode && round >= last_poll_round + 500) {
    poll_hmi_console(round);
    last_poll_round = round;
  }

  // Drain 0x681/0x683 cluster replies captured by M30 ISR.
  while (shm->rx_tail != shm->rx_head) {
    uint32_t tail = shm->rx_tail;
    m30_bridge::CanFrame mf = shm->rx_ring[tail & m30_bridge::RING_MASK];
    shm->rx_tail = tail + 1u;
    legacy::Frame f{mf.id, mf.dlc, {}};
    memcpy(f.buf, mf.data, 8);
    session.observe(round, f);
  }

  shm->audio_page_active = (session.audioVisible() || session.navVisible()) ? 1u : 0u;

  if (!dimmer_sent && round >= 13000) {
    push_dcan_rx({0x635, 3, {0x64, 0x00, 0x00}});
    dimmer_sent = true;
    fprintf(stderr, "BRIDGE injected raw 0x635 (64 00 00) round=%u\n", round);
  }

  const auto &aud = cluster.channel(cluster_sim::ChannelId::Audio);
  const auto &nav = cluster.channel(cluster_sim::ChannelId::Nav);

  if (hmi_mode) {
    if (aud.drawsCommitted != last_aud_draws) {
      last_aud_draws = aud.drawsCommitted;
      std::string joined;
      for (const auto &t : aud.texts) {
        if (!joined.empty()) joined += " | ";
        joined += t.text;
      }
      fprintf(stderr, "BRIDGE HMI commit draws=%u err=%u round=%u texts=[%s]\n",
              aud.drawsCommitted, aud.protocolErrors, round, joined.c_str());
    }
    static const char *const stations[] = {"88.3", "540", "1170"};
    for (unsigned i = hmi_drawn_stations; i < 3; i++) {
      if (aud.hasText(stations[i])) {
        fprintf(stderr, "BRIDGE HMI drawn station=%s draws=%u err=%u round=%u\n",
                stations[i], aud.drawsCommitted, aud.protocolErrors, round);
        hmi_drawn_stations = i + 1;
      }
    }
    if (!mfl_sent && session.audioVisible() && hmi_drawn_stations == 3) {
      push_dcan_rx({0x5C1, 4, {0x22, 0x00, 0x00, 0x00}});
      push_dcan_rx({0x5C1, 4, {0x00, 0x00, 0x00, 0x00}});
      mfl_sent = true;
      fprintf(stderr, "BRIDGE HMI injected raw 0x5C1 (22 + release) round=%u\n", round);
    }
    if (!reported && hmi_drawn_stations == 3 && shm->stat_mfl_rw > 0 && aud.protocolErrors == 0) {
      reported = true;
      fprintf(stderr,
              "BRIDGE_SUCCESS mode=hmi round=%u stations=%u aud_draws=%u aud_err=%u "
              "rx_ddp=%u tx_ddp=%u dim_rw=%u mfl_rw=%u ticks=%u\n",
              round, hmi_drawn_stations, aud.drawsCommitted, aud.protocolErrors,
              shm->stat_rx_ddp, shm->stat_tx_ddp, shm->stat_dimmer_rw, shm->stat_mfl_rw, shm->stat_ticks);
    }
  } else {
    if (!mfl_sent && session.audioVisible() && aud.drawsCommitted > 0 && aud.hasText("88.3 FM")) {
      push_dcan_rx({0x5C1, 4, {0x22, 0x00, 0x00, 0x00}});
      mfl_sent = true;
      fprintf(stderr, "BRIDGE Audio drawn ('88.3 FM'); injected raw 0x5C1 (22 00 00 00) round=%u\n", round);
    }
    if (mfl_sent && !nav_fed && shm->stat_mfl_rw > 0) {
      const uint8_t rg_active[] = {0x01};
      const uint8_t street[] = {0x07, 'M', 'a', 'i', 'n', ' ', 'S', 't'};
      const uint8_t dist[] = {0xF4, 0x01, 0x00, 0x00, 0x05, 0x01};
      const uint8_t maneuver[] = {0x03, 0x02, 0x00};
      session.observeProperty(round, 50, 17, rg_active, sizeof(rg_active));
      session.observeProperty(round, 50, 20, street, sizeof(street));
      session.observeProperty(round, 50, 19, dist, sizeof(dist));
      session.observeProperty(round, 50, 23, maneuver, sizeof(maneuver));
      nav_fed = true;
      fprintf(stderr, "BRIDGE fed NavSD ('Main St', 500 ft, Left) round=%u\n", round);
    }
    if (!reported && nav_fed && nav.drawsCommitted > 0 && nav.hasText("Main St")) {
      reported = true;
      fprintf(stderr,
              "BRIDGE_SUCCESS mode=services round=%u aud_draws=%u aud_err=%u nav_draws=%u nav_err=%u "
              "rx_ddp=%u tx_ddp=%u dim_rw=%u mfl_rw=%u ticks=%u\n",
              round, aud.drawsCommitted, aud.protocolErrors, nav.drawsCommitted, nav.protocolErrors,
              shm->stat_rx_ddp, shm->stat_tx_ddp, shm->stat_dimmer_rw, shm->stat_mfl_rw, shm->stat_ticks);
    }
  }

  if (!session.count && round >= last_tick_round + 20) {
    session.tick(round);
    last_tick_round = round;
    batch_round = round;
    batch_idx = 0;
  }
  while (batch_idx < session.count && round - batch_round >= session.pending[batch_idx].afterMs) {
    if ((shm->tx_head - shm->tx_tail) >= m30_bridge::RING_SIZE) break;
    const auto &f = session.pending[batch_idx++].frame;
    uint32_t head = shm->tx_head;
    m30_bridge::CanFrame &dst = shm->tx_ring[head & m30_bridge::RING_MASK];
    dst.id = f.id;
    dst.is_ext = 0;
    dst.dlc = f.len;
    memcpy(dst.data, f.buf, 8);
    shm->tx_head = head + 1u;
  }
  if (session.count && batch_idx == session.count) {
    session.drained();
    batch_idx = 0;
  }
}

} // namespace

extern "C" void bridge_set_physical(void *phys) {
  phys_base = static_cast<uint8_t *>(phys);
}

extern "C" unsigned mfd_offer(unsigned round, unsigned *words) {
  if (!installed && phys_base && round >= 12000) {
    install_hook(phys_base);
  }
  pump_a8_daemon(round);
  if (pending_rx || round < next_offer_round || rx_q_head == rx_q_tail) return 0;
  cur_rx = rx_queue[rx_q_head++ & 63];
  words[0] = cur_rx.id;
  words[1] = cur_rx.len;
  memcpy(words + 2, cur_rx.buf, 8);
  pending_rx = 1;
  return 1;
}

extern "C" void mfd_read(unsigned arb, unsigned ctrl, const unsigned *words) {
  (void)arb; (void)ctrl; (void)words;
  pending_rx = 0;
  next_offer_round += 20;
}

extern "C" void mfd_guest_tx(unsigned id, unsigned len, const unsigned *words) {
  if (id != 0x680 && id != 0x682) return;
  legacy::Frame f{id, static_cast<uint8_t>(len), {}};
  memcpy(f.buf, words, 8);
  cluster.receiveFromRadio(f);
  while (cluster.hasOutgoing()) {
    push_dcan_rx(cluster.popOutgoing());
  }
}
