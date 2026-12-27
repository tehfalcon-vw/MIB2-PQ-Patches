"""Verify the two release assets as data without installing anything."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def verify(path, pins):
    with zipfile.ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(pins):
            raise ValueError('Unexpected, repeated or missing paths in '+str(path))
        for name, digest in pins.items():
            with archive.open(name) as item:
                h = hashlib.sha256()
                for chunk in iter(lambda: item.read(1024*1024), b''):
                    h.update(chunk)
                if h.hexdigest() != digest:
                    raise ValueError('Content mismatch for '+name)
    print(f'PASS {path} ({len(pins)} entries)')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 verify.py Combined.zip Emergency.zip')
    verify(sys.argv[1],json.loads(Path(__file__).with_name('release-pins.json').read_text()))
    verify(sys.argv[2],{name:hashlib.sha256(b'').hexdigest() for name in
                        ('mst2-cluster-nav-disable','pq0478-dots-restore')})
