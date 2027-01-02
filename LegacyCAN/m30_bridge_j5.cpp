// Native J5 A8 QNX Neutrino 6.5 ARMv7 daemon for PQ MIB2 (P0478T US/EU/CN & P0475T RoA).
// Launched from i.MX6 via `on -f J5 /tmp/m30_bridge_j5`.
// Maps M30 DDR (0x80300000..0x805A0000) uncached, verifies & installs m30_hook.bin,
// tails /tmp/legacy_can.bap (from i.MX6 LegacyCanBapBridge over Qnet), and runs legacy::Session.
#include <stdint.h>
#include <stddef.h>

// Freestanding QNX 6.5 libc.so.3 declarations (no host/QNX SDK headers required).
extern "C" {
int open(const char *path, int oflag, ...);
int unlink(const char *path);
int getpid(void);
int kill(int pid, int sig);
int close(int fd);
int read(int fd, void *buf, unsigned nbytes);
int write(int fd, const void *buf, unsigned nbytes);
long lseek(int fd, long offset, int whence);
void *mmap_device_memory(void *addr, unsigned len, int prot, int flags, uint64_t physical);
int munmap_device_memory(void *addr, unsigned len);
int ThreadCtl(int cmd, void *data);
int usleep(unsigned usec);
struct qnx_timespec { int32_t tv_sec; int32_t tv_nsec; };
int clock_gettime(int clock_id, struct qnx_timespec *tp);
typedef void (*sig_handler_t)(int);
sig_handler_t signal(int sig, sig_handler_t func);
int puts(const char *s);
int snprintf(char *buf, unsigned n, const char *fmt, ...);
int strcmp(const char *a, const char *b);
int strncmp(const char *a, const char *b, unsigned n);
size_t strlen(const char *s);
void *memcpy(void *dst, const void *src, size_t n);
void *memset(void *dst, int c, size_t n);
void *memmove(void *dst, const void *src, size_t n);
char *strchr(const char *s, int c);
int toupper(int c);
int isprint(int c);
int isdigit(int c);
int isspace(int c);
}

// QNX 6.5 ABI constants.
static constexpr int QNX_PROT_READ = 0x100;
static constexpr int QNX_PROT_WRITE = 0x200;
static constexpr int QNX_PROT_NOCACHE = 0x800;
static constexpr int QNX_TCTL_IO = 1;
static constexpr int QNX_CLOCK_MONOTONIC = 2;
static constexpr int QNX_O_RDONLY = 0;
static constexpr int QNX_O_WRONLY = 1;
static constexpr int QNX_O_CREAT = 0x100;
static constexpr int QNX_O_TRUNC = 0x200;
static constexpr int QNX_SEEK_SET = 0;
static constexpr int QNX_SEEK_END = 2;
static constexpr int QNX_SIGINT = 2;
static constexpr int QNX_SIGTERM = 15;
static constexpr const char *J5_PID_PATH = "/tmp/m30_bridge_j5.pid";
static constexpr uint32_t M30_MAP_BASE = 0x80300000u;
static constexpr uint32_t M30_MAP_LEN = 0x002A0000u; // covers 0x80300000..0x805A0000

// Include session.hpp (uses only snprintf/strcmp/memcpy/memset/ctype) & m30_bridge.hpp.
#include "session.hpp"
#include "m30_bridge.hpp"
#include "m30_hook_bin.h"

inline void *operator new(size_t, void *p) noexcept { return p; }

namespace {

volatile int g_stop = 0;
void on_signal(int sig) {
  g_stop = 1;
  signal(sig, on_signal); // Re-arm in case QNX signal() resets disposition.
}

void log_msg(const char *s) {
  puts(s);
}

uint32_t monotonic_ms() {
  struct qnx_timespec ts{0, 0};
  if (clock_gettime(QNX_CLOCK_MONOTONIC, &ts) != 0) return 0;
  return static_cast<uint32_t>(static_cast<uint64_t>(ts.tv_sec) * 1000ull +
                               static_cast<uint64_t>(ts.tv_nsec) / 1000000ull);
}

// Binary BAP property stream from i.MX6 (/net/J5/tmp/legacy_can.bap):
// Record format: [0xBA, unit (49/50), port, len (1..240), data[len]]
struct BapFileTailer {
  const char *path = "/tmp/legacy_can.bap";
  long offset = 0;
  uint8_t buf[1024]{};
  unsigned len = 0;
  uint32_t recs = 0;

