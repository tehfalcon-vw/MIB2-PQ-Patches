"""Build the RC9 all-in-one Combined ZIP from the RC6 base Combined ZIP.

Integrates:
1. Standard Vehicle Menu + Sport Monitor + Offroad + Driving Data + passive live
   CAN Coolant Temp (0x35B) / Oil Temp (0x555) / Steering Angle (0x3C3) telemetry
   (Bundle 57 + m30_bridge_j5 --telem-only) across all 6 profiles.
2. Optional LegacyPQ (Mk5 Red MFD, dimmer & MFL, Bundle 59 + full m30_bridge_j5)
   across all 6 profiles (P0478T-US, P0478T-EU-CN, P0475T-RoA).
3. Overnight deep-sleep / Lateload fixes across all 10 runHMI.block files
   (cold-boot MCN_NOW < MCN_T RTC guard) and always-on-BOOTCLASSPATH for Bundles 57/59.
4. Same-size MIBHMI.jxe support (e.g. MIB2 Toolbox in-place VIM/popup patches) in
   mcn_check_firmware and all 10 runHMI.block CN-dots recovery guards, keeping
   strict CRC32+size checks on all 9 native binaries.
"""
import importlib.util
import re
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
VSPORT_DIR = REPO / "VehicleSport"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


legacy_build = _load_module("legacy_build_package", HERE / "build_package.py")
vsport_build = _load_module("vsport_build_package", VSPORT_DIR / "build_package.py")

