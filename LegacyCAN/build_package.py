"""Build and self-verify the standalone US Nav P0478T Mk5/Red MFD Green Menu SD installer."""
import gzip
import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
INSTALLER_SRC = HERE / "installer"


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


def gzip_trailer_hex(path: Path) -> str:
    """RFC 1952 8-byte trailer (CRC32 + ISIZE LE) matching on-unit lcan_sum()."""
    gz = gzip.compress(path.read_bytes(), compresslevel=1, mtime=0)
    return gz[-8:].hex()


def compile_j9_jar(jar_path: Path) -> None:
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
                str(HERE / "LegacyCanStandaloneActivator.java"),
            ],
            check=True,
        )
        names = (
            "LegacyCanBapBridge.class",
            "LegacyCanActivator.class",
            "LegacyCanStandaloneActivator.class",
        )
        manifest = b"Manifest-Version: 1.0\r\nCreated-By: LegacyCAN\r\n\r\n"
        with zipfile.ZipFile(jar_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zi = zipfile.ZipInfo("META-INF/MANIFEST.MF", (2026, 1, 1, 0, 0, 0))
            zf.writestr(zi, manifest)
            for name in names:
                raw = (d / "mst2/legacycan" / name).read_bytes()
                patched = strip_stack_map_tables(raw)
                ci = zipfile.ZipInfo(f"mst2/legacycan/{name}", (2026, 1, 1, 0, 0, 0))
                zf.writestr(ci, patched)


def verify_installer_roundtrip(sd_dir: Path) -> None:
    """Verify install/uninstall rewrite helpers preserve stock + mst2-cluster-nav Bundle 58 byte-for-byte."""
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        hmi = t / "runHMI.sh"
        bundles = t / "bundles.properties"
        orig_hmi = (
            "#!/bin/ksh\n"
            "VERSION=H29.319.93\n"
            'BOOTCLASSPATH="$IFSDIR/tsd.mibstd2.hmi.v2.jxe:$HMI/jar/base.jar"\n'
            "# >>> mst2-cluster-nav (US0478 extended audio and navigation)\n"
            "echo existing-mcn\n"
            "# <<< mst2-cluster-nav\n"
            "exec $J9 $BOOTCLASSPATH\n"
        )
        orig_bundles = (
            "Bundle.Startup.Lateload = 1,2,3,58\n"
            "# >>> mst2-cluster-nav\n"
            "Bundle.Name.58 = ClusterNav\n"
            "Bundle.Activator.58 = mst2.clusternav.Activator\n"
            "# <<< mst2-cluster-nav\n"
        )
        hmi.write_text(orig_hmi)
        bundles.write_text(orig_bundles)
        common = sd_dir / "custom/greenmenu/scripts/lcan_common.sh"
        hmi_blk = sd_dir / "custom/legacy-can/runHMI.block"
        bun_blk = sd_dir / "custom/legacy-can/bundles.block"
        script = f"""
set -e
. "{common}"
HMI_SH="{hmi}"
BUNDLES="{bundles}"
LCAN_TMP="{t}"
lcan_rewrite "$HMI_SH" lcan_strip_block lcan_hmi_with_block "{hmi_blk}" "$HMI_SH"
lcan_rewrite "$BUNDLES" lcan_bundles_remove lcan_bundles_with_block "{bun_blk}" "$BUNDLES"
grep -q '^# >>> pq-legacy-can$' "$HMI_SH"
grep -q '^# >>> mst2-cluster-nav' "$HMI_SH"
grep -q '^Bundle\\.Startup\\.Lateload = 59,1,2,3,58$' "$BUNDLES"
grep -q '^Bundle\\.Activator\\.59 = mst2\\.legacycan\\.LegacyCanStandaloneActivator$' "$BUNDLES"
grep -q '^Bundle\\.Activator\\.58 = mst2\\.clusternav\\.Activator$' "$BUNDLES"
lcan_rewrite "$HMI_SH" lcan_strip_block lcan_strip_block "$HMI_SH"
lcan_rewrite "$BUNDLES" lcan_bundles_remove lcan_bundles_remove "$BUNDLES"
"""
        subprocess.run(["/bin/ksh", "-c", script], check=True)
        if hmi.read_text() != orig_hmi:
            raise AssertionError("runHMI.sh round-trip mismatch")
        if bundles.read_text() != orig_bundles:
            raise AssertionError("bundles.properties round-trip mismatch")


def build(out_dir: Path) -> Path:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    sd_dir = out_dir / "SD"
    shutil.copytree(INSTALLER_SRC, sd_dir)

    payload_dir = sd_dir / "custom/legacy-can"
    payload_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build native J5 A8 QNX ARMv7 daemon (m30_bridge_j5) + embedded M30 hook.
    with tempfile.TemporaryDirectory() as j5_tmp:
        subprocess.run(["sh", str(HERE / "build_j5.sh"), j5_tmp], check=True)
        shutil.copy2(Path(j5_tmp) / "m30_bridge_j5", payload_dir / "m30_bridge_j5")
        (payload_dir / "m30_bridge_j5").chmod(0o755)

    # 2. Build J9 Foundation 1.1 OSGi JAR (v48, StackMapTable-stripped).
    compile_j9_jar(payload_dir / "mst2-legacy-can.jar")

    # 3. Copy QNX runtime start/stop scripts into payload and syntax-check all shell scripts.
    for script in ("legacy_can_start.sh", "legacy_can_stop.sh"):
        dst = payload_dir / script
        shutil.copy2(HERE / script, dst)
        dst.chmod(0o755)
    for sh_file in sorted(sd_dir.rglob("*.sh")):
        sh_file.chmod(0o755)
        subprocess.run(["sh", "-n", str(sh_file)], check=True)

    # 4. Write custom/legacy-can/MANIFEST (gzip trailer checksums for on-unit verification).
    manifest_files = sorted(
        p for p in payload_dir.iterdir() if p.is_file() and p.name != "MANIFEST"
    )
    (payload_dir / "MANIFEST").write_text(
        "\n".join(f"{gzip_trailer_hex(p)}  {p.name}" for p in manifest_files) + "\n"
    )

    # 5. Host-side round-trip verification with mock mst2-cluster-nav Bundle 58 present.
    verify_installer_roundtrip(sd_dir)

    # 6. Create standalone SD-card ZIP (extract directly to FAT32 Toolbox SD root).
    zip_path = out_dir / "PQ-LegacyCAN-US-P0478T-Test.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(sd_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(sd_dir).as_posix()
            zi = zipfile.ZipInfo(rel, (2026, 1, 1, 0, 0, 0))
            mode = 0o755 if (p.suffix == ".sh" or p.name == "m30_bridge_j5") else 0o644
            zi.external_attr = (0o100000 | mode) << 16
            zf.writestr(zi, p.read_bytes())

    # 7. Write SHA256SUMS for the ZIP and all SD files.
    all_files = [zip_path] + sorted(p for p in sd_dir.rglob("*") if p.is_file())
    lines = [f"{sha256_file(p)}  {p.relative_to(out_dir).as_posix()}" for p in all_files]
    (out_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n")

    print(f"PASS built standalone SD installer: {zip_path} ({zip_path.stat().st_size} bytes)")
    return zip_path


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "dist/PQ-LegacyCAN-US-P0478T-Test"
    build(target)
