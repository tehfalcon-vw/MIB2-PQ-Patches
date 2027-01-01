"""Add optional LegacyPQ (Mk5/Red MFD) install choices to an RC6+ Combined ZIP.

Follows the same pattern as Camera/optional.py:
- Adds PQLegacyPQ/ payload folder (m30_bridge_j5, mst2-legacy-can.jar, start/stop scripts,
  runHMI.block, bundles.block, MANIFEST).
- Adds two optional install entries directly in PQ_Patches (mst2-cluster-nav.esd):
    * Install + LegacyPQ (Mk5 Red MFD, keep camera)
    * Install + camera fix + LegacyPQ (Mk5 Red MFD)
- Updates pq_main.sh so Install validates PQLegacyPQ/MANIFEST + live J5 --check
  (auto-detecting P0478T-US, P0478T-EU-CN, or P0475T-RoA M30) before touching anything,
  installs LegacyPQ cleanly after activation, and Uninstall / Restore automatically
  removes LegacyPQ before PQ Patches' own restore.
"""
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_package

MENU = "custom/greenmenu/"
SCRIPTS = MENU + "scripts/"
MAIN = SCRIPTS + "pq_main.sh"
ESD = MENU + "mst2-cluster-nav.esd"

ESD_ANCHOR = b'''script
    value   sys 1 0x0100 "/tsd/etc/persistence/esd/scripts/pq_camera.sh"
    label   "Install + camera fix (mutes ParkPilot)"'''

ESD_REPLACEMENT = ESD_ANCHOR + b'''

keyValue
    value   String sys 0x00000000 0
    label   "All 6 profiles. Mk5 Red MFD, dimmer & MFL."
    poll    0

script
    value   sys 1 0x0100 "/tsd/etc/persistence/esd/scripts/pq_legacypq.sh"
    label   "Install + LegacyPQ (Mk5 Red MFD, keep camera)"

script
    value   sys 1 0x0100 "/tsd/etc/persistence/esd/scripts/pq_camera_legacypq.sh"
    label   "Install + camera fix + LegacyPQ (Mk5 Red MFD)"'''

SELECT_OLD = b'''camera=no
case "$action/$2" in
  install/camera) camera=yes ;;
  install/|diagnose/|restore/) ;;
  *) pq_abort "Invalid installer option." ;;
esac'''

SELECT_NEW = b'''camera=no
legacypq=no
case "$action/$2" in
  install/camera) camera=yes ;;
  install/legacypq) legacypq=yes ;;
  install/camera_legacypq) camera=yes; legacypq=yes ;;
  install/|diagnose/|restore/) ;;
  *) pq_abort "Invalid installer option." ;;
esac'''

PREFLIGHT_ANCHOR = b'if [ "$action" != restore ] && { [ -z "$wid" ]'
PREFLIGHT_INSERT = b'''if [ "$legacypq" = yes ]; then
  [ "$train" = "$expected_train" ] || pq_abort "Confirm the full firmware train for LegacyPQ."
  . "$scripts/lcan_common.sh"
  LPQ_SRC="$CARD/PQLegacyPQ"
  [ -d "$LPQ_SRC" ] && [ ! -L "$LPQ_SRC" ] || pq_abort "Check PQLegacyPQ SD folder."
  lcan_check_unit || pq_abort "LegacyPQ Bundle 59 preflight failed."
  lcan_verify_manifest "$LPQ_SRC" || pq_abort "PQLegacyPQ MANIFEST check failed."
  lcan_j5_check "$LPQ_SRC/m30_bridge_j5" || pq_abort "LegacyPQ J5 M30 check failed."
  progress "LegacyPQ | Mk5 Red MFD, dimmer & MFL"
fi
'''

