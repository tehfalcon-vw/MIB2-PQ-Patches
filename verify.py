"""Offline integrity check. Only reads the packaged data."""
from pathlib import Path
import hashlib
import struct
import zlib
import zipfile

root = Path(__file__).resolve().parent
sd = root / "SD"
base = sd / "custom/mst2-cluster-nav"
scripts = sd / "custom/greenmenu/scripts"
common = (scripts / "mcn_common.sh").read_text()
dots = sd / "PQDots"

def require(ok, name):
    if not ok:
        raise SystemExit(f"Verification failed for {name}")

def fingerprint(path):
    data = path.read_bytes()
    return struct.pack("<II", zlib.crc32(data), len(data)).hex()

expected = set()
for line in (root / "SHA256SUMS").read_text().splitlines():
    digest, name = line.split("  ", 1)
    path = root / name
    require(path.is_file() and not path.is_symlink(), name)
    require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, name)
    expected.add(path)
actual = {p for folder in (sd, root / "Emergency") for p in folder.rglob("*") if p.is_file()}
require(actual == expected, actual ^ expected)
manifest = base / "MANIFEST"
require("PQ_MANIFEST=" + fingerprint(manifest) in common, manifest)
for row in manifest.read_text().splitlines()[1:]:
    name, value = row.split()
    require(fingerprint(base / name) == value, name)
require(fingerprint(base / "runHMI.block") in common, "startup guard")
for i in (1, 2):
    profile = dots / f"profile{i}"
    require(f"PQ{i}=" + fingerprint(profile) in common, profile)
    rows = profile.read_text().splitlines()[1:]
    require(len(rows) == 5, profile)
    for row in rows:
        target, original, asset, value = row.split()
        require(fingerprint(dots / asset) == value, asset)
    require(target == "configurationmanager.res", target)
    for file in (base / "runHMI.block", scripts / "pq_dots.sh"):
        require(all(x in file.read_text() for x in (original, value)), file)
for archive in (dots / "stock.zip", base / "mst2-cluster-nav.jar"):
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None, archive)
print(f"Verified {len(expected)} files, both CN profiles and startup guard.")
