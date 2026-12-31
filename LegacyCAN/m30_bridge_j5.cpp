// Native J5 A8 QNX Neutrino 6.5 ARMv7 daemon for US Nav P0478T.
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
static constexpr uint32_t UNICACHE_BASE = 0x55080000u;
static constexpr uint32_t UNICACHE_LEN = 0x00001000u;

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
// Record format: [0xBA, unit (49/50), port, len (1..72), data[len]]
struct BapFileTailer {
  const char *path = "/tmp/legacy_can.bap";
  long offset = 0;
  uint8_t buf[512]{};
  unsigned len = 0;

  void poll(legacy::Session &session, uint32_t now) {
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
      if (plen == 0u || plen > 72u) {
        pos++;
        continue;
      }
      if (pos + 4u + plen > len) break;
      session.observeProperty(now, unit, port, buf + pos + 4, plen);
      pos += 4u + plen;
    }
    if (pos > 0) {
      if (pos < len) memmove(buf, buf + pos, len - pos);
      len -= pos;
    }
  }
};

// Keep session in static BSS and construct explicitly in main() so we have
// zero reliance on C++ .init_array constructors under minimal QNX crt1.
alignas(legacy::Session) uint8_t g_session_buf[sizeof(legacy::Session)];
BapFileTailer g_tailer;

} // namespace

