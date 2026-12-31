#!/bin/sh
# Build the native J5 A8 QNX Neutrino 6.5 ARMv7 daemon (m30_bridge_j5)
# and the embedded 488-byte Cortex-M3 hook (m30_hook.bin).
set -eu
cd "$(dirname "$0")"
OUT="${1:-build}"
mkdir -p "$OUT"

# 1. Build freestanding Cortex-M3 Thumb-2 hook.
arm-none-eabi-gcc -mcpu=cortex-m3 -mthumb -Os -ffreestanding -nostdlib \
  -Wall -Wextra -Werror -T m30_hook.ld m30_hook.c -o "$OUT/m30_hook.elf"
arm-none-eabi-objcopy -O binary "$OUT/m30_hook.elf" "$OUT/m30_hook.bin"
test "$(wc -c < "$OUT/m30_hook.bin")" -le 4096

# 2. Embed m30_hook.bin as a C header.
python3 -c '
import sys
data = open(sys.argv[1], "rb").read()
with open(sys.argv[2], "w") as out:
    out.write("#pragma once\n#include <stdint.h>\nstatic const uint8_t M30_HOOK_BIN[] = {\n")
    for i in range(0, len(data), 16):
        out.write("  " + ", ".join(f"0x{b:02x}" for b in data[i:i+16]) + ",\n")
    out.write("};\n")
' "$OUT/m30_hook.bin" "$OUT/m30_hook_bin.h"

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