RESTORE_ANCHOR = b'if [ "$action" = restore ]; then\n  undo'
RESTORE_NEW = b'''legacypq_remove() {
  . "$scripts/lcan_common.sh"
  if ! grep -q '>>> pq-legacy-can' "$HMI_SH" "$BUNDLES" 2>/dev/null &&
     [ ! -d "$LCAN_DIR" ] && [ ! -e "$LCAN_FLAG" ]; then
    return 0
  fi
  stage "Remove LegacyPQ (Mk5 Red MFD)"
  if [ -x "$LCAN_DIR/legacy_can_stop.sh" ]; then
    "$LCAN_DIR/legacy_can_stop.sh" >/dev/null 2>&1 || true
  elif [ -x /net/J5/tmp/m30_bridge_j5 ]; then
    on -f J5 /tmp/m30_bridge_j5 --uninstall >/dev/null 2>&1 || true
  fi
  rw=yes
  mcn_mount_rw || pq_abort "Cannot mount system to remove LegacyPQ."
  if grep -q '>>> pq-legacy-can' "$HMI_SH" 2>/dev/null; then
    lcan_rewrite "$HMI_SH" lcan_strip_block lcan_strip_block "$HMI_SH" || pq_abort "Could not clean LegacyPQ from runHMI.sh."
  fi
  if [ -e "$HMI_BAK" ] && grep -q '>>> pq-legacy-can' "$HMI_BAK" 2>/dev/null; then
    lcan_rewrite "$HMI_BAK" lcan_strip_block lcan_strip_block "$HMI_BAK" || true
  fi
  if grep -q '>>> pq-legacy-can' "$BUNDLES" 2>/dev/null; then
    lcan_rewrite "$BUNDLES" lcan_bundles_remove lcan_bundles_remove "$BUNDLES" || pq_abort "Could not clean LegacyPQ from bundles.properties."
  fi
  mcn_mount_ro || pq_abort "Could not remount ro after LegacyPQ removal."
  rw=no
  rm -rf "$LCAN_DIR" "$LCAN_FLAG" "$LCAN_CRASH" /net/J5/tmp/m30_bridge_j5 /net/J5/tmp/legacy_can.bap
}
legacypq_install() {
  stage "Install LegacyPQ (Mk5 Red MFD, dimmer & MFL)"
  mkdir -p "$LCAN_DIR" || return 1
  for lf in m30_bridge_j5 mst2-legacy-can.jar legacy_can_start.sh legacy_can_stop.sh; do
    cp "$LPQ_SRC/$lf" "$LCAN_DIR/$lf.new" && mv -f "$LCAN_DIR/$lf.new" "$LCAN_DIR/$lf" || return 1
  done
  chmod 755 "$LCAN_DIR/m30_bridge_j5" "$LCAN_DIR/legacy_can_start.sh" "$LCAN_DIR/legacy_can_stop.sh"
  chmod 644 "$LCAN_DIR/mst2-legacy-can.jar"
  echo 0 > "$LCAN_CRASH" && touch "$LCAN_FLAG" || return 1
  rw=yes
  mcn_mount_rw || return 1
  if ! lcan_rewrite "$HMI_SH" lcan_strip_block lcan_hmi_with_block "$LPQ_SRC/runHMI.block" "$HMI_SH"; then
    mcn_mount_ro; rw=no; return 1
  fi
  if [ -e "$HMI_BAK" ]; then
    lcan_rewrite "$HMI_BAK" lcan_strip_block lcan_hmi_with_block "$LPQ_SRC/runHMI.block" "$HMI_BAK" || true
  fi
  if ! lcan_rewrite "$BUNDLES" lcan_bundles_remove lcan_bundles_with_block "$LPQ_SRC/bundles.block" "$BUNDLES"; then
    lcan_rewrite "$HMI_SH" lcan_strip_block lcan_strip_block "$HMI_SH" || true
    mcn_mount_ro; rw=no; return 1
  fi
  mcn_mount_ro || { rw=no; return 1; }
  rw=no
  return 0
}
if [ "$action" = restore ]; then
  legacypq_remove
  undo'''

INSTALL_ANCHOR = b'wb_enable || { undo; pq_abort "Wireless activation failed."; }'
INSTALL_NEW = INSTALL_ANCHOR + b'''
if [ "$legacypq" = yes ]; then
  legacypq_install || { legacypq_remove; undo; pq_abort "LegacyPQ install failed and was rolled back."; }
fi'''

