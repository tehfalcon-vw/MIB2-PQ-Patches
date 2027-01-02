/* Freestanding Cortex-M3 runtime CAN bridge hook for PQ MIB2 M30 (P0478T / P0475T).
 * Placed at 0x80596000; shared control/ring buffer at 0x87F3F000 (AMMU uncached page).
 * Zero flash modification; transparent passthrough when shm->active == 0.
 */
#include <stdint.h>

#define SHM_ADDR 0x87F3F000u
#define SHM_MAGIC 0x4D494242u /* "MIBB" */
#define RING_SIZE 32u
#define RING_MASK (RING_SIZE - 1u)
#define SNIFF_RING_SIZE 64u
#define SNIFF_RING_MASK (SNIFF_RING_SIZE - 1u)

/* Verified PQ M30 entry points (defaults: US P0478T; overridable per region via -D). */
typedef int (*orig_rx_filter_fn)(uint32_t ch, uint32_t id, uint32_t is_ext);
typedef void (*orig_rx_dispatch_fn)(uint32_t obj, void *frame);
typedef void (*orig_tick_fn)(void);
typedef void *(*get_can_driver_fn)(void);
typedef void (*send_can_frame_fn)(void *drv, const void *frame);

#ifndef ORIG_RX_FILTER_ADDR
#define ORIG_RX_FILTER_ADDR   0x80439341u
#endif
#ifndef ORIG_RX_DISPATCH_ADDR
#define ORIG_RX_DISPATCH_ADDR 0x80405d05u
#endif
#ifndef ORIG_TICK_ADDR
#define ORIG_TICK_ADDR        0x8044eb79u
#endif
#ifndef GET_CAN_DRIVER_ADDR
#define GET_CAN_DRIVER_ADDR   0x80467029u
#endif
#ifndef SEND_CAN_FRAME_ADDR
#define SEND_CAN_FRAME_ADDR   0x80488587u
#endif

#define ORIG_RX_FILTER   ((orig_rx_filter_fn)ORIG_RX_FILTER_ADDR)
#define ORIG_RX_DISPATCH ((orig_rx_dispatch_fn)ORIG_RX_DISPATCH_ADDR)
#define ORIG_TICK        ((orig_tick_fn)ORIG_TICK_ADDR)
#define GET_CAN_DRIVER   ((get_can_driver_fn)GET_CAN_DRIVER_ADDR)
#define SEND_CAN_FRAME   ((send_can_frame_fn)SEND_CAN_FRAME_ADDR)

struct __attribute__((packed)) M30CanFrame {
    uint32_t id;
    uint8_t  is_ext;
    uint8_t  dlc;
    uint8_t  data[8];
    uint8_t  pad[2];
};

struct M30BridgeShm {
    uint32_t magic;
    uint32_t version;
    volatile uint32_t active;
    volatile uint32_t audio_page_active;
    volatile uint32_t dimmer_scale_enabled;
    volatile uint32_t day_brightness;
    volatile uint32_t lights_on_max;
    volatile uint32_t night_brightness;
    volatile uint32_t steering_translated_active;
    volatile uint32_t rx_head; /* written by M30 ISR */
    volatile uint32_t rx_tail; /* written by J5 A8 */
    volatile uint32_t tx_head; /* written by J5 A8 */
    volatile uint32_t tx_tail; /* written by M30 tick */
    volatile uint32_t stat_rx_ddp;
    volatile uint32_t stat_tx_ddp;
    volatile uint32_t stat_dimmer_rw;
    volatile uint32_t stat_mfl_rw;
    volatile uint32_t stat_ticks;
    struct M30CanFrame rx_ring[RING_SIZE];
    struct M30CanFrame tx_ring[RING_SIZE];
    volatile uint32_t sniff_active;
    volatile uint32_t sniff_head;
    volatile uint32_t sniff_tail;
    volatile uint32_t sniff_drops;
    volatile uint32_t sniff_ready;
    volatile uint32_t telem_coolant_raw;
    volatile uint32_t telem_coolant_valid;
    volatile uint32_t telem_oil_raw;
    volatile uint32_t telem_oil_valid;
    volatile uint32_t telem_steer_raw;
    volatile uint32_t telem_steer_valid;
    volatile uint32_t telem_only;
    uint8_t sniff_rejected[256];
    struct M30CanFrame sniff_ring[SNIFF_RING_SIZE];
};

