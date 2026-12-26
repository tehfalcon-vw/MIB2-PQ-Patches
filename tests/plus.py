"""Check the PLUS kit without loading firmware code. Optionally check a built ZIP."""
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import zipfile
import zlib

root = Path(__file__).resolve().parents[1]
port = root / "PLUS"
spec = json.loads((port / "manifest.json").read_text())
pkg = "custom/mst2-cluster-nav/"
card = zipfile.ZipFile(sys.argv[1]) if len(sys.argv) == 2 else None


def ck(data):
    return struct.pack("<II", zlib.crc32(data), len(data)).hex()


def verify(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Digest mismatch")


if not __debug__:
    raise SystemExit("Run without -O")
if card:
    nav = {line.split("  ", 1)[1][3:]: line.split("  ", 1)[0]
           for line in (root / "SHA256SUMS").read_text().splitlines() if "  SD/" in line}
    assert set(card.namelist()) == set(nav) | {"PQPlus/" + name for name in spec}
    for path, expected in nav.items():
        verify(card.read(path), expected)
    read = lambda path: card.read("PQPlus/" + path)
for name, info in spec.items():
    if "source" in info:
        delta = port / "patches" / (Path(name).name + ".bz2")
        verify(delta.read_bytes(), info["patch_sha256"])
        if info["source"].startswith("SD/"):
            verify((root / info["source"]).read_bytes(), info["input_sha256"])
    else:
        parent = port / "overlay" if info.get("overlay") else root / "SD"
        verify((parent / name).read_bytes(), info["sha256"])
    if card:
        verify(read(name), info["sha256"])

overlay = port / "overlay"
guard = (overlay / pkg / "runHMI.block").read_text()
common = (root / "SD" / "custom/greenmenu/scripts/mcn_common.sh").read_text()
profile = (overlay / "PQDots/profile1").read_bytes()
assert "PLUS-EXPERIMENTAL" in spec and ck(profile) in common
assert ck(guard.encode()) in common
assert ck((overlay / pkg / "MANIFEST").read_bytes()) in common
assert "9e2bce8ea0fd7c02" in guard and "adaa7431c4e68502" not in guard
assert len(profile.splitlines()) == 6
for row in profile.decode().splitlines()[1:]:
    target, old, asset, new = row.split()
    assert old in guard and new in guard
    if card:
        assert ck(read("PQDots/" + asset)) == new
if card:
    for line in read(pkg + "MANIFEST").decode().splitlines()[1:]:
        name, check = line.split()
        assert ck(read(pkg + name)) == check
    with zipfile.ZipFile(io.BytesIO(read("PQDots/stock.zip"))) as views:
        assert views.testzip() is None and len(views.namelist()) == 915
    with zipfile.ZipFile(io.BytesIO(read(pkg + "mst2-cluster-nav.jar"))) as classes:
        assert classes.testzip() is None
        assert "de/vw/mib/bap/mqbpq/navsd/functions/NavSDBindingFactoryNarNoNavi.class" in classes.namelist()
        assert b"RouteGuidanceStatus" in classes.read("mst2/clusternav/Datapool$1.class")
print("Verified PLUS patch kit" + (" and combined installer files" if card else ""))