WORKER_OLD = b'for worker in mcn_common.sh pq_camera.sh pq_install.sh pq_main.sh'
WORKER_NEW = b'for worker in mcn_common.sh lcan_common.sh pq_camera.sh pq_camera_legacypq.sh pq_install.sh pq_legacypq.sh pq_main.sh'


def replace_once(data: bytes, old: bytes, new: bytes, label: str) -> bytes:
    if data.count(old) != 1:
        raise ValueError(f"Expected 1 occurrence of {label}, found {data.count(old)}")
    return data.replace(old, new, 1)


def combine(base_zip: Path, out_zip: Path) -> None:
    if not base_zip.is_file():
        raise FileNotFoundError(f"Base Combined ZIP not found: {base_zip}")
    if out_zip.exists():
        out_zip.unlink()

    with tempfile.TemporaryDirectory() as td:
        pkg_dir = Path(td) / "legacypq"
        build_package.build(pkg_dir)
        sd_dir = pkg_dir / "SD"

        with zipfile.ZipFile(base_zip, "r") as zin:
            files = {info.filename: zin.read(info) for info in zin.infolist() if not info.is_dir()}

        # 1. Patch PQ_Patches ESD and pq_main.sh with LegacyPQ optional installs + auto-restore.
        esd = replace_once(files[ESD], ESD_ANCHOR, ESD_REPLACEMENT, "ESD camera entry")
        esd = esd.replace(b"PQ Patches rc.6", b"PQ Patches rc.8").replace(b"PQ Patches rc.7", b"PQ Patches rc.8")
        files[ESD] = esd
        main = files[MAIN]
        main = replace_once(main, WORKER_OLD, WORKER_NEW, "worker list")
        main = replace_once(main, SELECT_OLD, SELECT_NEW, "option case")
        main = replace_once(main, PREFLIGHT_ANCHOR, PREFLIGHT_INSERT + PREFLIGHT_ANCHOR, "preflight anchor")
        main = replace_once(main, RESTORE_ANCHOR, RESTORE_NEW, "restore anchor")
        main = replace_once(main, INSTALL_ANCHOR, INSTALL_NEW, "install anchor")
        files[MAIN] = main

        # 2. Add LegacyPQ optional install wrapper scripts in PQ_Patches.
        files[SCRIPTS + "pq_legacypq.sh"] = b"#!/bin/ksh\nksh /tsd/etc/persistence/esd/scripts/pq_record.sh install legacypq\n"
        files[SCRIPTS + "pq_camera_legacypq.sh"] = b"#!/bin/ksh\nksh /tsd/etc/persistence/esd/scripts/pq_record.sh install camera_legacypq\n"

        # 3. Add PQLegacyPQ/ payload folder + shared helper + optional LegacyPQ status/diagnostics menu.
        payload_src = sd_dir / "custom/legacy-can"
        for p in sorted(payload_src.iterdir()):
            if p.is_file():
                files["PQLegacyPQ/" + p.name] = p.read_bytes()
        files[SCRIPTS + "lcan_common.sh"] = (sd_dir / "custom/greenmenu/scripts/lcan_common.sh").read_bytes()
        files[SCRIPTS + "lcan_status.sh"] = (sd_dir / "custom/greenmenu/scripts/lcan_status.sh").read_bytes()
        files[SCRIPTS + "lcan_test5s.sh"] = (sd_dir / "custom/greenmenu/scripts/lcan_test5s.sh").read_bytes()

        # Verify patched pq_main.sh syntax with sh -n.
        tmp_main = Path(td) / "pq_main.sh"
        tmp_main.write_bytes(files[MAIN])
        import subprocess
        subprocess.run(["sh", "-n", str(tmp_main)], check=True)

        # 4. Write combined ZIP.
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for name in sorted(files):
                zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
                mode = 0o755 if (name.endswith(".sh") or name.endswith("/m30_bridge_j5")) else 0o644
                zi.external_attr = (0o100000 | mode) << 16
                zout.writestr(zi, files[name])

    print(f"PASS built combined LegacyPQ release ZIP: {out_zip} ({len(files)} entries, {out_zip.stat().st_size} bytes)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 LegacyCAN/combine.py <base-combined.zip> <output-combined.zip>")
    combine(Path(sys.argv[1]), Path(sys.argv[2]))
