#!/bin/ksh
# Cleanly uninstall LegacyCAN without touching MIB2-PQ-Patches (Bundle 58).
. /tsd/etc/persistence/esd/scripts/lcan_common.sh

echo "=== Uninstall LegacyCAN ==="

echo "Step 1/4: Stopping J5 daemon and restoring stock M30 BL sites..."
if [ -x "$LCAN_DIR/legacy_can_stop.sh" ]; then
  "$LCAN_DIR/legacy_can_stop.sh"
elif [ -x /net/J5/tmp/m30_bridge_j5 ]; then
  on -f J5 /tmp/m30_bridge_j5 --uninstall
fi

echo "Step 2/4: Removing runHMI.sh hook and Bundle $BUNDLE_ID..."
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

if grep -q '>>> pq-legacy-can' "$HMI_SH" 2>/dev/null; then
  lcan_rewrite "$HMI_SH" lcan_strip_block lcan_strip_block "$HMI_SH" || {
    echo "FAIL: could not clean $HMI_SH."
    exit 1
  }
fi
if [ -e "$HMI_BAK" ] && grep -q '>>> pq-legacy-can' "$HMI_BAK" 2>/dev/null; then
  lcan_rewrite "$HMI_BAK" lcan_strip_block lcan_strip_block "$HMI_BAK" || true
fi
if grep -q '>>> pq-legacy-can' "$BUNDLES" 2>/dev/null; then
  lcan_rewrite "$BUNDLES" lcan_bundles_remove lcan_bundles_remove "$BUNDLES" || {
    echo "FAIL: could not clean $BUNDLES."
    exit 1
  }
fi

echo "Step 3/4: Syncing and remounting / read-only..."
cleanup_rw

echo "Step 4/4: Removing $LCAN_DIR and state files..."
rm -rf "$LCAN_DIR" "$LCAN_FLAG" "$LCAN_CRASH" /net/J5/tmp/m30_bridge_j5 /net/J5/tmp/legacy_can.bap

echo "PASS: LegacyCAN removed cleanly. PQ Patches (Bundle 58) is untouched."
echo "Reboot the radio (hold power 10s) to finish unloading the JAR."
exit 0
