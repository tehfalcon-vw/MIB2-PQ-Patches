"""Run only pinned P0478T Nav decoder prefixes in private Unicorn memory."""
import argparse
import hashlib
import struct
import subprocess
import tempfile
from pathlib import Path

from inspect_nav import inspect, isolated

# Object, entry, stop before dispatch to other services, prefix SHA-256.
DECODERS = {
    0x635: (0x80535ff0, 0x8046d33c, 0x8046d370,
            'b6ef76b4df7cfbc5fb75bc930668cc7b32ea54a455bd59946da2d0d9882ec358'),
    0x5c1: (0x80536774, 0x80461966, 0x804619ae,
            'f1e23241aeaee8a839eb6913cfb06528a0b99d4bd6af8acd5adfdc824ea836b8'),
}


def vectors():
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'vectors'
        subprocess.run(['clang++', '-std=c++17', str(Path(__file__).with_name('test.cpp')),
                        '-o', str(exe)], check=True)
        return subprocess.check_output([exe, '--vectors'], text=True).splitlines()


def replay(read, rows):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_PROT_ALL
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R0

    inspect(read)
    for ident, (obj, entry, stop, digest) in DECODERS.items():
        code = read(entry, stop-entry)
        vtable = int.from_bytes(read(obj, 4), 'little')
        if (hashlib.sha256(code).hexdigest() != digest or
                read(vtable+8, 4) != struct.pack('<I', entry+1) or
                read(obj+144, 4) != struct.pack('<I', obj+136)):
            raise ValueError('Decoder layout mismatch')
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.mem_map(entry & ~4095, 4096, UC_PROT_ALL)
        uc.mem_write(entry, code)
        uc.mem_map(obj & ~4095, 8192, 3)
        uc.mem_map(0x20000000, 4096, 3)
        count = 0
        for line in rows:
            key, size, *data = line.split()
            if int(key, 16) != ident:
                continue
            data = bytes(map(int, data))
            uc.mem_write(obj, read(obj, 148))
            uc.mem_write(obj+125, bytes([1, 0, int(size)]) + data)
            uc.mem_write(obj+136, b'\xff'*4)
            uc.reg_write(UC_ARM_REG_SP, 0x20001000)
            uc.reg_write(UC_ARM_REG_R0, obj)
            uc.emu_start(entry+1, stop, count=32)
            expected = (bytes([data[0] & 127, data[0] >> 7, data[2]]) if ident == 0x635
                        else bytes([data[3] & 15, data[3] >> 4, data[0], data[2] & 15]))
            if uc.reg_read(UC_ARM_REG_PC) != stop or uc.mem_read(obj+136, len(expected)) != expected:
                raise ValueError(f'Decoder mismatch at {line}')
            count += 1
        if count != (257 if ident == 0x635 else 4):
            raise ValueError('Missing test vectors')
        print(f'PASS {ident:03X} native decoder prefix x {count}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('physical', type=Path)
    args = parser.parse_args()
    isolated()
    rows = vectors()
    with args.physical.open('rb') as stream:
        def read(addr, n):
            if not 0x80400000 <= addr <= 0x80800000 - n:
                raise ValueError('Outside CarCom window')
            stream.seek(addr)
            return stream.read(n)
        replay(read, rows)
