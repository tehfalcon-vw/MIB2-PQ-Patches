"""Prepare a combined NAV and experimental PLUS installer from the local 0478T update."""
import argparse
import bz2
import hashlib
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tarfile
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
HMI = "cpuplus_hmipq_NAR_stdPQ_stdPlus_vw_20_default.tar.gz"
SAL = "cpuplus_sal_20_default.tar.gz"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def archive(firmware, name):
    if firmware.is_dir():
        files = list(firmware.rglob(name))
        require(len(files) == 1, f"Expected one {name} under {firmware}")
        return files[0].read_bytes()
    tool = shutil.which("7zz") or shutil.which("7z")
    require(tool and firmware.is_file(), "Provide an extracted update directory or a .7z file with 7zz or 7z installed.")
    return subprocess.check_output([tool, "e", "-so", "-r", str(firmware), name])


def read_inputs(firmware, entries):
    needed = {r["source"] for r in entries.values() if r.get("source", "").startswith("tsd/")}
    inputs = {}
    for name in [HMI, SAL]:
        with tarfile.open(fileobj=io.BytesIO(archive(firmware, name)), mode="r:gz") as f:
            for item in f:
                if item.name in needed:
                    require(item.isfile() and item.name not in inputs and item.size < 50000000,
                            "Invalid or repeated archive member")
                    inputs[item.name] = f.extractfile(item).read()
    require(needed == set(inputs), "Missing PLUS resources. Use the complete US PQ 0478T firmware.")
    return inputs


def apply_delta(source, patch):
    # A record replaces source[i:u] with v-j bytes XORed against that slice.
    data = bz2.decompress(patch)
    out = bytearray()
    pos = previous = 0
    while pos < len(data):
        i, u, j, v = struct.unpack_from("<IIII", data, pos)
        pos += 16
        size = v - j
        require(previous <= i <= u <= len(source) and 0 <= size <= len(data) - pos, "Invalid delta range")
        out.extend(source[previous:i])
        require(j == len(out), "Unexpected delta offset")
        old = int.from_bytes(source[i:min(i + size, u)], "little")
        diff = int.from_bytes(data[pos:pos + size], "little")
        out.extend((old ^ diff).to_bytes(size, "little"))
        previous = u
        pos += size
    out.extend(source[previous:])
    return bytes(out)


def build(firmware, output):
    require(not output.exists(), f"Choose a new output path. Already exists: {output}")
    entries = json.loads((HERE / "manifest.json").read_text())
    inputs = read_inputs(firmware, entries)
    nav = {}
    for line in (HERE.parent / "SHA256SUMS").read_text().splitlines():
        checksum, name = line.split("  ", 1)
        if name.startswith("SD/"):
            nav[name[3:]] = {"sha256": checksum}
    entries = {**nav, **{"PQPlus/" + k: v for k, v in entries.items()}}
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        temp = Path(staging) / "card.zip"
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as card:
            for name, record in entries.items():
                require(not Path(name).is_absolute() and ".." not in Path(name).parts, "Invalid card path")
                if "source" in record:
                    source = record["source"]
                    data = inputs[source] if source in inputs else (HERE.parent / source).read_bytes()
                    require(digest(data) == record["input_sha256"], f"Wrong input: {source}")
                    patch = (HERE / "patches" / (Path(name).name + ".bz2")).read_bytes()
                    require(digest(patch) == record["patch_sha256"], f"Corrupt delta: {name}")
                    data = apply_delta(data, patch)
                else:
                    folder = HERE / "overlay" if record.get("overlay") else HERE.parent / "SD"
                    data = (folder / name.removeprefix("PQPlus/")).read_bytes()
                require(digest(data) == record["sha256"], f"Unexpected output: {name}")
                zi = zipfile.ZipInfo(name)
                zi.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
                zi.compress_type = zipfile.ZIP_DEFLATED
                card.writestr(zi, data)
        with zipfile.ZipFile(temp) as check:
            require(set(check.namelist()) == set(entries) and check.testzip() is None, "ZIP verification failed")
        with temp.open("rb") as src, output.open("xb") as dest:
            shutil.copyfileobj(src, dest)
    print(f"Verified {len(entries)} files. NAV + PLUS EXPERIMENTAL, no hardware validation. {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path, help="Local MST2_US_VW_PQ_P0478T update folder or .7z archive")
    parser.add_argument("output", type=Path, help="New installer ZIP, outside the repository")
    args = parser.parse_args()
    build(args.firmware.resolve(), args.output.absolute())
