"""Build and self-verify the standalone PQ VehicleSport (Bundle 57) + 10s CAN Sniffer SD installer."""
import gzip
import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEGACY_DIR = HERE.parent / "LegacyCAN"
INSTALLER_SRC = HERE / "installer"

sys.path.insert(0, str(HERE))
from build_jar import build_jar


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def gzip_trailer_hex(path: Path) -> str:
    gz = gzip.compress(path.read_bytes(), compresslevel=1, mtime=0)
    return gz[-8:].hex()


def verify_installer_roundtrip(sd_dir: Path) -> None:
    """Verify install/uninstall rewrite helpers preserve Bundle 58 + Bundle 59 byte-for-byte."""
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        hmi = t / "runHMI.sh"
        bundles = t / "bundles.properties"
        orig_hmi = (
            "#!/bin/ksh\n"
            "VERSION=H29.319.93\n"
            'BOOTCLASSPATH="$IFSDIR/tsd.mibstd2.hmi.v2.jxe:$HMI/jar/base.jar"\n'
            "# >>> pq-legacy-can\n"
            "echo existing-lcan\n"
            "# <<< pq-legacy-can\n"
            "# >>> mst2-cluster-nav (US0478 extended audio and navigation)\n"
            "echo existing-mcn\n"
            "# <<< mst2-cluster-nav\n"
            "exec $J9 $BOOTCLASSPATH\n"
        )
        orig_bundles = (
            "Bundle.Startup.Lateload = 59,1,2,3,58\n"
            "# >>> mst2-cluster-nav\n"
            "Bundle.Name.58 = ClusterNav\n"
            "Bundle.Activator.58 = mst2.clusternav.Activator\n"
            "# <<< mst2-cluster-nav\n"
            "# >>> pq-legacy-can\n"
            "Bundle.Name.59 = LegacyCan\n"
            "Bundle.Activator.59 = mst2.legacycan.LegacyCanStandaloneActivator\n"
            "# <<< pq-legacy-can\n"
        )
        hmi.write_text(orig_hmi)
        bundles.write_text(orig_bundles)
        common = sd_dir / "custom/greenmenu/scripts/vsport_common.sh"
        hmi_blk = sd_dir / "custom/vehicle-sport/runHMI.block"
        bun_blk = sd_dir / "custom/vehicle-sport/bundles.block"
        script = f"""
set -e
. "{common}"
HMI_SH="{hmi}"
BUNDLES="{bundles}"
VSPORT_TMP="{t}"
vsport_rewrite "$HMI_SH" vsport_hmi_with_block "{hmi_blk}" "$HMI_SH"
vsport_rewrite "$BUNDLES" vsport_bundles_with_block "{bun_blk}" "$BUNDLES"
grep -q '^# >>> pq-vehicle-sport$' "$HMI_SH"
grep -q '^# >>> pq-legacy-can$' "$HMI_SH"
grep -q '^# >>> mst2-cluster-nav' "$HMI_SH"
grep -q '^Bundle\\.Startup\\.Lateload = 57,59,1,2,3,58$' "$BUNDLES"
grep -q '^Bundle\\.Activator\\.57 = mst2\\.pqsport\\.PqSportActivator$' "$BUNDLES"
grep -q '^Bundle\\.Activator\\.58 = mst2\\.clusternav\\.Activator$' "$BUNDLES"
grep -q '^Bundle\\.Activator\\.59 = mst2\\.legacycan\\.LegacyCanStandaloneActivator$' "$BUNDLES"
vsport_rewrite "$HMI_SH" vsport_strip_block "$HMI_SH"
vsport_rewrite "$BUNDLES" vsport_bundles_remove "$BUNDLES"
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

    payload_dir = sd_dir / "custom/vehicle-sport"
    payload_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build J9 Foundation 1.1 OSGi JAR (Bundle 57, v48, StackMapTable-stripped).
    build_jar(payload_dir / "mst2-pq-sport.jar")

    # 2. Build J5 A8 QNX binary with 10s CAN sniffer (--sniff-ms=10000).
    with tempfile.TemporaryDirectory() as j5_tmp:
        subprocess.run(["sh", str(LEGACY_DIR / "build_j5.sh"), j5_tmp], check=True)
        shutil.copy2(Path(j5_tmp) / "m30_bridge_j5", payload_dir / "m30_bridge_j5")
        (payload_dir / "m30_bridge_j5").chmod(0o755)

    # 3. Syntax-check all shell scripts.
    for sh_file in sorted(sd_dir.rglob("*.sh")):
        sh_file.chmod(0o755)
        subprocess.run(["sh", "-n", str(sh_file)], check=True)

    # 4. Write custom/vehicle-sport/MANIFEST.
    manifest_files = sorted(
        p for p in payload_dir.iterdir() if p.is_file() and p.name != "MANIFEST"
    )
    (payload_dir / "MANIFEST").write_text(
        "\n".join(f"{gzip_trailer_hex(p)}  {p.name}" for p in manifest_files) + "\n"
    )

    # 5. Host-side round-trip verification with mock Bundle 58 + Bundle 59 present.
    verify_installer_roundtrip(sd_dir)

    # 6. Create standalone SD-card ZIP.
    zip_path = out_dir / "PQ-VehicleSport-Test.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(sd_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(sd_dir).as_posix()
            zi = zipfile.ZipInfo(rel, (2026, 1, 1, 0, 0, 0))
            mode = 0o755 if (p.suffix == ".sh" or p.name == "m30_bridge_j5") else 0o644
            zi.external_attr = (0o100000 | mode) << 16
            zf.writestr(zi, p.read_bytes())

    all_files = [zip_path] + sorted(p for p in sd_dir.rglob("*") if p.is_file())
    lines = [f"{sha256_file(p)}  {p.relative_to(out_dir).as_posix()}" for p in all_files]
    (out_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n")

    print(f"PASS built standalone VehicleSport SD installer: {zip_path} ({zip_path.stat().st_size} bytes)")
    return zip_path


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "dist/PQ-VehicleSport-Test"
    build(target)
