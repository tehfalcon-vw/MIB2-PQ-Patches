#!/bin/ksh
# Install PQ Vehicle Menu + Sport Monitor + Offroad (Bundle 57) standalone.
# Coexists with mst2-cluster-nav (Bundle 58) and LegacyPQ (Bundle 59).
. /tsd/etc/persistence/esd/scripts/vsport_common.sh

echo "=== Install PQ Vehicle + Sport + Offroad (Bundle 57) ==="
vsport_check_version || exit 1
vsport_check_unit || exit 1

CARD=$(vsport_card) || { echo "Aborted: SD card with custom/vehicle-sport/ not found."; exit 1; }
SRC="$CARD/custom/vehicle-sport"
echo "SD card: $CARD"
vsport_verify_manifest "$SRC" || exit 1
echo "MANIFEST verified OK."

vsport_mount_rw || { echo "Aborted: failed to remount / rw."; exit 1; }
rc=0

mkdir -p "$VSPORT_DIR" || rc=1
if [ "$rc" = 0 ]; then
  cp "$SRC/mst2-pq-sport.jar" "$VSPORT_DIR/mst2-pq-sport.jar.new" \
    && chmod 644 "$VSPORT_DIR/mst2-pq-sport.jar.new" \
    && mv -f "$VSPORT_DIR/mst2-pq-sport.jar.new" "$VSPORT_DIR/mst2-pq-sport.jar" || rc=1
fi
if [ "$rc" = 0 ] && [ -f "$SRC/m30_bridge_j5" ]; then
  cp "$SRC/m30_bridge_j5" "$VSPORT_DIR/m30_bridge_j5.new" \
    && chmod 755 "$VSPORT_DIR/m30_bridge_j5.new" \
    && mv -f "$VSPORT_DIR/m30_bridge_j5.new" "$VSPORT_DIR/m30_bridge_j5" || rc=1
fi
if [ "$rc" = 0 ]; then
  vsport_rewrite "$HMI_SH" vsport_hmi_with_block "$SRC/runHMI.block" "$HMI_SH" || rc=1
fi
if [ "$rc" = 0 ]; then
  vsport_rewrite "$BUNDLES" vsport_bundles_with_block "$SRC/bundles.block" "$BUNDLES" || rc=1
fi
if [ "$rc" = 0 ]; then
  touch "$VSPORT_FLAG" || rc=1
fi

vsport_mount_ro || rc=1

if [ "$rc" = 0 ]; then
  echo "INSTALL OK! Hold POWER for 10s to reboot the radio."
  echo "Emergency disable: place empty pq_sport_disable.txt on SD root."
else
  echo "INSTALL FAILED (rc=$rc)."
fi
exit $rc
