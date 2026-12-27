"""Assemble the exact regional preview from verified inputs prepared offline."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent / 'PQ-Patches-1.0.0-rc.4-Combined.zip'
BASE_SHA256 = 'd17dfe0042bb34018f022b82992d6ccf66a49becbec8e6457ec35e023b247cfb'
RECEIVER = 'custom/mst2-cluster-nav/libext.google.gal.receiver.so'


def card_bytes(name, base):
    overlay = HERE / 'overlay' / name
    if overlay.is_file():
        return overlay.read_bytes()
    if not name.startswith('PQRegions/'):
        return base.read(name)
    _, profile, relative = name.split('/', 2)
    if relative.startswith('PQDots/'):
        return (Path(profile) / relative).read_bytes()
    if relative == RECEIVER:
        return (Path(profile) / 'receiver.so').read_bytes()
    # The projection JAR depends on NAV/PLUS. Shared libraries are pinned too.
    prefix = 'PQPlus/' if profile.endswith('-plus') else ''
    return base.read(prefix + relative)


def build():
    if hashlib.sha256(BASE.read_bytes()).hexdigest() != BASE_SHA256:
        raise ValueError('Expected the unmodified rc.4 combined ZIP')
    for script in (HERE / 'overlay/custom/greenmenu/scripts').glob('*.sh'):
        subprocess.run(['bash', '-n', script], check=True)
    pins = json.loads((HERE / 'pins.json').read_text())
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        output = Path(tmp) / 'preview.zip'
        with zipfile.ZipFile(BASE) as base, zipfile.ZipFile(output, 'w') as card:
            for name, expected in sorted(pins.items()):
                if Path(name).is_absolute() or '..' in Path(name).parts:
                    raise ValueError(name)
                data = card_bytes(name, base)
                if hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError(f'Unexpected content for {name}')
                card.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
        os.replace(output, 'preview.zip')


if __name__ == '__main__':
    build()
