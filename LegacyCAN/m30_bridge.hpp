// Shared-RAM ABI and installer helper for the PQ MIB2 M30 runtime CAN bridge
// (P0478T US / EU / CN and P0475T RoA).
#pragma once
#include <cstdint>
#include <cstring>

namespace m30_bridge {

// 0x87F3F000 is inside M30's AMMU Medium Page 0 (0x87F00000..0x87F3FFFF, policy 0x0b = UNCACHED)
// so M30 and J5 A8 share Shm with hardware cache coherency.
constexpr uint32_t SHM_ADDR = 0x87F3F000u;
constexpr uint32_t CODE_ADDR = 0x80596000u;
constexpr uint32_t SHM_MAGIC = 0x4D494242u; // "MIBB"
constexpr uint32_t RING_SIZE = 32u;
constexpr uint32_t RING_MASK = RING_SIZE - 1u;
constexpr uint32_t SNIFF_RING_SIZE = 64u;
constexpr uint32_t SNIFF_RING_MASK = SNIFF_RING_SIZE - 1u;

struct __attribute__((packed)) CanFrame {
  uint32_t id;
  uint8_t is_ext;
  uint8_t dlc;
  uint8_t data[8];
  uint8_t pad[2];
};

struct Shm {
  uint32_t magic;
  uint32_t version;
  volatile uint32_t active;
  volatile uint32_t audio_page_active;
  volatile uint32_t dimmer_scale_enabled;
  volatile uint32_t day_brightness;
  volatile uint32_t lights_on_max;
  volatile uint32_t night_brightness;
  volatile uint32_t steering_translated_active;
  volatile uint32_t rx_head;
  volatile uint32_t rx_tail;
  volatile uint32_t tx_head;
  volatile uint32_t tx_tail;
  volatile uint32_t stat_rx_ddp;
  volatile uint32_t stat_tx_ddp;
  volatile uint32_t stat_dimmer_rw;
  volatile uint32_t stat_mfl_rw;
  volatile uint32_t stat_ticks;
  CanFrame rx_ring[RING_SIZE];
  CanFrame tx_ring[RING_SIZE];
  volatile uint32_t sniff_active;
  volatile uint32_t sniff_head;
  volatile uint32_t sniff_tail;
  volatile uint32_t sniff_drops;
  volatile uint32_t sniff_ready;
  volatile uint32_t telem_coolant_raw;   // 0x35B byte 3 (raw * 0.75 - 48 C)
  volatile uint32_t telem_coolant_valid; // 1 if 0x35B seen with error bit 0
  volatile uint32_t telem_oil_raw;       // 0x555 byte 7 (raw - 60 C)
  volatile uint32_t telem_oil_valid;     // 1 if 0x555 seen with error bit 0
  volatile uint32_t telem_steer_raw;     // 0x3C3 bytes 0..1 (bit 15=sign, bits 0..14 * 0.04375 deg)
  volatile uint32_t telem_steer_valid;   // 1 if 0x3C3 seen
  volatile uint32_t telem_only;          // 1 = passive telemetry only (no DDP/dimmer/MFL)
  uint8_t sniff_rejected[256];
  CanFrame sniff_ring[SNIFF_RING_SIZE];
};
static_assert(sizeof(Shm) <= 4096u, "Shm must fit in single 4KB uncached AMMU page");

struct PatchSite {
  uint32_t addr;
  uint32_t orig_target;
  uint32_t hook_target;
};

struct Profile {
  const char *name;
  PatchSite sites[3];
};

constexpr PatchSite P0478T_NAV_SITES[3] = {
    {0x803f64e0u, 0x80439340u, CODE_ADDR + 0u},
    {0x803f6514u, 0x80405d04u, CODE_ADDR + 4u},
    {0x80481856u, 0x8044eb78u, CODE_ADDR + 8u},
};

// All 6 PQ Patches regional M30 images collapse into 3 exact address sets:
//   0: P0478T-US    (US-nav, US-plus)
//   1: P0478T-EU-CN (EU-nav, EU-plus, CN-nav)
//   2: P0475T-RoA   (RoA-plus)
constexpr Profile PROFILES[3] = {
    {"P0478T-US",
     {
         {0x803f64e0u, 0x80439340u, CODE_ADDR + 0u},
         {0x803f6514u, 0x80405d04u, CODE_ADDR + 4u},
         {0x80481856u, 0x8044eb78u, CODE_ADDR + 8u},
     }},
    {"P0478T-EU-CN",
     {
         {0x803f61e0u, 0x8043918cu, CODE_ADDR + 0u},
         {0x803f6214u, 0x80405b74u, CODE_ADDR + 4u},
         {0x804816a2u, 0x8044e9c4u, CODE_ADDR + 8u},
     }},
    {"P0475T-RoA",
     {
         {0x803f63b4u, 0x804391ecu, CODE_ADDR + 0u},
         {0x803f63e8u, 0x80405bd0u, CODE_ADDR + 4u},
         {0x80481702u, 0x8044ea24u, CODE_ADDR + 8u},
     }},
};
constexpr unsigned NUM_PROFILES = sizeof(PROFILES) / sizeof(PROFILES[0]);

inline uint32_t encodeThumbBl(uint32_t from_pc, uint32_t target) {
  int32_t diff = static_cast<int32_t>(target - (from_pc + 4u));
  uint32_t u = static_cast<uint32_t>(diff);
  uint32_t S = (u >> 24) & 1u;
  uint32_t I1 = (u >> 23) & 1u;
  uint32_t I2 = (u >> 22) & 1u;
  uint32_t imm10 = (u >> 12) & 0x3FFu;
  uint32_t imm11 = (u >> 1) & 0x7FFu;
  uint32_t J1 = (~(I1 ^ S)) & 1u;
  uint32_t J2 = (~(I2 ^ S)) & 1u;
  uint16_t hw1 = static_cast<uint16_t>(0xF000u | (S << 10) | imm10);
  uint16_t hw2 = static_cast<uint16_t>(0xD000u | (J1 << 13) | (J2 << 11) | imm11);
  return static_cast<uint32_t>(hw1) | (static_cast<uint32_t>(hw2) << 16);
}

inline bool verifyOriginalSites(const uint8_t *physical) {
  for (const auto &s : P0478T_NAV_SITES) {
    uint32_t cur = 0;
    memcpy(&cur, physical + s.addr, 4);
    if (cur != encodeThumbBl(s.addr, s.orig_target)) return false;
  }
  return true;
}

inline void initShm(Shm *s) {
  memset(s, 0, sizeof(*s));
  s->magic = SHM_MAGIC;
  s->version = 1;
  s->dimmer_scale_enabled = 1;
  s->day_brightness = 0xFD;
  s->lights_on_max = 0xD0;
  s->night_brightness = 0x20;
  // Leave active = 0 until caller finishes installing code and BL hooks.
  s->active = 0;
}

} // namespace m30_bridge