MENU = "custom/greenmenu/"
SCRIPTS = MENU + "scripts/"
MAIN = SCRIPTS + "pq_main.sh"
COMMON = SCRIPTS + "mcn_common.sh"
DOTS = SCRIPTS + "pq_dots.sh"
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
PREFLIGHT_OLD_WB_LINE = b'if [ "$action" != restore ] && { [ -z "$wid" ] || ! owned; }; then'
PREFLIGHT_NEW_WB_LINE = b'''pq_strip_all_hmi() (
  . "$scripts/lcan_common.sh"
  . "$scripts/vsport_common.sh"
  lcan_strip_block "$1" > "$MCN_TMP/pq_u1.$$" &&
    vsport_strip_block "$MCN_TMP/pq_u1.$$" > "$MCN_TMP/pq_u2.$$" &&
    mcn_strip_block "$MCN_TMP/pq_u2.$$"
  rc=$?
  rm -f "$MCN_TMP/pq_u1.$$" "$MCN_TMP/pq_u2.$$"
  exit $rc
)
pq_strip_all_bundles() (
  . "$scripts/lcan_common.sh"
  lcan_bundles_remove "$1" > "$MCN_TMP/pq_b1.$$" || { rm -f "$MCN_TMP/pq_b1.$$"; exit 1; }
  . "$scripts/vsport_common.sh"
  vsport_bundles_remove "$MCN_TMP/pq_b1.$$" > "$MCN_TMP/pq_b2.$$" || { rm -f "$MCN_TMP/pq_b1.$$" "$MCN_TMP/pq_b2.$$"; exit 1; }
  mcn_bundles_remove "$MCN_TMP/pq_b2.$$"
  rc=$?
  rm -f "$MCN_TMP/pq_b1.$$" "$MCN_TMP/pq_b2.$$"
  exit $rc
)
pq_can_upgrade() {
  [ -f "$MCN/pq-owner" ] && [ ! -L "$MCN/pq-owner" ] && [ ! -e "$MCN/installing" ] && [ ! -e "$MCN/upgrade-pre" ] || return 1
  for bf in cpu.conf runHMI.sh bundles.properties; do
    [ -s "$BACK/$bf" ] && [ ! -L "$BACK/$bf" ] || return 1
  done
  if [ -e "$HMI_BAK" ] || [ -e "$BACK/runHMI.sh.bak" ]; then
    [ -s "$BACK/runHMI.sh.bak" ] && [ ! -L "$BACK/runHMI.sh.bak" ] || return 1
  fi
  mcn_unpreload_conf "$CPU_CONF" > "$MCN_TMP/pq_uc.$$" && cmp -s "$MCN_TMP/pq_uc.$$" "$BACK/cpu.conf" || { rm -f "$MCN_TMP/pq_uc.$$"; return 1; }
  rm -f "$MCN_TMP/pq_uc.$$"
  pq_strip_all_hmi "$HMI_SH" > "$MCN_TMP/pq_uh.$$" && cmp -s "$MCN_TMP/pq_uh.$$" "$BACK/runHMI.sh" || { rm -f "$MCN_TMP/pq_uh.$$"; return 1; }
  rm -f "$MCN_TMP/pq_uh.$$"
  pq_strip_all_bundles "$BUNDLES" > "$MCN_TMP/pq_ub.$$" && cmp -s "$MCN_TMP/pq_ub.$$" "$BACK/bundles.properties" || { rm -f "$MCN_TMP/pq_ub.$$"; return 1; }
  rm -f "$MCN_TMP/pq_ub.$$"
  if [ -e "$HMI_BAK" ]; then
    pq_strip_all_hmi "$HMI_BAK" > "$MCN_TMP/pq_uk.$$" && cmp -s "$MCN_TMP/pq_uk.$$" "$BACK/runHMI.sh.bak" || { rm -f "$MCN_TMP/pq_uk.$$"; return 1; }
    rm -f "$MCN_TMP/pq_uk.$$"
  fi
  if [ -n "$wid" ]; then
    wb_file "$wmarker" && [ "$(cat "$wmarker")" = "$wid" ] && [ -d "$wd" ] &&
      wb_file "$wb/current" && cmp -s "$wb/current" "$wmarker" &&
      wb_file "$wb/mode" && [ "$(cat "$wb/mode")" = normal ] && wb_configs active >/dev/null 2>&1 || return 1
    for wn in $wruntime; do
      [ "$wn" = pq.owner ] && continue
      wb_file "$wd/$wn" && cmp -s "$wd/$wn" "$ws/$wn" || return 1
    done
    for wn in run.sh select.sh wirelessadapter.waa wirelessadapter.restore sal.waa; do
      [ -x "$wd/$wn" ] || return 1
    done
  fi
  ! mcn_navignore_lines >/dev/null 2>&1 || return 1
  return 0
}
pq_verify_stock_backups() {
  for bf in cpu.conf runHMI.sh bundles.properties; do
    [ -s "$BACK/$bf" ] && [ ! -L "$BACK/$bf" ] || return 1
  done
  if [ -e "$HMI_BAK" ] || [ -e "$BACK/runHMI.sh.bak" ]; then
    [ -s "$BACK/runHMI.sh.bak" ] && [ ! -L "$BACK/runHMI.sh.bak" ] || return 1
  fi
  mcn_unpreload_conf "$CPU_CONF" > "$MCN_TMP/pq_vc.$$" && cmp -s "$MCN_TMP/pq_vc.$$" "$BACK/cpu.conf" || { rm -f "$MCN_TMP/pq_vc.$$"; return 1; }
  rm -f "$MCN_TMP/pq_vc.$$"
  pq_strip_all_hmi "$HMI_SH" > "$MCN_TMP/pq_vh.$$" && cmp -s "$MCN_TMP/pq_vh.$$" "$BACK/runHMI.sh" || { rm -f "$MCN_TMP/pq_vh.$$"; return 1; }
  rm -f "$MCN_TMP/pq_vh.$$"
  pq_strip_all_bundles "$BUNDLES" > "$MCN_TMP/pq_vb.$$" && cmp -s "$MCN_TMP/pq_vb.$$" "$BACK/bundles.properties" || { rm -f "$MCN_TMP/pq_vb.$$"; return 1; }
  rm -f "$MCN_TMP/pq_vb.$$"
  if [ -e "$HMI_BAK" ]; then
    pq_strip_all_hmi "$HMI_BAK" > "$MCN_TMP/pq_vk.$$" && cmp -s "$MCN_TMP/pq_vk.$$" "$BACK/runHMI.sh.bak" || { rm -f "$MCN_TMP/pq_vk.$$"; return 1; }
    rm -f "$MCN_TMP/pq_vk.$$"
  fi
  return 0
}
if [ "$action" = install ]; then
  . "$scripts/vsport_common.sh"
  VSP_SRC="$CARD/PQVehicleSport"
  [ -d "$VSP_SRC" ] && [ ! -L "$VSP_SRC" ] || pq_abort "Check PQVehicleSport SD folder."
  vsport_check_unit || pq_abort "VehicleSport Bundle 57 preflight failed."
  vsport_verify_manifest "$VSP_SRC" || pq_abort "PQVehicleSport MANIFEST check failed."
  progress "Vehicle Menu + Sport + Offroad + live Coolant/Steer CAN"
fi
if [ "$legacypq" = yes ]; then
  [ "$train" = "$expected_train" ] || pq_abort "Confirm the full firmware train for LegacyPQ."
  . "$scripts/lcan_common.sh"
  LPQ_SRC="$CARD/PQLegacyPQ"
  [ -d "$LPQ_SRC" ] && [ ! -L "$LPQ_SRC" ] || pq_abort "Check PQLegacyPQ SD folder."
  lcan_check_unit || pq_abort "LegacyPQ Bundle 59 preflight failed."
  lcan_verify_manifest "$LPQ_SRC" || pq_abort "PQLegacyPQ MANIFEST check failed."
  lcan_j5_check "$LPQ_SRC/m30_bridge_j5" || pq_abort "LegacyPQ J5 M30 check failed."
  progress "LegacyPQ | Mk5 Red MFD, dimmer & MFL"
fi
if [ "$action" != restore ] && { [ -z "$wid" ] || { ! owned && ! pq_can_upgrade; }; }; then'''

