"""Build and self-verify the optional US Nav P0478T Mk5/Red MFD package."""
import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def strip_stack_map_tables(raw: bytes) -> bytes:
    """Downgrade Java 8 classfile (v52) to J9 Foundation 1.1 (v48) and strip StackMapTable attributes."""
    if raw[:8] != bytes.fromhex("cafebabe00000034") or b"StringBuilder" in raw:
        raise ValueError("Incompatible J9 bytecode")
    pos = 8
    cp_count = struct.unpack_from(">H", raw, pos)[0]
    pos += 2
    utf8 = {}
    idx = 1
    while idx < cp_count:
        tag = raw[pos]
        pos += 1
        if tag == 1:
            n = struct.unpack_from(">H", raw, pos)[0]
            pos += 2
            utf8[idx] = raw[pos:pos + n]
            pos += n
        elif tag in (7, 8, 16):
            pos += 2
        elif tag in (3, 4, 9, 10, 11, 12, 18):
            pos += 4
        elif tag in (5, 6):
            pos += 8
            idx += 1
        elif tag == 15:
            pos += 3
        else:
            raise ValueError(f"Unsupported constant pool tag {tag}")
        idx += 1
    cp_end = pos

    def filter_attrs(buf: bytes, off: int, strip_code_nested: bool):
        count = struct.unpack_from(">H", buf, off)[0]
        off += 2
        kept = []
        for _ in range(count):
            name_idx, alen = struct.unpack_from(">HI", buf, off)
            off += 6
            abody = buf[off:off + alen]
            off += alen
            aname = utf8.get(name_idx, b"")
            if aname == b"StackMapTable":
                continue
            if strip_code_nested and aname == b"Code":
                code_len = struct.unpack_from(">I", abody, 4)[0]
                exc_off = 8 + code_len
                exc_cnt = struct.unpack_from(">H", abody, exc_off)[0]
                sub_off = exc_off + 2 + exc_cnt * 8
                new_sub, _ = filter_attrs(abody, sub_off, False)
                abody = abody[:sub_off] + new_sub
            kept.append(struct.pack(">HI", name_idx, len(abody)) + abody)
        return struct.pack(">H", len(kept)) + b"".join(kept), off

    out = bytearray(raw[:6] + b"\x00\x30" + raw[8:cp_end])
    # access_flags, this_class, super_class, interfaces_count
    iface_cnt = struct.unpack_from(">H", raw, pos + 6)[0]
    hdr_end = pos + 8 + iface_cnt * 2
    out.extend(raw[pos:hdr_end])
    pos = hdr_end
    for is_methods in (False, True):
        mcnt = struct.unpack_from(">H", raw, pos)[0]
        pos += 2
        out.extend(struct.pack(">H", mcnt))
        for _ in range(mcnt):
            out.extend(raw[pos:pos + 6])
            pos += 6
            new_attrs, pos = filter_attrs(raw, pos, is_methods)
            out.extend(new_attrs)
    new_cls_attrs, pos = filter_attrs(raw, pos, False)
    out.extend(new_cls_attrs)
    if pos != len(raw):
        raise ValueError("Trailing bytes in classfile")
    return bytes(out)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compile_j9_classes(out_dir: Path) -> None:
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        osgi = d / "org/osgi/framework"
        osgi.mkdir(parents=True)
        (osgi / "BundleContext.java").write_text(
            "package org.osgi.framework; public interface BundleContext {}"
        )
        (osgi / "BundleActivator.java").write_text(
            "package org.osgi.framework; public interface BundleActivator {"
            " void start(BundleContext c) throws Exception;"
            " void stop(BundleContext c) throws Exception; }"
        )
        subprocess.run(
            [
                "/opt/homebrew/opt/openjdk@21/bin/javac",
                "--release", "8", "-g:none", "-Xlint:-options",
                "-d", str(d),
                str(osgi / "BundleContext.java"),
                str(osgi / "BundleActivator.java"),
                str(HERE / "LegacyCanBapBridge.java"),
                str(HERE / "LegacyCanActivator.java"),
            ],
            check=True,
        )
        cls_out = out_dir / "classes/mst2/legacycan"
        cls_out.mkdir(parents=True, exist_ok=True)
        for name in ("LegacyCanBapBridge.class", "LegacyCanActivator.class"):
            raw = (d / "mst2/legacycan" / name).read_bytes()
            patched = strip_stack_map_tables(raw)
            (cls_out / name).write_bytes(patched)


def build(out_dir: Path) -> None:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    # 1. Build native J5 A8 QNX ARMv7 daemon (m30_bridge_j5) + 488 B M30 hook.
    with tempfile.TemporaryDirectory() as j5_tmp:
        subprocess.run(["sh", str(HERE / "build_j5.sh"), j5_tmp], check=True)
        shutil.copy2(Path(j5_tmp) / "m30_bridge_j5", out_dir / "m30_bridge_j5")

    # 2. Build J9 Foundation 1.1 OSGi classes.
    compile_j9_classes(out_dir)

    # 3. Copy and syntax-check QNX startup/stop scripts.
    for script in ("legacy_can_start.sh", "legacy_can_stop.sh"):
        dst = out_dir / script
        shutil.copy2(HERE / script, dst)
        dst.chmod(0o755)
        subprocess.run(["sh", "-n", str(dst)], check=True)

    # 4. Write SHA256SUMS manifest.
    files = sorted(p for p in out_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    lines = [f"{sha256_file(p)}  {p.relative_to(out_dir)}" for p in files]
    (out_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n")

    print(f"PASS built optional US Nav P0478T Mk5 package in {out_dir} ({len(files)} files)")


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "dist/PQ-LegacyCAN-US-P0478T-Nav"
    build(target)
