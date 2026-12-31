"""Offline US P0478T Nav J5 layout check. Reads only a saved physical file."""
import argparse
import socket
import struct
from pathlib import Path


def isolated():
    for host in ('127.0.0.1', '192.0.2.1'):
        try:
            with socket.create_connection((host, 9), timeout=1):
                pass
        except PermissionError:
            continue
        except OSError:
            pass
        raise SystemExit("Network denial not verified")


def inspect(read):
    def word(addr):
        return struct.unpack('<I', read(addr, 4))[0]

    def require(ok):
        if not ok:
            raise ValueError("Unknown layout or incomplete P0478T Nav capture")

    # Follow object -> vtable prefix -> typeinfo -> mangled type name.
    for obj, signal, ident in [(0x80535ff0, b'mDimmung', 0x635),
                               (0x80536774, b'mMFL_Tasten', 0x5c1)]:
        vtable = word(obj)
        info = word(vtable - 4)
        name = read(word(info + 4), 192).split(b'\0')[0]
        require(b'ReceptionElementCan_VW_PQ_' + signal + b'I' in name)
        require(word(obj + 64) == ident)
        print(f'{signal.decode()} receiver 0x{ident:03X}')
    # Only the observed monotonic section covering both DDP reply IDs.
    ids = []
    for addr in range(0x80522f04, 0x80523048, 12):
        ident, kind, ptr = struct.unpack('<III', read(addr, 12))
        require(kind == 1 and 0x80400000 <= ptr < 0x80580000)
        require(not ids or ids[-1] < ident)
        ids.append(ident)
    require(ids[0] == 0x5c1 and ids[-1] == 0x773 and 0x635 in ids)
    for reply in (0x681, 0x683):
        print(f'0x{reply:03X} in observed table: {reply in ids}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('physical', type=Path)
    args = parser.parse_args()
    isolated()
    with args.physical.open('rb') as stream:
        def read(addr, n):
            if not 0x80400000 <= addr <= 0x80800000 - n:
                raise ValueError('Outside CarCom window')
            stream.seek(addr)
            data = stream.read(n)
            if len(data) != n:
                raise ValueError('Short capture')
            return data
        inspect(read)