REPORT_ELSE_OLD = b'''  else
    fresh
    echo "PASS $profile_key ready for Install."'''

REPORT_ELSE_NEW = b'''  elif pq_can_upgrade; then
    echo "PASS $profile_key ready for In-Place Upgrade (existing PQ Patches backups verified)."
    echo "$plan"
  else
    fresh
    echo "PASS $profile_key ready for Install."'''

FRESH_CALL_OLD = b'''fresh
stage "Verify the skin and save originals to SD"'''

FRESH_CALL_NEW = b'''if pq_can_upgrade; then
  UPRE="$MCN/upgrade-pre"
  [ ! -e "$UPRE" ] && [ ! -L "$UPRE" ] || pq_abort "Previous upgrade snapshot exists in $UPRE. Preserve backups."
  progress "Existing PQ Patches verified; performing safe in-place upgrade."
  legacypq_remove
  vsport_remove
  stage "Save pre-upgrade cluster rollback snapshot"
  mkdir "$UPRE" || pq_abort "Could not create upgrade snapshot directory."
  cp -p "$HMI_SH" "$UPRE/runHMI.sh" && cmp -s "$HMI_SH" "$UPRE/runHMI.sh" &&
    cp -p "$BUNDLES" "$UPRE/bundles.properties" && cmp -s "$BUNDLES" "$UPRE/bundles.properties" &&
    cp -p "$CPU_CONF" "$UPRE/cpu.conf" && cmp -s "$CPU_CONF" "$UPRE/cpu.conf" &&
    cp -p "$MCN/$JAR" "$UPRE/$JAR" && cmp -s "$MCN/$JAR" "$UPRE/$JAR" ||
    pq_abort "Could not save pre-upgrade cluster snapshot."
  if [ -e "$HMI_BAK" ]; then
    cp -p "$HMI_BAK" "$UPRE/runHMI.sh.bak" && cmp -s "$HMI_BAK" "$UPRE/runHMI.sh.bak" ||
      pq_abort "Could not save pre-upgrade runHMI.sh.bak snapshot."
  fi
  for lib in $LIBS; do
    cp -p "$LIBDIR/$lib" "$UPRE/$lib" && cmp -s "$LIBDIR/$lib" "$UPRE/$lib" ||
      pq_abort "Could not save pre-upgrade $lib snapshot."
  done
  sync || pq_abort "Could not sync pre-upgrade snapshot."
  stage "Update cluster app, phone libraries, and startup guard"
  rw=yes
  mcn_mount_rw || pq_abort "Cannot mount system for upgrade."
  u_ok=yes
  mkdir -p "$LIBDIR" && mcn_put "$SRC/$JAR" "$MCN/$JAR" 644 || u_ok=no
  if [ "$u_ok" = yes ]; then
    for lib in $LIBS; do
      mcn_put "$SRC/$lib" "$LIBDIR/$lib" 755 || { u_ok=no; break; }
    done
  fi
  if [ "$u_ok" = yes ]; then
    mcn_put_commit "$MCN/$JAR" || u_ok=no
    for lib in $LIBS; do
      [ "$u_ok" = yes ] && mcn_put_commit "$LIBDIR/$lib" || { u_ok=no; break; }
    done
  else
    rm -f "$MCN/$JAR.new"
    for lib in $LIBS; do rm -f "$LIBDIR/$lib.new"; done
  fi
  if [ "$u_ok" = yes ]; then
    echo arrows > "$MCN/mode" && sync &&
      mcn_rewrite "$HMI_SH" mcn_strip_block mcn_hmi_with_block "$SRC/runHMI.block" &&
      mcn_bak_with_block "$SRC/runHMI.block" && mcn_dots_ready &&
      mcn_rewrite "$BUNDLES" mcn_bundles_remove mcn_bundles_with_block "$SRC/bundles.block" &&
      mcn_rewrite "$CPU_CONF" mcn_unpreload_conf mcn_conf_with_preload "$SRC/preload.list" &&
      registered && sync || u_ok=no
  fi
  if [ "$u_ok" != yes ]; then
    rb_ok=yes
    cp -p "$UPRE/$JAR" "$MCN/$JAR.rb" && cmp -s "$UPRE/$JAR" "$MCN/$JAR.rb" && mv -f "$MCN/$JAR.rb" "$MCN/$JAR" || rb_ok=no
    for lib in $LIBS; do
      cp -p "$UPRE/$lib" "$LIBDIR/$lib.rb" && cmp -s "$UPRE/$lib" "$LIBDIR/$lib.rb" && mv -f "$LIBDIR/$lib.rb" "$LIBDIR/$lib" || rb_ok=no
    done
    cp -p "$UPRE/runHMI.sh" "$HMI_SH.mcn" && cmp -s "$UPRE/runHMI.sh" "$HMI_SH.mcn" && mv -f "$HMI_SH.mcn" "$HMI_SH" || rb_ok=no
    cp -p "$UPRE/bundles.properties" "$BUNDLES.mcn" && cmp -s "$UPRE/bundles.properties" "$BUNDLES.mcn" && mv -f "$BUNDLES.mcn" "$BUNDLES" || rb_ok=no
    cp -p "$UPRE/cpu.conf" "$CPU_CONF.mcn" && cmp -s "$UPRE/cpu.conf" "$CPU_CONF.mcn" && mv -f "$CPU_CONF.mcn" "$CPU_CONF" || rb_ok=no
    if [ -e "$UPRE/runHMI.sh.bak" ]; then
      cp -p "$UPRE/runHMI.sh.bak" "$HMI_BAK.mcn" && cmp -s "$UPRE/runHMI.sh.bak" "$HMI_BAK.mcn" && mv -f "$HMI_BAK.mcn" "$HMI_BAK" || rb_ok=no
    fi
    rm -f "$MCN/$JAR.rb" "$HMI_SH.mcn" "$BUNDLES.mcn" "$CPU_CONF.mcn" "$HMI_BAK.mcn"
    for lib in $LIBS; do rm -f "$LIBDIR/$lib.rb"; done
    if mcn_mount_ro; then
      rw=no
    else
      rb_ok=no
    fi
    if [ "$rb_ok" = yes ]; then
      rm -rf "$UPRE"
      pq_abort "In-place upgrade failed and rolled back to previous cluster state."
    fi
    pq_abort "In-place upgrade rollback incomplete. Snapshot retained in $UPRE. Do not reboot."
  fi
  mcn_mount_ro || { rw=no; pq_abort "Remount failed after upgrade. Snapshot retained in $UPRE."; }
  rw=no
  rm -rf "$UPRE"
  echo "$PQ_MANIFEST" > "$MCN/pq-owner" && owned || pq_abort "Could not update pq-owner."
  if [ -n "$wid" ] && [ -d "$wd" ]; then
    cp "$ws/pq.owner" "$wd/pq.owner.new" && cmp -s "$ws/pq.owner" "$wd/pq.owner.new" &&
      chmod 600 "$wd/pq.owner.new" && mv -f "$wd/pq.owner.new" "$wd/pq.owner" && wb_layout ||
      pq_abort "Could not update WirelessBridge owner pin."
  fi
  rm -f "$MCN/off-reason" "$MCN/boot-loops" "$MCN/boot-up"
  touch "$MCN/enabled" && sync || pq_abort "Could not enable upgraded patch."
  if [ "$profile_key" != CN-nav ]; then
    if [ -e "$STATE" ]; then
      dots status || pq_abort "Existing CN dots check failed during upgrade."
    else
      dots install && dots status || pq_abort "CN dots install failed during upgrade."
    fi
  fi
  vsport_install || { vsport_remove; pq_abort "VehicleSport upgrade failed."; }
  if [ "$legacypq" = yes ]; then
    legacypq_install || { legacypq_remove; pq_abort "LegacyPQ upgrade failed."; }
  fi
  trap - EXIT
  finish || pq_abort "Final cleanup or sync failed."
  echo "$profile_key | $plan"
  echo "PQ Patches upgraded in-place. Verified $variant"
  exit 0
fi
fresh
stage "Verify the skin and save originals to SD"'''

