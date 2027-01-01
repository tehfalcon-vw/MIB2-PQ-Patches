#!/bin/sh
# Build the native J5 A8 QNX Neutrino 6.5 ARMv7 daemon (m30_bridge_j5)
# and the embedded 488-byte Cortex-M3 hook (m30_hook.bin).
set -eu
cd "$(dirname "$0")"
OUT="${1:-build}"
mkdir -p "$OUT"

# 1. Build freestanding Cortex-M3 Thumb-2 hooks for all 3 M30 address profiles
#    (P0478T-US, P0478T-EU-CN, P0475T-RoA).
build_hook() {
  name="$1"; shift
  arm-none-eabi-gcc -mcpu=cortex-m3 -mthumb -Os -ffreestanding -nostdlib \
    -Wall -Wextra -Werror "$@" -T m30_hook.ld m30_hook.c -o "$OUT/m30_hook_${name}.elf"
  arm-none-eabi-objcopy -O binary "$OUT/m30_hook_${name}.elf" "$OUT/m30_hook_${name}.bin"
  test "$(wc -c < "$OUT/m30_hook_${name}.bin")" -le 4096
}

build_hook us \
  -DORIG_RX_FILTER_ADDR=0x80439341u \
  -DORIG_RX_DISPATCH_ADDR=0x80405d05u \
  -DORIG_TICK_ADDR=0x8044eb79u \
  -DGET_CAN_DRIVER_ADDR=0x80467029u \
  -DSEND_CAN_FRAME_ADDR=0x80488587u

build_hook eucn \
  -DORIG_RX_FILTER_ADDR=0x8043918du \
  -DORIG_RX_DISPATCH_ADDR=0x80405b75u \
  -DORIG_TICK_ADDR=0x8044e9c5u \
  -DGET_CAN_DRIVER_ADDR=0x80466e75u \
  -DSEND_CAN_FRAME_ADDR=0x804883d3u

build_hook roa \
  -DORIG_RX_FILTER_ADDR=0x804391edu \
  -DORIG_RX_DISPATCH_ADDR=0x80405bd1u \
  -DORIG_TICK_ADDR=0x8044ea25u \
  -DGET_CAN_DRIVER_ADDR=0x80466ed5u \
  -DSEND_CAN_FRAME_ADDR=0x80488433u

cp "$OUT/m30_hook_us.bin" "$OUT/m30_hook.bin"

# 2. Embed all 3 m30_hook_*.bin blobs as a C header (order matches m30_bridge::PROFILES).
python3 -c '
import sys
out_path = sys.argv[1]
blobs = [("M30_HOOK_US_BIN", sys.argv[2]), ("M30_HOOK_EUCN_BIN", sys.argv[3]), ("M30_HOOK_ROA_BIN", sys.argv[4])]
with open(out_path, "w") as out:
    out.write("#pragma once\n#include <stdint.h>\n")
    for sym, path in blobs:
        data = open(path, "rb").read()
        out.write(f"static const uint8_t {sym}[] = {{\n")
        for i in range(0, len(data), 16):
            out.write("  " + ", ".join(f"0x{b:02x}" for b in data[i:i+16]) + ",\n")
        out.write("};\n")
    out.write("struct M30HookBlob { const uint8_t *data; unsigned len; };\n")
    out.write("static const M30HookBlob M30_HOOK_BINS[3] = {\n")
    for sym, _ in blobs:
        out.write(f"  {{{sym}, sizeof({sym})}},\n")
    out.write("};\n")
' "$OUT/m30_hook_bin.h" "$OUT/m30_hook_us.bin" "$OUT/m30_hook_eucn.bin" "$OUT/m30_hook_roa.bin"

# 3. Build link-time QNX libc.so.3 stub (SONAME=libc.so.3) and minimal freestanding headers.
arm-none-eabi-gcc -march=armv7-a -marm -mfloat-abi=soft -fPIC -shared \
  -nostdlib -Wl,-soname,libc.so.3 -o "$OUT/libc.so.3" qnx_libc_stub.c

mkdir -p "$OUT/qnx_inc"
cat >"$OUT/qnx_inc/stdint.h" <<'EOF'
#pragma once
typedef signed char int8_t;
typedef unsigned char uint8_t;
typedef signed short int16_t;
typedef unsigned short uint16_t;
typedef signed int int32_t;
typedef unsigned int uint32_t;
typedef signed long long int64_t;
typedef unsigned long long uint64_t;
typedef unsigned int size_t;
typedef int ptrdiff_t;
typedef unsigned int uintptr_t;
EOF
cat >"$OUT/qnx_inc/cstdint" <<'EOF'
#pragma once
#include <stdint.h>
EOF
cat >"$OUT/qnx_inc/cstring" <<'EOF'
#pragma once
#include <string.h>
EOF
cat >"$OUT/qnx_inc/stddef.h" <<'EOF'
#pragma once
#include <stdint.h>
#ifndef NULL
#define NULL 0
#endif
EOF
cat >"$OUT/qnx_inc/string.h" <<'EOF'
#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int strcmp(const char *, const char *);
int strncmp(const char *, const char *, size_t);
size_t strlen(const char *);
void *memcpy(void *, const void *, size_t);
void *memset(void *, int, size_t);
void *memmove(void *, const void *, size_t);
char *strchr(const char *, int);
#ifdef __cplusplus
}
#endif
EOF
cat >"$OUT/qnx_inc/stdio.h" <<'EOF'
#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int puts(const char *);
int snprintf(char *, size_t, const char *, ...);
#ifdef __cplusplus
}
#endif
EOF
cat >"$OUT/qnx_inc/ctype.h" <<'EOF'
#pragma once
#ifdef __cplusplus
extern "C" {
#endif
int toupper(int);
int isprint(int);
int isdigit(int);
int isspace(int);
#ifdef __cplusplus
}
#endif
EOF

# 4. Assemble QNX crt1 and compile m30_bridge_j5.cpp (no libstdc++ / exceptions / RTTI).
arm-none-eabi-as -march=armv7-a -mfloat-abi=soft qnx_crt1.S -o "$OUT/qnx_crt1.o"
arm-none-eabi-g++ -march=armv7-a -marm -mfloat-abi=soft -std=c++17 -Os \
  -ffreestanding -nostdinc -nostdinc++ \
  -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-use-cxa-atexit \
  -ffunction-sections -fdata-sections -Wall -Wextra -Werror \
  -I"$OUT/qnx_inc" -I. -I"$OUT" -c m30_bridge_j5.cpp -o "$OUT/m30_bridge_j5.o"

# 5. Link QNX Neutrino 6.5 ARMv7 dynamic ELF (interpreter=/usr/lib/ldqnx.so.2).
LIBGCC=$(arm-none-eabi-gcc -march=armv7-a -marm -mfloat-abi=soft -print-libgcc-file-name)
arm-none-eabi-ld --dynamic-linker=/usr/lib/ldqnx.so.2 --gc-sections \
  -Ttext=0x00100000 -e _start \
  "$OUT/qnx_crt1.o" "$OUT/m30_bridge_j5.o" \
  "$LIBGCC" -L"$OUT" -l:libc.so.3 \
  -o "$OUT/m30_bridge_j5"

arm-none-eabi-readelf -h -d "$OUT/m30_bridge_j5" | grep -E 'Machine:|Entry|NEEDED|INTERP|Type:'
ls -la "$OUT/m30_hook.bin" "$OUT/m30_bridge_j5"