  void poll(legacy::Session &aud, legacy::Session &nav, uint32_t now) {
    int fd = open(path, QNX_O_RDONLY);
    if (fd < 0) return;
    long sz = lseek(fd, 0, QNX_SEEK_END);
    if (sz < 0) {
      close(fd);
      return;
    }
    if (sz < offset) {
      offset = 0;
      len = 0;
    }
    if (sz > offset) {
      lseek(fd, offset, QNX_SEEK_SET);
      while (len < sizeof(buf)) {
        int n = read(fd, buf + len, static_cast<unsigned>(sizeof(buf) - len));
        if (n <= 0) break;
        len += static_cast<unsigned>(n);
        offset += n;
      }
    }
    close(fd);

    unsigned pos = 0;
    while (pos < len) {
      if (buf[pos] != 0xBAu) {
        pos++;
        continue;
      }
      if (pos + 4u > len) break;
      uint8_t unit = buf[pos + 1];
      uint8_t port = buf[pos + 2];
      uint8_t plen = buf[pos + 3];
      if (plen == 0u || plen > 240u) {
        pos++;
        continue;
      }
      if (pos + 4u + plen > len) break;
      if (unit == 49u) aud.observeProperty(now, unit, port, buf + pos + 4, plen);
      else if (unit == 50u) nav.observeProperty(now, unit, port, buf + pos + 4, plen);
      recs++;
      pos += 4u + plen;
    }
    if (pos > 0) {
      if (pos < len) memmove(buf, buf + pos, len - pos);
      len -= pos;
    }
  }
};

// Keep dual sessions (Audio 0x680/0x681 + Nav 0x682/0x683) in static BSS and
// construct explicitly in main() (no reliance on .init_array under minimal QNX crt1).
alignas(legacy::Session) uint8_t g_audio_buf[sizeof(legacy::Session)];
alignas(legacy::Session) uint8_t g_nav_buf[sizeof(legacy::Session)];
BapFileTailer g_tailer;

} // namespace