RESTORE_ANCHOR = b'if [ "$action" = restore ]; then\n  undo'
RESTORE_NEW = b'''vsport_remove() {
  . "$scripts/vsport_common.sh"
  if ! grep -q '>>> pq-vehicle-sport' "$HMI_SH" "$BUNDLES" 2>/dev/null &&
     [ ! -d "$VSPORT_DIR" ] && [ ! -e "$VSPORT_FLAG" ] && [ ! -e /tsd/var/pq_sport_telem.enabled ]; then
    return 0
  fi
  stage "Remove VehicleSport (Vehicle/Sport/Offroad)"
  if [ -x "$VSPORT_DIR/pq_sport_telem_stop.sh" ]; then
    "$VSPORT_DIR/pq_sport_telem_stop.sh" >/dev/null 2>&1 || true
  fi
  rw=yes
  mcn_mount_rw || pq_abort "Cannot mount system to remove VehicleSport."
  if grep -q '>>> pq-vehicle-sport' "$HMI_SH" 2>/dev/null; then
    vsport_rewrite "$HMI_SH" vsport_strip_block "$HMI_SH" || pq_abort "Could not clean VehicleSport from runHMI.sh."
  fi
  if [ -e "$HMI_BAK" ] && grep -q '>>> pq-vehicle-sport' "$HMI_BAK" 2>/dev/null; then
    vsport_rewrite "$HMI_BAK" vsport_strip_block "$HMI_BAK" || true
  fi
  if grep -q '>>> pq-vehicle-sport' "$BUNDLES" 2>/dev/null; then
    vsport_rewrite "$BUNDLES" vsport_bundles_remove "$BUNDLES" || pq_abort "Could not clean VehicleSport from bundles.properties."
  fi
  mcn_mount_ro || pq_abort "Could not remount ro after VehicleSport removal."
  rw=no
  rm -rf "$VSPORT_DIR" "$VSPORT_FLAG" /tsd/var/pq_sport_telem.enabled /tsd/var/pq_sport_telem_boot.count /tsd/var/pq_sport_telem_boot.time /net/J5/tmp/pq_sport_telem
}
vsport_install() {
  . "$scripts/vsport_common.sh"
  stage "Install VehicleSport (Vehicle/Sport/Offroad + CAN telemetry)"
  mkdir -p "$VSPORT_DIR" || return 1
  for vf in mst2-pq-sport.jar m30_bridge_j5 pq_sport_telem_start.sh pq_sport_telem_stop.sh; do
    cp "$VSP_SRC/$vf" "$VSPORT_DIR/$vf.new" && mv -f "$VSPORT_DIR/$vf.new" "$VSPORT_DIR/$vf" || return 1
  done
  chmod 755 "$VSPORT_DIR/m30_bridge_j5" "$VSPORT_DIR/pq_sport_telem_start.sh" "$VSPORT_DIR/pq_sport_telem_stop.sh"
  chmod 644 "$VSPORT_DIR/mst2-pq-sport.jar"
  touch "$VSPORT_FLAG" || return 1
  if [ "$legacypq" != yes ]; then
    . "$scripts/lcan_common.sh"
    if lcan_j5_check "$VSPORT_DIR/m30_bridge_j5" >/dev/null 2>&1; then
      echo 0 > /tsd/var/pq_sport_telem_boot.count && touch /tsd/var/pq_sport_telem.enabled || true
    else
      echo "NOTE: J5 M30 check did not match a known profile; passive Coolant/Steer CAN telemetry skipped."
      rm -f /tsd/var/pq_sport_telem.enabled
    fi
  else
    rm -f /tsd/var/pq_sport_telem.enabled
  fi
  rw=yes
  mcn_mount_rw || return 1
  if ! vsport_rewrite "$HMI_SH" vsport_hmi_with_block "$VSP_SRC/runHMI.block" "$HMI_SH"; then
    mcn_mount_ro; rw=no; return 1
  fi
  if [ -e "$HMI_BAK" ]; then
    vsport_rewrite "$HMI_BAK" vsport_hmi_with_block "$VSP_SRC/runHMI.block" "$HMI_BAK" || true
  fi
  if ! vsport_rewrite "$BUNDLES" vsport_bundles_with_block "$VSP_SRC/bundles.block" "$BUNDLES"; then
    vsport_rewrite "$HMI_SH" vsport_strip_block "$HMI_SH" || true
    mcn_mount_ro; rw=no; return 1
  fi
  mcn_mount_ro || { rw=no; return 1; }
  rw=no
  return 0
}
legacypq_remove() {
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
  rm -rf "$LCAN_DIR" "$LCAN_FLAG" "$LCAN_CRASH" /tsd/var/legacy_can_boot.time /net/J5/tmp/m30_bridge_j5 /net/J5/tmp/legacy_can.bap /net/J5/tmp/pq_sport_telem
}
legacypq_install() {
  . "$scripts/lcan_common.sh"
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
  owned || pq_abort "No matching PQ Patches install."
  pq_verify_stock_backups || pq_abort "Base files changed or backup missing. Preserve backups."
  legacypq_remove
  vsport_remove
  undo'''