static inline struct M30BridgeShm *shm_ptr(void) {
    return (struct M30BridgeShm *)SHM_ADDR;
}

static inline uint8_t scale_dimmer(struct M30BridgeShm *s, uint8_t wheel) {
    uint32_t lo = 0x1Au, hi = 0x64u;
    uint32_t night = s->night_brightness & 0xFFu;
    uint32_t lmax  = s->lights_on_max & 0xFFu;
    if (wheel == 0u) return (uint8_t)(s->day_brightness & 0xFFu);
    if (!s->dimmer_scale_enabled) return wheel;
    if (wheel <= lo) return (uint8_t)night;
    if (wheel >= hi) return (uint8_t)lmax;
    uint32_t num = (uint32_t)(wheel - lo) * (lmax - night);
    uint32_t den = hi - lo;
    return (uint8_t)(night + (num + den / 2u) / den);
}

int rx_filter_hook(uint32_t ch, uint32_t id, uint32_t is_ext);
void rx_dispatch_hook(uint32_t obj, struct M30CanFrame *f);
void tick_tx_hook(void);

/* Fixed entry table at 0x80596000: +0x00 filter, +0x04 dispatch, +0x08 tick. */
__attribute__((section(".entry"), naked)) void entry_table(void) {
    __asm__ volatile(
        "b.w rx_filter_hook\n"
        "b.w rx_dispatch_hook\n"
        "b.w tick_tx_hook\n"
    );
}

int rx_filter_hook(uint32_t ch, uint32_t id, uint32_t is_ext) {
    struct M30BridgeShm *s = shm_ptr();
    if (s->magic == SHM_MAGIC && s->active && ch == 0u && is_ext == 0u) {
        if (!s->telem_only && (id == 0x681u || id == 0x683u)) {
            return 1;
        }
        if (s->sniff_active && id < 0x800u) {
            int orig = ORIG_RX_FILTER(ch, id, is_ext);
            uint32_t bi = id >> 3;
            uint8_t bit = (uint8_t)(1u << (id & 7u));
            if (orig == 0) {
                s->sniff_rejected[bi] |= bit;
                return 1;
            }
            s->sniff_rejected[bi] &= (uint8_t)~bit;
            return orig;
        }
    }
    return ORIG_RX_FILTER(ch, id, is_ext);
}