int main(int argc, char **argv) {
  bool check_only = false;
  bool status_only = false;
  bool uninstall_only = false;
  bool telem_only = false;
  uint32_t sniff_ms = 0;
  uint32_t max_ms = 0; // 0 = run until SIGTERM/SIGINT
  const char *bap_path = "/tmp/legacy_can.bap";

  for (int i = 1; i < argc; i++) {
    if (strcmp(argv[i], "--check") == 0) check_only = true;
    else if (strcmp(argv[i], "--status") == 0) status_only = true;
    else if (strcmp(argv[i], "--uninstall") == 0) uninstall_only = true;
    else if (strcmp(argv[i], "--telem-only") == 0) telem_only = true;
    else if (strncmp(argv[i], "--sniff-ms=", 11) == 0) {
      const char *p = argv[i] + 11;
      uint32_t v = 0;
      while (*p >= '0' && *p <= '9') v = v * 10u + static_cast<uint32_t>(*p++ - '0');
      sniff_ms = v;
    }
    else if (strncmp(argv[i], "--bap=", 6) == 0) bap_path = argv[i] + 6;
    else if (strncmp(argv[i], "--duration-ms=", 14) == 0) {
      const char *p = argv[i] + 14;
      uint32_t v = 0;
      while (*p >= '0' && *p <= '9') v = v * 10u + static_cast<uint32_t>(*p++ - '0');
      max_ms = v;
    } else {
      log_msg("M30BRIDGE ERROR: unknown argument");
      return 2;
    }
  }
  g_tailer.path = bap_path;

  if (ThreadCtl(QNX_TCTL_IO, nullptr) != 0) {
    log_msg("M30BRIDGE ERROR: ThreadCtl(_NTO_TCTL_IO) failed");
    return 1;
  }

  void *mapped = mmap_device_memory(
      nullptr, M30_MAP_LEN, QNX_PROT_READ | QNX_PROT_WRITE | QNX_PROT_NOCACHE,
      0, M30_MAP_BASE);
  if (mapped == reinterpret_cast<void *>(-1) || mapped == nullptr) {
    log_msg("M30BRIDGE ERROR: mmap_device_memory failed");
    return 2;
  }

  void *shm_map = mmap_device_memory(
      nullptr, 0x1000u, QNX_PROT_READ | QNX_PROT_WRITE | QNX_PROT_NOCACHE,
      0, m30_bridge::SHM_ADDR);
  if (shm_map == reinterpret_cast<void *>(-1) || shm_map == nullptr) {
    log_msg("M30BRIDGE ERROR: mmap_device_memory(SHM) failed");
    munmap_device_memory(mapped, M30_MAP_LEN);
    return 2;
  }

  uint8_t *base = static_cast<uint8_t *>(mapped);
  auto ptr_at = [base](uint32_t phys) -> uint8_t * { return base + (phys - M30_MAP_BASE); };
  auto *shm = reinterpret_cast<m30_bridge::Shm *>(shm_map);

  // NOTE: Do NOT access 0x55080000 (M3-local Ducati UNICACHE) from J5 A8 — on real J5 silicon
  // it triggers an L3 bus abort / mcproot reset. Shm lives at 0x87F3F000 (M30 AMMU Medium Page 0,
  // policy 0x0b = hardware UNCACHED), and CODE_ADDR (0x80596000) is cold DDR never cached by M30.
  // Atomic 32-bit store for 4-byte aligned BL sites; 16-bit halfword stores for 2-mod-4 site.
  auto write_bl = [&](uint32_t addr, uint32_t word) {
    if ((addr & 3u) == 0u) {
      *reinterpret_cast<volatile uint32_t *>(ptr_at(addr)) = word;
    } else {
      auto *hw = reinterpret_cast<volatile uint16_t *>(ptr_at(addr));
      hw[0] = static_cast<uint16_t>(word & 0xFFFFu);
      hw[1] = static_cast<uint16_t>((word >> 16) & 0xFFFFu);
    }
    __asm__ volatile("dsb" ::: "memory");
  };
  auto cleanup_maps = [&]() {
    munmap_device_memory(shm_map, 0x1000u);
    munmap_device_memory(mapped, M30_MAP_LEN);
  };

  // Auto-detect which PQ MIB2 M30 profile matches live RAM (stock, hooked, or partial).
  int matched = -1;
  bool orig_ok = false;
  bool hooked_ok = false;
  bool any_hooked = false;
  for (unsigned pi = 0; pi < m30_bridge::NUM_PROFILES; pi++) {
    bool p_orig = true;
    bool p_hooked = true;
    bool p_any_hooked = false;
    bool p_valid_partial = true;
    for (const auto &s : m30_bridge::PROFILES[pi].sites) {
      uint32_t cur = 0;
      memcpy(&cur, ptr_at(s.addr), 4);
      const bool is_orig = (cur == m30_bridge::encodeThumbBl(s.addr, s.orig_target));
      const bool is_hook = (cur == m30_bridge::encodeThumbBl(s.addr, s.hook_target));
      if (!is_orig) p_orig = false;
      if (is_hook) p_any_hooked = true;
      else p_hooked = false;
      if (!is_orig && !is_hook) p_valid_partial = false;
    }
    if (p_orig || p_hooked) {
      matched = static_cast<int>(pi);
      orig_ok = p_orig;
      hooked_ok = p_hooked;
      any_hooked = p_any_hooked;
      break;
    }
    if (matched < 0 && p_any_hooked && p_valid_partial) {
      matched = static_cast<int>(pi);
      any_hooked = true;
    }
  }
  const m30_bridge::Profile *prof = (matched >= 0) ? &m30_bridge::PROFILES[matched] : nullptr;

  if (status_only) {
    bool healthy = hooked_ok && shm->magic == m30_bridge::SHM_MAGIC &&
                   shm->active == 1u && shm->stat_ticks > 0u;
    char st[192];
    snprintf(st, sizeof(st),
             "M30BRIDGE STATUS profile=%s healthy=%u active=%u telem_only=%u ticks=%u rx_ddp=%u tx_ddp=%u dim_rw=%u mfl_rw=%u",
             prof ? prof->name : "unknown",
             healthy ? 1u : 0u, static_cast<unsigned>(shm->active),
             static_cast<unsigned>(shm->telem_only),
             static_cast<unsigned>(shm->stat_ticks),
             static_cast<unsigned>(shm->stat_rx_ddp),
             static_cast<unsigned>(shm->stat_tx_ddp),
             static_cast<unsigned>(shm->stat_dimmer_rw),
             static_cast<unsigned>(shm->stat_mfl_rw));
    log_msg(st);
    cleanup_maps();
    return healthy ? 0 : 1;
  }

  if (check_only) {
    char msg[128];
    if (orig_ok && prof) {
      snprintf(msg, sizeof(msg), "M30BRIDGE CHECK: stock %s M30 verified (ready to install)", prof->name);
      log_msg(msg);
    } else if (hooked_ok && prof) {
      snprintf(msg, sizeof(msg), "M30BRIDGE CHECK: %s hook already installed", prof->name);
      log_msg(msg);
    } else if (any_hooked && prof) {
      snprintf(msg, sizeof(msg), "M30BRIDGE CHECK: PARTIAL %s hook state (run --uninstall)", prof->name);
      log_msg(msg);
    } else {
      log_msg("M30BRIDGE CHECK: MISMATCH (unsupported firmware)");
    }
    cleanup_maps();
    return (orig_ok || hooked_ok) ? 0 : 3;
  }

  // Install signal handlers before any hook mutation (including --sniff-ms).
  signal(QNX_SIGINT, on_signal);
  signal(QNX_SIGTERM, on_signal);

  if (sniff_ms > 0u) {
    if (!prof || (!orig_ok && !hooked_ok)) {
      log_msg("M30BRIDGE SNIFF ERROR: unsupported M30 profile");
      cleanup_maps();
      return 3;
    }
    bool temp_installed = false;
    if (orig_ok) {
      const M30HookBlob &hb = M30_HOOK_BINS[matched];
      memcpy(ptr_at(m30_bridge::CODE_ADDR), hb.data, hb.len);
      m30_bridge::initShm(shm);
      __asm__ volatile("dsb" ::: "memory");
      for (const auto &s : prof->sites) {
        write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.hook_target));
      }
      shm->active = 1;
      __asm__ volatile("dsb" ::: "memory");
      temp_installed = true;
    } else if (shm->magic != m30_bridge::SHM_MAGIC || shm->active != 1u) {
      log_msg("M30BRIDGE SNIFF ERROR: hook present but Shm inactive");
      cleanup_maps();
      return 4;
    } else {
      // Verify the already-running M30 hook supports the sniff ring.
      shm->sniff_ready = 0;
      __asm__ volatile("dsb" ::: "memory");
      usleep(60000);
      __asm__ volatile("dmb" ::: "memory");
      if (shm->sniff_ready != 1u) {
        log_msg("M30BRIDGE SNIFF: running hook lacks sniffer support (rc=5)");
        cleanup_maps();
        return 5;
      }
    }

    // Arm non-disruptive sniff ring for sniff_ms milliseconds.
    // Ignore further signals during disarm/restore so a second SIGTERM cannot interrupt mid-write.
    signal(QNX_SIGINT, reinterpret_cast<sig_handler_t>(1));
    signal(QNX_SIGTERM, reinterpret_cast<sig_handler_t>(1));

    shm->sniff_active = 0;
    __asm__ volatile("dsb" ::: "memory");
    usleep(20000);
    memset(shm->sniff_rejected, 0, sizeof(shm->sniff_rejected));
    shm->sniff_head = 0;
    shm->sniff_tail = 0;
    shm->sniff_drops = 0;
    __asm__ volatile("dsb" ::: "memory");
    shm->sniff_active = 1;
    __asm__ volatile("dsb" ::: "memory");

    struct SniffEntry {
      uint32_t id;
      uint32_t count;
      uint8_t extra;
      uint8_t dlc;
      uint8_t data[8];
    };
    static SniffEntry seen[128];
    unsigned num_seen = 0;
    uint32_t total_frames = 0;
    const uint32_t st0 = monotonic_ms();
    const uint32_t max_iters = (sniff_ms / 5u) + 400u;
    uint32_t iters = 0;
    while (!g_stop && (monotonic_ms() - st0) < sniff_ms && iters < max_iters) {
      while (shm->sniff_tail != shm->sniff_head) {
        uint32_t tail = shm->sniff_tail;
        __asm__ volatile("dmb" ::: "memory");
        m30_bridge::CanFrame f = shm->sniff_ring[tail & m30_bridge::SNIFF_RING_MASK];
        __asm__ volatile("dmb" ::: "memory");
        shm->sniff_tail = tail + 1u;
        total_frames++;
        unsigned idx = 0;
        for (; idx < num_seen; idx++) {
          if (seen[idx].id == f.id) break;
        }
        if (idx == num_seen && num_seen < 128u) {
          seen[num_seen].id = f.id;
          seen[num_seen].count = 0;
          seen[num_seen].extra = f.is_ext;
          num_seen++;
        }
        if (idx < num_seen) {
          seen[idx].count++;
          seen[idx].extra = f.is_ext;
          seen[idx].dlc = f.dlc;
          memcpy(seen[idx].data, f.data, 8);
        }
      }
      usleep(5000);
      iters++;
    }

    // Ignore further signals during disarm/restore so a second SIGTERM cannot interrupt mid-write.
    signal(QNX_SIGINT, reinterpret_cast<sig_handler_t>(1));
    signal(QNX_SIGTERM, reinterpret_cast<sig_handler_t>(1));

    shm->sniff_active = 0;
    __asm__ volatile("dsb" ::: "memory");
    usleep(30000);
    memset(shm->sniff_rejected, 0, sizeof(shm->sniff_rejected));
    __asm__ volatile("dsb" ::: "memory");

    if (temp_installed) {
      shm->active = 0;
      __asm__ volatile("dsb" ::: "memory");
      for (const auto &s : prof->sites) {
        write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.orig_target));
      }
    }

    // Insertion-sort by CAN ID.
    for (unsigned i = 1; i < num_seen; i++) {
      SniffEntry cur = seen[i];
      unsigned j = i;
      while (j > 0 && seen[j - 1].id > cur.id) {
        seen[j] = seen[j - 1];
        j--;
      }
      seen[j] = cur;
    }

    char line[128];
    snprintf(line, sizeof(line), "M30BRIDGE SNIFF profile=%s ms=%u ids=%u frames=%u drops=%u",
             prof->name, static_cast<unsigned>(sniff_ms), num_seen,
             static_cast<unsigned>(total_frames), static_cast<unsigned>(shm->sniff_drops));
    log_msg(line);
    for (unsigned i = 0; i < num_seen; i++) {
      const auto &e = seen[i];
      snprintf(line, sizeof(line),
               "  0x%03X %-5s cnt=%-4u dlc=%u %02X %02X %02X %02X %02X %02X %02X %02X",
               static_cast<unsigned>(e.id), e.extra ? "EXTRA" : "STOCK",
               static_cast<unsigned>(e.count), static_cast<unsigned>(e.dlc),
               e.data[0], e.data[1], e.data[2], e.data[3],
               e.data[4], e.data[5], e.data[6], e.data[7]);
      log_msg(line);
    }
    cleanup_maps();
    return 0;
  }

  if (uninstall_only) {
    if (prof && (any_hooked || orig_ok)) {
      shm->active = 0;
      __asm__ volatile("dsb" ::: "memory");
      // Repair every site that currently holds our hook encoding (even if mixed).
      for (const auto &s : prof->sites) {
        uint32_t cur = 0;
        memcpy(&cur, ptr_at(s.addr), 4);
        if (cur == m30_bridge::encodeThumbBl(s.addr, s.hook_target)) {
          write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.orig_target));
        }
      }
      unlink(J5_PID_PATH);
      char msg[128];
      snprintf(msg, sizeof(msg), "M30BRIDGE UNINSTALLED: stock %s M30 restored", prof->name);
      log_msg(msg);
      cleanup_maps();
      return 0;
    }
    log_msg("M30BRIDGE ERROR: refusing uninstall on mismatched sites");
    cleanup_maps();
    return 3;
  }

  if (!prof || (!orig_ok && !hooked_ok)) {
    log_msg("M30BRIDGE ERROR: M30 hook site mismatch (unsupported firmware)");
    cleanup_maps();
    return 3;
  }

  // Single-instance guard: refuse to start a second daemon if one is already running on J5.
  // Note: do NOT use shm->stat_ticks alone, because a warm i.MX6 reboot leaves the M30 hook
  // ticking in RAM even when no J5 daemon is running.
  {
    int pfd = open(J5_PID_PATH, QNX_O_RDONLY);
    if (pfd >= 0) {
      char pbuf[24] = {};
      int n = read(pfd, pbuf, sizeof(pbuf) - 1);
      close(pfd);
      int old_pid = 0;
      for (int i = 0; i < n && pbuf[i] >= '0' && pbuf[i] <= '9'; i++) {
        old_pid = old_pid * 10 + (pbuf[i] - '0');
      }
      if (old_pid > 1 && old_pid != getpid() && kill(old_pid, 0) == 0) {
        log_msg("M30BRIDGE ERROR: another instance is already running");
        cleanup_maps();
        return 5;
      }
    }
  }

  const M30HookBlob &hook_blob = M30_HOOK_BINS[matched];
  if (hook_blob.len == 0 || hook_blob.len > 4096) {
    log_msg("M30BRIDGE ERROR: invalid embedded m30_hook.bin");
    cleanup_maps();
    return 4;
  }

  // Write J5 PID file so stop script can signal the actual J5 process.
  {
    int pfd = open(J5_PID_PATH, QNX_O_WRONLY | QNX_O_CREAT | QNX_O_TRUNC, 0644);
    if (pfd >= 0) {
      char pbuf[24];
      int n = snprintf(pbuf, sizeof(pbuf), "%d\n", getpid());
      if (n > 0) (void)write(pfd, pbuf, static_cast<unsigned>(n));
      close(pfd);
    }
  }

  // If a previous boot left the M30 hook installed with no J5 daemon running,
  // cleanly unpatch first so we always load our current m30_hook.bin and fresh Shm.
  if (hooked_ok) {
    shm->active = 0;
    __asm__ volatile("dsb" ::: "memory");
    for (const auto &s : prof->sites) {
      write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.orig_target));
    }
    usleep(30000);
    orig_ok = true;
  }

  if (orig_ok) {
    memcpy(ptr_at(m30_bridge::CODE_ADDR), hook_blob.data, hook_blob.len);
    m30_bridge::initShm(shm); // active = 0
    shm->telem_only = telem_only ? 1u : 0u;
    __asm__ volatile("dsb" ::: "memory");
    for (const auto &s : prof->sites) {
      write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.hook_target));
    }
    // Publish active = 1 only AFTER code, shm, and all three BL hooks are written.
    shm->active = 1;
    __asm__ volatile("dsb" ::: "memory");
  }

  signal(QNX_SIGINT, on_signal);
  signal(QNX_SIGTERM, on_signal);

  if (telem_only) {
    const uint32_t t0 = monotonic_ms();
    uint32_t last_telem_ms = t0;
    log_msg("M30BRIDGE RUNNING (telem-only)");
    while (!g_stop) {
      const uint32_t now = monotonic_ms();
      if (max_ms && (now - t0) >= max_ms) break;
      if ((now - last_telem_ms) >= 250u) {
        last_telem_ms = now;
        uint32_t cvalid = shm->telem_coolant_valid;
        uint32_t craw = shm->telem_coolant_raw;
        uint32_t ovalid = shm->telem_oil_valid;
        uint32_t oraw = shm->telem_oil_raw;
        uint32_t svalid = shm->telem_steer_valid;
        uint32_t sraw = shm->telem_steer_raw;
        if (cvalid || ovalid || svalid) {
          int coolant_c = cvalid ? (static_cast<int>(craw * 3u + 2u) / 4 - 48) : 0;
          int oil_c = ovalid ? (static_cast<int>(oraw) - 60) : 0;
          int steer_mag = static_cast<int>((sraw & 0x7FFFu) * 7u / 160u);
          int steer_deg = (sraw & 0x8000u) ? -steer_mag : steer_mag;
          int tfd = open("/tmp/pq_sport_telem", QNX_O_WRONLY | QNX_O_CREAT | QNX_O_TRUNC, 0644);
          if (tfd >= 0) {
            char tbuf[96];
            int tn = snprintf(tbuf, sizeof(tbuf), "%u %d %u %d %u %d\n",
                              static_cast<unsigned>(cvalid), coolant_c,
                              static_cast<unsigned>(ovalid), oil_c,
                              static_cast<unsigned>(svalid), steer_deg);
            if (tn > 0) (void)write(tfd, tbuf, static_cast<unsigned>(tn));
            close(tfd);
          }
        }
      }
      usleep(50000);
    }
    shm->active = 0;
    __asm__ volatile("dsb" ::: "memory");
    for (const auto &s : prof->sites) {
      write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.orig_target));
    }
    unlink(J5_PID_PATH);
    unlink("/tmp/pq_sport_telem");
    log_msg("M30BRIDGE STOPPED (telem-only)");
    cleanup_maps();
    return 0;
  }

  legacy::Session &g_audio = *new (g_audio_buf) legacy::Session();
  legacy::Session &g_nav = *new (g_nav_buf) legacy::Session();
  g_audio.setChannelMode(legacy::Session::ChannelMode::AudioOnly);
  g_nav.setChannelMode(legacy::Session::ChannelMode::NavOnly);
  const uint32_t t0 = monotonic_ms();
  g_audio.start(t0);
  g_nav.start(t0);
  log_msg("M30BRIDGE RUNNING");

  struct ChannelRunner {
    legacy::Session *sess;
    uint32_t batch_start;
    unsigned batch_idx;
    uint32_t disabled_since_ms;
    bool auto_restart;
  };
  ChannelRunner runners[2] = {
      {&g_audio, t0, 0, 0, true},
      {&g_nav, t0, 0, 0, false},
  };

  uint32_t last_diag_ms = t0;
  uint32_t last_telem_ms = t0;
  m30_bridge::CanFrame last_rx{};
  m30_bridge::CanFrame last_tx{};
  bool has_rx = false, has_tx = false;

  while (!g_stop) {
    const uint32_t now = monotonic_ms();
    if (max_ms && (now - t0) >= max_ms) break;

    const bool had_aud_batch = (g_audio.count > 0);
    const bool had_nav_batch = (g_nav.count > 0);
    g_tailer.poll(g_audio, g_nav, now);

    // Drain 0x681 (Audio) and 0x683 (Nav) DDP replies captured by M30 ISR.
    while (shm->rx_tail != shm->rx_head) {
      uint32_t tail = shm->rx_tail;
      m30_bridge::CanFrame mf = shm->rx_ring[tail & m30_bridge::RING_MASK];
      __asm__ volatile("dmb" ::: "memory");
      shm->rx_tail = tail + 1u;
      last_rx = mf;
      has_rx = true;
      legacy::Frame f{mf.id, mf.dlc, {}};
      memcpy(f.buf, mf.data, 8);
      if (mf.id == 0x681u) g_audio.observe(now, f);
      else if (mf.id == 0x683u) g_nav.observe(now, f);
    }

    if (!had_aud_batch && g_audio.count > 0) {
      runners[0].batch_start = now;
      runners[0].batch_idx = 0;
    }
    if (!had_nav_batch && g_nav.count > 0) {
      runners[1].batch_start = now;
      runners[1].batch_idx = 0;
    }

    // MFL Up/Down translates on BOTH MFD Audio page and MFD Nav page.
    shm->audio_page_active = (g_audio.audioVisible() || g_nav.navVisible()) ? 1u : 0u;

    for (unsigned ci = 0; ci < 2; ci++) {
      auto &r = runners[ci];
      auto &s = *r.sess;

      if (!s.count) {
        s.tick(now);
        r.batch_start = now;
        r.batch_idx = 0;
      }

      const auto d = s.diag();
      if (r.auto_restart && !d.enabled) {
        if (r.disabled_since_ms == 0) r.disabled_since_ms = now;
        else if ((now - r.disabled_since_ms) >= 10000u) {
          r.disabled_since_ms = 0;
          s.drained();
          r.batch_idx = 0;
          s.start(now);
          r.batch_start = now;
        }
      } else {
        r.disabled_since_ms = 0;
      }

      while (r.batch_idx < s.count &&
             (now - r.batch_start) >= s.pending[r.batch_idx].afterMs) {
        if ((shm->tx_head - shm->tx_tail) >= m30_bridge::RING_SIZE) break;
        const auto &f = s.pending[r.batch_idx++].frame;
        uint32_t head = shm->tx_head;
        m30_bridge::CanFrame &dst = shm->tx_ring[head & m30_bridge::RING_MASK];
        dst.id = f.id;
        dst.is_ext = 0;
        dst.dlc = f.len;
        memcpy(dst.data, f.buf, 8);
        last_tx = dst;
        has_tx = true;
        __asm__ volatile("dmb" ::: "memory");
        shm->tx_head = head + 1u;
      }
      if (s.count && r.batch_idx == s.count) {
        s.drained();
        r.batch_idx = 0;
      }
      if (s.overflow) {
        s.drained();
        s.overflow = false;
        r.batch_idx = 0;
        s.start(now);
        r.batch_start = now;
      }
    }

    if ((now - last_telem_ms) >= 250u) {
      last_telem_ms = now;
      uint32_t cvalid = shm->telem_coolant_valid;
      uint32_t craw = shm->telem_coolant_raw;
      uint32_t ovalid = shm->telem_oil_valid;
      uint32_t oraw = shm->telem_oil_raw;
      uint32_t svalid = shm->telem_steer_valid;
      uint32_t sraw = shm->telem_steer_raw;
      if (cvalid || ovalid || svalid) {
        int coolant_c = cvalid ? (static_cast<int>(craw * 3u + 2u) / 4 - 48) : 0;
        int oil_c = ovalid ? (static_cast<int>(oraw) - 60) : 0;
        int steer_mag = static_cast<int>((sraw & 0x7FFFu) * 7u / 160u);
        int steer_deg = (sraw & 0x8000u) ? -steer_mag : steer_mag;
        int tfd = open("/tmp/pq_sport_telem", QNX_O_WRONLY | QNX_O_CREAT | QNX_O_TRUNC, 0644);
        if (tfd >= 0) {
          char tbuf[96];
          int tn = snprintf(tbuf, sizeof(tbuf), "%u %d %u %d %u %d\n",
                            static_cast<unsigned>(cvalid), coolant_c,
                            static_cast<unsigned>(ovalid), oil_c,
                            static_cast<unsigned>(svalid), steer_deg);
          if (tn > 0) (void)write(tfd, tbuf, static_cast<unsigned>(tn));
          close(tfd);
        }
      }
    }

    if ((now - last_diag_ms) >= 2000u) {
      last_diag_ms = now;
      int dfd = open("/tmp/m30_bridge_diag.txt", QNX_O_WRONLY | QNX_O_CREAT | QNX_O_TRUNC, 0644);
      if (dfd >= 0) {
        char dbuf[320];
        const auto da = g_audio.diag();
        const auto dn = g_nav.diag();
        int n = snprintf(
            dbuf, sizeof(dbuf),
            "aud(st=%u en=%u hid=%u vis=%u) nav(st=%u en=%u hid=%u vis=%u act=%u) bap=%u\n"
            "lastRX=%03x[%u]:%02x%02x%02x%02x%02x%02x%02x%02x\n"
            "lastTX=%03x[%u]:%02x%02x%02x%02x%02x%02x%02x%02x\n",
            static_cast<unsigned>(da.state), da.enabled ? 1u : 0u, da.hidden ? 1u : 0u,
            g_audio.audioVisible() ? 1u : 0u,
            static_cast<unsigned>(dn.state), dn.enabled ? 1u : 0u, dn.hidden ? 1u : 0u,
            g_nav.navVisible() ? 1u : 0u, dn.navActive ? 1u : 0u,
            static_cast<unsigned>(g_tailer.recs),
            has_rx ? static_cast<unsigned>(last_rx.id) : 0u,
            has_rx ? static_cast<unsigned>(last_rx.dlc) : 0u,
            last_rx.data[0], last_rx.data[1], last_rx.data[2], last_rx.data[3],
            last_rx.data[4], last_rx.data[5], last_rx.data[6], last_rx.data[7],
            has_tx ? static_cast<unsigned>(last_tx.id) : 0u,
            has_tx ? static_cast<unsigned>(last_tx.dlc) : 0u,
            last_tx.data[0], last_tx.data[1], last_tx.data[2], last_tx.data[3],
            last_tx.data[4], last_tx.data[5], last_tx.data[6], last_tx.data[7]);
        if (n > 0) (void)write(dfd, dbuf, static_cast<unsigned>(n));
        close(dfd);
      }
    }

    usleep(20000);
  }

  // Ignore further signals during restore so a second SIGTERM cannot interrupt mid-write.
  signal(QNX_SIGINT, reinterpret_cast<sig_handler_t>(1));
  signal(QNX_SIGTERM, reinterpret_cast<sig_handler_t>(1));

  // Clean shutdown: disable hook and restore original M30 BL sites.
  shm->active = 0;
  __asm__ volatile("dsb" ::: "memory");
  for (const auto &s : prof->sites) {
    write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.orig_target));
  }
  unlink(J5_PID_PATH);

  char summary[160];
  snprintf(summary, sizeof(summary),
           "M30BRIDGE STOPPED rx_ddp=%u tx_ddp=%u dim_rw=%u mfl_rw=%u ticks=%u",
           static_cast<unsigned>(shm->stat_rx_ddp),
           static_cast<unsigned>(shm->stat_tx_ddp),
           static_cast<unsigned>(shm->stat_dimmer_rw),
           static_cast<unsigned>(shm->stat_mfl_rw),
           static_cast<unsigned>(shm->stat_ticks));
  log_msg(summary);

  cleanup_maps();
  return 0;
}