INSTALL_ANCHOR = b'wb_enable || { undo; pq_abort "Wireless activation failed."; }'
INSTALL_NEW = INSTALL_ANCHOR + b'''
vsport_install || { vsport_remove; undo; pq_abort "VehicleSport install failed and was rolled back."; }
if [ "$legacypq" = yes ]; then
  legacypq_install || { legacypq_remove; vsport_remove; undo; pq_abort "LegacyPQ install failed and was rolled back."; }
fi'''

WORKER_OLD = b'for worker in mcn_common.sh pq_camera.sh pq_install.sh pq_main.sh'
WORKER_NEW = b'for worker in mcn_common.sh lcan_common.sh vsport_common.sh pq_camera.sh pq_camera_legacypq.sh pq_install.sh pq_legacypq.sh pq_main.sh'

FW_CHECK_OLD = b'''    elif [ "$(mcn_sum "$f")" != "$sum" ]; then
      echo "$f is another build."
      bad=1
    fi'''

FW_CHECK_NEW = b'''    else
      got=$(mcn_sum "$f")
      if [ "$got" != "$sum" ]; then
        if [ "$f" = /tsd/hmi/ifs/MIBHMI.jxe ]; then
          got_sz=${got#????????}
          exp_sz=${sum#????????}
          if [ -n "$got_sz" ] && [ "$got_sz" = "$exp_sz" ]; then
            echo "NOTE: $f differs from stock ($got vs $sum) but byte size matches; allowed (not modified by PQ Patches)."
            continue
          fi
        fi
        echo "$f is another build."
        bad=1
      fi
    fi'''

