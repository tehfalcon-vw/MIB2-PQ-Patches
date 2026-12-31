#!/bin/ksh
# Standalone installer for LegacyCAN (US 0478T NAV Mk5/Red MFD).
# Coexists with an existing MIB2-PQ-Patches installation (Bundle 58 untouched).
. /tsd/etc/persistence/esd/scripts/lcan_common.sh

echo "=== Install LegacyCAN Standalone (US 0478T NAV) ==="
CARD=$(lcan_card) || { echo "FAIL: LegacyCAN SD card not found."; exit 1; }
SRC="$CARD/custom/legacy-can"

echo "Step 1/5: Checking HMI, unit, and SD payload checksums..."
lcan_check_version || exit 1
lcan_check_unit || exit 1
lcan_verify_manifest "$SRC" || exit 1

echo "Step 2/5: Stopping any running instance and verifying live J5 M30 BL sites..."
[ -x "$LCAN_DIR/legacy_can_stop.sh" ] && "$LCAN_DIR/legacy_can_stop.sh" >/dev/null 2>&1 || true
lcan_j5_check "$SRC/m30_bridge_j5" || { echo "FAIL: M30 check failed; nothing changed."; exit 1; }

echo "Step 3/5: Copying LegacyCAN files to $LCAN_DIR..."
mkdir -p "$LCAN_DIR" || { echo "FAIL: cannot create $LCAN_DIR."; exit 1; }
for f in m30_bridge_j5 mst2-legacy-can.jar legacy_can_start.sh legacy_can_stop.sh; do
  cp "$SRC/$f" "$LCAN_DIR/$f.new" && mv -f "$LCAN_DIR/$f.new" "$LCAN_DIR/$f" || {
    echo "FAIL: could not copy $f to $LCAN_DIR."
    exit 1
  }
done
chmod 755 "$LCAN_DIR/m30_bridge_j5" "$LCAN_DIR/legacy_can_start.sh" "$LCAN_DIR/legacy_can_stop.sh"
chmod 644 "$LCAN_DIR/mst2-legacy-can.jar"
echo 0 > "$LCAN_CRASH" || { echo "FAIL: cannot write $LCAN_CRASH."; exit 1; }
touch "$LCAN_FLAG" || { echo "FAIL: cannot create $LCAN_FLAG."; exit 1; }

echo "Step 4/5: Registering runHMI.sh hook and Bundle $BUNDLE_ID..."
rw=no
cleanup_rw() {
  if [ "$rw" = yes ]; then
    lcan_mount_ro
    rw=no
  fi
}
trap cleanup_rw 0

lcan_mount_rw || { echo "FAIL: cannot remount / read-write."; exit 1; }
rw=yes

if ! lcan_rewrite "$HMI_SH" lcan_strip_block lcan_hmi_with_block "$SRC/runHMI.block" "$HMI_SH"; then
  echo "FAIL: runHMI.sh update failed; rolling back."
  rm -f "$LCAN_FLAG"
  exit 1
fi
if [ -e "$HMI_BAK" ]; then
  lcan_rewrite "$HMI_BAK" lcan_strip_block lcan_hmi_with_block "$SRC/runHMI.block" "$HMI_BAK" || true
fi
if ! lcan_rewrite "$BUNDLES" lcan_bundles_remove lcan_bundles_with_block "$SRC/bundles.block" "$BUNDLES"; then
  echo "FAIL: bundles.properties update failed; rolling back runHMI.sh."
  lcan_rewrite "$HMI_SH" lcan_strip_block lcan_strip_block "$HMI_SH" || true
  rm -f "$LCAN_FLAG"
  exit 1
fi

echo "Step 5/5: Syncing and remounting / read-only..."
cleanup_rw

echo "PASS: LegacyCAN installed cleanly (Bundle $BUNDLE_ID)."
echo "PQ Patches (Bundle 58) was left untouched."
echo "Reboot the radio (hold power 10s) to activate LegacyCAN."
echo "Emergency disable: place mst2-cluster-nav-disable or legacy-can-disable on SD."
exit 0