int main(int argc, char **argv) {
  bool check_only = false;
  bool status_only = false;
  bool uninstall_only = false;
  uint32_t max_ms = 0; // 0 = run until SIGTERM/SIGINT
  const char *bap_path = "/tmp/legacy_can.bap";

  for (int i = 1; i < argc; i++) {
    if (strcmp(argv[i], "--check") == 0) check_only = true;
    else if (strcmp(argv[i], "--status") == 0) status_only = true;
    else if (strcmp(argv[i], "--uninstall") == 0) uninstall_only = true;
    else if (strncmp(argv[i], "--bap=", 6) == 0) bap_path = argv[i] + 6;
    else if (strncmp(argv[i], "--duration-ms=", 14) == 0) {
      const char *p = argv[i] + 14;
      uint32_t v = 0;
      while (*p >= '0' && *p <= '9') v = v * 10u + static_cast<uint32_t>(*p++ - '0');
      max_ms = v;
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

  // TI Jacinto 5 Ducati L1 UNICACHE range-invalidate helper (0x55080000).
  // Verified from P0478T M30 binary (0x8047987c): CACHE_CONFIG bit 1 (0x02) = 1 means ENABLED.
  void *ucache_map = mmap_device_memory(
      nullptr, UNICACHE_LEN, QNX_PROT_READ | QNX_PROT_WRITE | QNX_PROT_NOCACHE,
      0, UNICACHE_BASE);
  uint32_t ucache_cfg = 0u;
  if (ucache_map != reinterpret_cast<void *>(-1) && ucache_map != nullptr) {
    ucache_cfg = static_cast<volatile uint32_t *>(ucache_map)[1];
  }
  auto inv_unicache_range = [ucache_map](uint32_t start, uint32_t len) {
    if (ucache_map == reinterpret_cast<void *>(-1) || ucache_map == nullptr || len == 0u) return;
    auto *reg = static_cast<volatile uint32_t *>(ucache_map);
    uint32_t cfg = reg[1]; // 0x55080004 CACHE_CONFIG: bit 1 (0x02) = 1 means UNICACHE ENABLED
    if ((cfg & 2u) == 0u) return;
    uint32_t s = start & ~31u;
    uint32_t e = (start + len + 31u) & ~31u;
    for (unsigned i = 0; i < 10000u && (reg[4] & 0x1Fu); i++) {}
    reg[5] = s;          // 0x55080014 CACHE_MTSTART
    reg[6] = e;          // 0x55080018 CACHE_MTEND
    __asm__ volatile("dsb" ::: "memory");
    reg[4] = 0x10u;      // 0x55080010 CACHE_MAINT: INVALIDATE (bit 4)
    for (unsigned i = 0; i < 10000u && (reg[4] & 0x1Fu); i++) {}
  };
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
    inv_unicache_range(addr, 4u);
  };
  auto cleanup_maps = [&]() {
    if (ucache_map != reinterpret_cast<void *>(-1) && ucache_map != nullptr)
      munmap_device_memory(ucache_map, UNICACHE_LEN);
    munmap_device_memory(shm_map, 0x1000u);
    munmap_device_memory(mapped, M30_MAP_LEN);
  };

  bool orig_ok = true;
  bool hooked_ok = true;
  bool any_hooked = false;
  for (const auto &s : m30_bridge::P0478T_NAV_SITES) {
    uint32_t cur = 0;
    memcpy(&cur, ptr_at(s.addr), 4);
    if (cur != m30_bridge::encodeThumbBl(s.addr, s.orig_target)) orig_ok = false;
    if (cur == m30_bridge::encodeThumbBl(s.addr, s.hook_target)) any_hooked = true;
    else hooked_ok = false;
  }

  if (status_only) {
    bool healthy = hooked_ok && shm->magic == m30_bridge::SHM_MAGIC &&
                   shm->active == 1u && shm->stat_ticks > 0u;
    char st[160];
    snprintf(st, sizeof(st),
             "M30BRIDGE STATUS healthy=%u active=%u ticks=%u rx_ddp=%u tx_ddp=%u dim_rw=%u mfl_rw=%u",
             healthy ? 1u : 0u, static_cast<unsigned>(shm->active),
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
    char cbuf[128];
    if (orig_ok) snprintf(cbuf, sizeof(cbuf), "M30BRIDGE CHECK: stock P0478T M30 verified (ucache_cfg=0x%x)", static_cast<unsigned>(ucache_cfg));
    else if (hooked_ok) snprintf(cbuf, sizeof(cbuf), "M30BRIDGE CHECK: hook already installed (ucache_cfg=0x%x)", static_cast<unsigned>(ucache_cfg));
    else if (any_hooked) snprintf(cbuf, sizeof(cbuf), "M30BRIDGE CHECK: PARTIAL hook state (run --uninstall)");
    else snprintf(cbuf, sizeof(cbuf), "M30BRIDGE CHECK: MISMATCH (unsupported firmware)");
    log_msg(cbuf);
    cleanup_maps();
    return (orig_ok || hooked_ok) ? 0 : 3;
  }

  if (uninstall_only) {
    if (any_hooked || orig_ok) {
      shm->active = 0;
      __asm__ volatile("dsb" ::: "memory");
      inv_unicache_range(m30_bridge::SHM_ADDR, sizeof(m30_bridge::Shm));
      // Repair every site that currently holds our hook encoding (even if mixed).
      for (const auto &s : m30_bridge::P0478T_NAV_SITES) {
        uint32_t cur = 0;
        memcpy(&cur, ptr_at(s.addr), 4);
        if (cur == m30_bridge::encodeThumbBl(s.addr, s.hook_target)) {
          write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.orig_target));
        }
      }
      unlink(J5_PID_PATH);
      log_msg("M30BRIDGE UNINSTALLED: stock M30 restored");
      cleanup_maps();
      return 0;
    }
    log_msg("M30BRIDGE ERROR: refusing uninstall on mismatched sites");
    cleanup_maps();
    return 3;
  }

  if (!orig_ok && !hooked_ok) {
    log_msg("M30BRIDGE ERROR: P0478T M30 hook site mismatch");
    cleanup_maps();
    return 3;
  }

  // Single-instance guard: refuse to start a second daemon if one is already active.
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
  if (hooked_ok && shm->magic == m30_bridge::SHM_MAGIC && shm->active == 1u) {
    uint32_t t_before = shm->stat_ticks;
    usleep(200000);
    if (shm->stat_ticks != t_before) {
      log_msg("M30BRIDGE ERROR: another instance is already active");
      cleanup_maps();
      return 5;
    }
  }

  if (sizeof(M30_HOOK_BIN) == 0 || sizeof(M30_HOOK_BIN) > 4096) {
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

  if (orig_ok) {
    memcpy(ptr_at(m30_bridge::CODE_ADDR), M30_HOOK_BIN, sizeof(M30_HOOK_BIN));
    m30_bridge::initShm(shm); // active = 0
    __asm__ volatile("dsb" ::: "memory");
    inv_unicache_range(m30_bridge::CODE_ADDR, sizeof(M30_HOOK_BIN));
    inv_unicache_range(m30_bridge::SHM_ADDR, sizeof(m30_bridge::Shm));
    for (const auto &s : m30_bridge::P0478T_NAV_SITES) {
      write_bl(s.addr, m30_bridge::encodeThumbBl(s.addr, s.hook_target));
    }
    // Publish active = 1 only AFTER code, shm, and all three BL hooks are visible.
    shm->active = 1;
    __asm__ volatile("dsb" ::: "memory");
    inv_unicache_range(m30_bridge::SHM_ADDR, 64u);
  } else {
    shm->active = 1;
    __asm__ volatile("dsb" ::: "memory");
    inv_unicache_range(m30_bridge::SHM_ADDR, 64u);
  }

  signal(QNX_SIGINT, on_signal);
  signal(QNX_SIGTERM, on_signal);

  legacy::Session &g_session = *new (g_session_buf) legacy::Session();
  const uint32_t t0 = monotonic_ms();
  g_session.start(t0);
  log_msg("M30BRIDGE RUNNING");

  uint32_t batch_start = t0;
  unsigned batch_idx = 0;

  while (!g_stop) {
    const uint32_t now = monotonic_ms();
    if (max_ms && (now - t0) >= max_ms) break;

    g_tailer.poll(g_session, now);

    // Drain 0x681/0x683 DDP replies captured by M30 ISR.
    while (shm->rx_tail != shm->rx_head) {
      uint32_t tail = shm->rx_tail;
      m30_bridge::CanFrame mf = shm->rx_ring[tail & m30_bridge::RING_MASK];
      __asm__ volatile("dmb" ::: "memory");
      shm->rx_tail = tail + 1u;
      legacy::Frame f{mf.id, mf.dlc, {}};
      memcpy(f.buf, mf.data, 8);
      g_session.observe(now, f);
    }

    shm->audio_page_active = (g_session.audioVisible() || g_session.navVisible()) ? 1u : 0u;

    if (!g_session.count) {
      g_session.tick(now);
      batch_start = now;
      batch_idx = 0;
    }

    while (batch_idx < g_session.count &&
           (now - batch_start) >= g_session.pending[batch_idx].afterMs) {
      if ((shm->tx_head - shm->tx_tail) >= m30_bridge::RING_SIZE) break;
      const auto &f = g_session.pending[batch_idx++].frame;
      uint32_t head = shm->tx_head;
      m30_bridge::CanFrame &dst = shm->tx_ring[head & m30_bridge::RING_MASK];
      dst.id = f.id;
      dst.is_ext = 0;
      dst.dlc = f.len;
      memcpy(dst.data, f.buf, 8);
      __asm__ volatile("dmb" ::: "memory");
      shm->tx_head = head + 1u;
    }
    if (g_session.count && batch_idx == g_session.count) {
      g_session.drained();
      batch_idx = 0;
    }

    if (g_session.overflow) {
      g_session.drained();
      g_session.overflow = false;
      batch_idx = 0;
      g_session.start(now);
    }

    usleep(20000);
  }

  // Ignore further signals during restore so a second SIGTERM cannot interrupt mid-write.
  signal(QNX_SIGINT, reinterpret_cast<sig_handler_t>(1));
  signal(QNX_SIGTERM, reinterpret_cast<sig_handler_t>(1));

  // Clean shutdown: disable hook and restore original M30 BL sites.
  shm->active = 0;
  __asm__ volatile("dsb" ::: "memory");
  inv_unicache_range(m30_bridge::SHM_ADDR, 64u);
  for (const auto &s : m30_bridge::P0478T_NAV_SITES) {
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