RTC_OLD = b'if [ -n "$MCN_T" -a -n "$MCN_NOW" ] && [ $((MCN_NOW - MCN_T)) -ge $MCN_LOOP_S ]; then'
RTC_NEW = b'if [ -n "$MCN_T" -a -n "$MCN_NOW" ] && { [ "$MCN_NOW" -lt "$MCN_T" ] || [ $((MCN_NOW - MCN_T)) -ge $MCN_LOOP_S ]; }; then'


def mcn_sum(data: bytes) -> str:
    return struct.pack("<II", zlib.crc32(data) & 0xFFFFFFFF, len(data) & 0xFFFFFFFF).hex()


def replace_once(data: bytes, old: bytes, new: bytes, label: str) -> bytes:
    if data.count(old) != 1:
        raise ValueError(f"Expected 1 occurrence of {label}, found {data.count(old)}")
    return data.replace(old, new, 1)


def patch_runhmi_block(raw: bytes, path: str) -> bytes:
    out = replace_once(raw, RTC_OLD, RTC_NEW, f"{path} cold-boot RTC guard")
    # Generalize MIBHMI.jxe fingerprint guard (where present) to allow same-size in-place patches.
    m = re.search(rb"(\n\s*case \$\(fingerprint /tsd/hmi/ifs/MIBHMI\.jxe\) in\n\s*)(\d+)-(\d+)\|([0-9a-f]{8})([0-9a-f]{8})(\) : ;;)", out)
    if m:
        dec_size = m.group(3)
        hex_size = m.group(5)
        old_seg = m.group(0)
        new_seg = m.group(1) + b"*-" + dec_size + b"|????????" + hex_size + m.group(6)
        out = replace_once(out, old_seg, new_seg, f"{path} MIBHMI.jxe size guard")
    return out


def update_manifest_entry(manifest_bytes: bytes, filename: str, new_sum: str) -> bytes:
    lines = manifest_bytes.decode("latin1").splitlines(keepends=True)
    found = False
    for i, line in enumerate(lines):
        if line.startswith(filename + " "):
            eol = "\n" if line.endswith("\n") else ""
            lines[i] = f"{filename} {new_sum}{eol}"
            found = True
            break
    if not found:
        raise ValueError(f"{filename} not found in MANIFEST")
    return "".join(lines).encode("latin1")