void rx_dispatch_hook(uint32_t obj, struct M30CanFrame *f) {
    struct M30BridgeShm *s = shm_ptr();
    if (s->magic == SHM_MAGIC && s->active && f->is_ext == 0u) {
        if (f->id < 0x800u) {
            uint8_t rej = (s->sniff_rejected[f->id >> 3] >> (f->id & 7u)) & 1u;
            if (s->sniff_active) {
                uint32_t head = s->sniff_head;
                if ((head - s->sniff_tail) < SNIFF_RING_SIZE) {
                    struct M30CanFrame *dst = &s->sniff_ring[head & SNIFF_RING_MASK];
                    dst->id = f->id;
                    dst->is_ext = rej; /* 0 = stock-subscribed, 1 = extra/unsubscribed */
                    dst->dlc = f->dlc;
                    for (unsigned i = 0; i < 8; i++) dst->data[i] = f->data[i];
                    __asm__ volatile("dmb" ::: "memory");
                    s->sniff_head = head + 1u;
                } else {
                    s->sniff_drops++;
                }
            }
            if (s->sniff_active && rej) return;
        }
        if (!s->telem_only && (f->id == 0x681u || f->id == 0x683u)) {
            uint32_t head = s->rx_head;
            if ((head - s->rx_tail) < RING_SIZE) {
                struct M30CanFrame *dst = &s->rx_ring[head & RING_MASK];
                dst->id = f->id;
                dst->is_ext = 0;
                dst->dlc = f->dlc;
                for (unsigned i = 0; i < 8; i++) dst->data[i] = f->data[i];
                __asm__ volatile("dmb" ::: "memory");
                s->rx_head = head + 1u;
                s->stat_rx_ddp++;
            }
            return;
        }
        if (!s->telem_only && f->id == 0x635u && f->dlc == 3u && f->data[1] == 0u && f->data[2] == 0u) {
            f->data[2] = scale_dimmer(s, f->data[0]);
            s->stat_dimmer_rw++;
        } else if (!s->telem_only && f->id == 0x5C1u && (f->dlc == 4u || f->dlc == 8u)) {
            uint8_t btn = f->data[0];
            if (s->audio_page_active && (btn == 0x22u || btn == 0x23u)) {
                f->data[0] = (btn == 0x22u) ? 0x02u : 0x03u;
                s->steering_translated_active = 1u;
                s->stat_mfl_rw++;
            } else if (btn == 0x00u && s->steering_translated_active) {
                s->steering_translated_active = 0u;
            }
        } else if (f->id == 0x35Bu && f->dlc >= 5u) {
            /* PQ35/46 mGW_Motor: GWM_KuehlmittelTemp = data[3] (0.75*raw - 48 C), err = data[4] bit 2 */
            uint8_t raw = f->data[3];
            uint8_t err = (f->data[4] >> 2) & 1u;
            if (!err && raw != 0u && raw != 0xFFu) {
                s->telem_coolant_raw = raw;
                s->telem_coolant_valid = 1u;
            } else {
                s->telem_coolant_valid = 0u;
            }
        } else if (f->id == 0x555u && f->dlc >= 8u) {
            /* PQ35/46 mMotor7: MO7_Oeltemperatur = data[7] (raw - 60 C), err = data[0] bit 4 */
            uint8_t raw = f->data[7];
            uint8_t err = (f->data[0] >> 4) & 1u;
            if (!err && raw != 0u && raw != 0xFFu) {
                s->telem_oil_raw = raw;
                s->telem_oil_valid = 1u;
            } else {
                s->telem_oil_valid = 0u;
            }
        } else if (f->id == 0x3C3u && f->dlc >= 2u) {
            /* PQ35/46 mLenkwinkel_1: LW1_Lenkradwinkel = bits 0..14 (0.04375 deg), sign = bit 15 */
            s->telem_steer_raw = (uint32_t)f->data[0] | ((uint32_t)f->data[1] << 8);
            s->telem_steer_valid = 1u;
        }
    }
    if (obj == 1u) return;
    ORIG_RX_DISPATCH(obj, f);
}

void tick_tx_hook(void) {
    ORIG_TICK();
    struct M30BridgeShm *s = shm_ptr();
    if (s->magic != SHM_MAGIC || !s->active) return;
    s->stat_ticks++;
    s->sniff_ready = 1u;
    if (s->telem_only) return;
    /* Pace DDP TX to 1 frame per 10 ms M30 tick so 100 kbps Mk5 Red MFD RX buffer never overflows. */
    if (s->tx_tail != s->tx_head) {
        uint32_t tail = s->tx_tail;
        struct M30CanFrame f = s->tx_ring[tail & RING_MASK];
        __asm__ volatile("dmb" ::: "memory");
        s->tx_tail = tail + 1u;
        if ((f.id == 0x680u || f.id == 0x682u) && f.is_ext == 0u && f.dlc <= 8u) {
            void *drv = GET_CAN_DRIVER();
            if (drv) {
                SEND_CAN_FRAME(drv, &f);
                s->stat_tx_ddp++;
            }
        }
    }
}