def combine(base_zip: Path, out_zip: Path) -> None:
    if not base_zip.is_file():
        raise FileNotFoundError(f"Base Combined ZIP not found: {base_zip}")
    if out_zip.exists():
        out_zip.unlink()

    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        lpq_dir = tdir / "legacypq"
        legacy_build.build(lpq_dir)
        lpq_sd = lpq_dir / "SD"

        vsp_dir = tdir / "vehiclesport"
        vsport_build.build(vsp_dir)
        vsp_sd = vsp_dir / "SD"

        with zipfile.ZipFile(base_zip, "r") as zin:
            files = {info.filename: zin.read(info) for info in zin.infolist() if not info.is_dir()}

        # 1. Patch all 10 runHMI.block files (overnight cold-boot RTC fix + same-size MIBHMI.jxe)
        #    and propagate updated runHMI.block + MANIFEST pins to mcn_common.sh, pq_main.sh, and pq.owner files.
        manifest_pin_map = {}  # old_manifest_pin -> new_manifest_pin
        block_pin_map = {}     # old_runhmi_block_pin -> new_runhmi_block_pin
        for name in sorted(files):
            if not name.endswith("/runHMI.block"):
                continue
            man_name = name[: -len("runHMI.block")] + "MANIFEST"
            if man_name not in files:
                continue
            old_blk_pin = mcn_sum(files[name])
            old_man_pin = mcn_sum(files[man_name])
            files[name] = patch_runhmi_block(files[name], name)
            new_blk_pin = mcn_sum(files[name])
            files[man_name] = update_manifest_entry(files[man_name], "runHMI.block", new_blk_pin)
            new_man_pin = mcn_sum(files[man_name])
            block_pin_map[old_blk_pin] = new_blk_pin
            manifest_pin_map[old_man_pin] = new_man_pin

        # 2. Patch mcn_common.sh (same-size MIBHMI.jxe + updated PQ_MANIFEST and PQ_BLOCK pins).
        common = replace_once(files[COMMON], FW_CHECK_OLD, FW_CHECK_NEW, "mcn_check_firmware MIBHMI.jxe")
        for old_p, new_p in manifest_pin_map.items():
            common = common.replace(
                f"PQ_MANIFEST={old_p}".encode(),
                f"PQ_MANIFEST={new_p}".encode(),
            )
        for old_bp, new_bp in block_pin_map.items():
            common = common.replace(
                f"PQ_BLOCK={old_bp}".encode(),
                f"PQ_BLOCK={new_bp}".encode(),
            )
        files[COMMON] = common

        # 2b. Patch pq_dots.sh (updated camera_manifest and camera_block pins).
        dots = files[DOTS]
        for old_p, new_p in manifest_pin_map.items():
            dots = dots.replace(
                f"camera_manifest={old_p}".encode(),
                f"camera_manifest={new_p}".encode(),
            )
        for old_bp, new_bp in block_pin_map.items():
            dots = dots.replace(
                f"camera_block={old_bp}".encode(),
                f"camera_block={new_bp}".encode(),
            )
        files[DOTS] = dots

        # 3. Patch ALL pq.owner files (PQRegions/*/WirelessBridge/pq.owner AND PQCamera/*/wireless/pq.owner)
        #    and collect their old->new pins for wpins / camera_pins in pq_main.sh.
        owner_pin_map = {}
        for name in sorted(files):
            if name.endswith("/pq.owner"):
                old_owner_bytes = files[name]
                old_owner_txt = old_owner_bytes.decode("latin1").strip()
                if old_owner_txt in manifest_pin_map:
                    old_op = mcn_sum(old_owner_bytes)
                    new_owner_bytes = (manifest_pin_map[old_owner_txt] + "\n").encode("latin1")
                    files[name] = new_owner_bytes
                    owner_pin_map[old_op] = mcn_sum(new_owner_bytes)

        # 4. Patch PQ_Patches ESD and pq_main.sh with standard VehicleSport + optional LegacyPQ + RC9 banner.
        esd = replace_once(files[ESD], ESD_ANCHOR, ESD_REPLACEMENT, "ESD camera entry")
        esd = (
            esd.replace(b"PQ Patches rc.6", b"PQ Patches rc.9")
            .replace(b"PQ Patches rc.7", b"PQ Patches rc.9")
            .replace(b"PQ Patches rc.8", b"PQ Patches rc.9")
        )
        files[ESD] = esd

        main = files[MAIN]
        main = main.replace(b"PQ Patches rc.6 | Diagnostics v3", b"PQ Patches rc.9 | Diagnostics v3")
        for old_p, new_p in manifest_pin_map.items():
            main = main.replace(old_p.encode(), new_p.encode())
        for old_bp, new_bp in block_pin_map.items():
            main = main.replace(f"camera_block={old_bp}".encode(), f"camera_block={new_bp}".encode())
        for old_op, new_op in owner_pin_map.items():
            main = main.replace(f"pq.owner:{old_op}".encode(), f"pq.owner:{new_op}".encode())
        main = replace_once(main, WORKER_OLD, WORKER_NEW, "worker list")
        main = replace_once(main, SELECT_OLD, SELECT_NEW, "option case")
        main = replace_once(main, PREFLIGHT_OLD_WB_LINE, PREFLIGHT_NEW_WB_LINE, "preflight wb line")
        main = replace_once(main, REPORT_ELSE_OLD, REPORT_ELSE_NEW, "report upgrade check")
        main = replace_once(main, RESTORE_ANCHOR, RESTORE_NEW, "restore anchor")
        main = replace_once(main, FRESH_CALL_OLD, FRESH_CALL_NEW, "in-place upgrade block")
        main = replace_once(main, INSTALL_ANCHOR, INSTALL_NEW, "install anchor")
        files[MAIN] = main

        # 5. Add LegacyPQ optional install wrapper scripts in PQ_Patches.
        files[SCRIPTS + "pq_legacypq.sh"] = b"#!/bin/ksh\nksh /tsd/etc/persistence/esd/scripts/pq_record.sh install legacypq\n"
        files[SCRIPTS + "pq_camera_legacypq.sh"] = b"#!/bin/ksh\nksh /tsd/etc/persistence/esd/scripts/pq_record.sh install camera_legacypq\n"

        # 6. Add PQLegacyPQ/ payload folder + shared helpers.
        lpq_payload = lpq_sd / "custom/legacy-can"
        for p in sorted(lpq_payload.iterdir()):
            if p.is_file():
                files["PQLegacyPQ/" + p.name] = p.read_bytes()
        files[SCRIPTS + "lcan_common.sh"] = (lpq_sd / "custom/greenmenu/scripts/lcan_common.sh").read_bytes()
        files[SCRIPTS + "lcan_status.sh"] = (lpq_sd / "custom/greenmenu/scripts/lcan_status.sh").read_bytes()
        files[SCRIPTS + "lcan_test5s.sh"] = (lpq_sd / "custom/greenmenu/scripts/lcan_test5s.sh").read_bytes()

        # 7. Add PQVehicleSport/ payload folder + shared helper.
        vsp_payload = vsp_sd / "custom/vehicle-sport"
        for p in sorted(vsp_payload.iterdir()):
            if p.is_file():
                files["PQVehicleSport/" + p.name] = p.read_bytes()
        files[SCRIPTS + "vsport_common.sh"] = (vsp_sd / "custom/greenmenu/scripts/vsport_common.sh").read_bytes()
        files[SCRIPTS + "vsport_status.sh"] = (vsp_sd / "custom/greenmenu/scripts/vsport_status.sh").read_bytes()

        # 8. Syntax-check every .sh file in the combined ZIP.
        for name, raw in sorted(files.items()):
            if name.endswith(".sh"):
                tmp_sh = tdir / "chk.sh"
                tmp_sh.write_bytes(raw)
                subprocess.run(["sh", "-n", str(tmp_sh)], check=True)

        # 9. Verify every MANIFEST inside the combined ZIP matches its sibling files.
        for name in sorted(files):
            if not name.endswith("/MANIFEST"):
                continue
            prefix = name[: -len("MANIFEST")]
            for line in files[name].decode("latin1").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                if len(parts) != 2:
                    continue
                # PQ Patches MANIFEST is "<file> <pin>", VehicleSport/LegacyPQ is "<pin> <file>"
                if len(parts[0]) == 16 and all(c in "0123456789abcdef" for c in parts[0]):
                    want_pin, rel = parts[0], parts[1]
                else:
                    rel, want_pin = parts[0], parts[1]
                got_pin = mcn_sum(files[prefix + rel])
                if got_pin != want_pin:
                    raise AssertionError(f"MANIFEST mismatch in {name} for {rel}: {got_pin} != {want_pin}")

        # 9b. Verify ZERO stale RC6 manifest, runHMI.block, or pq.owner pins remain in any .sh script.
        stale_pins = set(manifest_pin_map.keys()) | set(block_pin_map.keys()) | set(owner_pin_map.keys())
        for name, raw in sorted(files.items()):
            if name.endswith(".sh"):
                txt = raw.decode("latin1")
                for sp in stale_pins:
                    if sp in txt:
                        raise AssertionError(f"Stale RC6 pin {sp} still present in {name}")

        # 10. Write combined ZIP.
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for name in sorted(files):
                zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
                mode = 0o755 if (name.endswith(".sh") or name.endswith("/m30_bridge_j5")) else 0o644
                zi.external_attr = (0o100000 | mode) << 16
                zout.writestr(zi, files[name])

    print(f"PASS built combined RC9 release ZIP: {out_zip} ({len(files)} entries, {out_zip.stat().st_size} bytes)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 LegacyCAN/combine.py <base-combined.zip> <output-combined.zip>")
    combine(Path(sys.argv[1]), Path(sys.argv[2]))
