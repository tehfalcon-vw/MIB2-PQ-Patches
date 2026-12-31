#!/bin/ksh
# Safe read-only compatibility check for LegacyCAN (US 0478T NAV Mk5/Red MFD).
. /tsd/etc/persistence/esd/scripts/lcan_common.sh

echo "=== LegacyCAN Compatibility Check (US 0478T NAV) ==="
CARD=$(lcan_card) || { echo "FAIL: LegacyCAN SD card not found (custom/legacy-can)."; exit 1; }
SRC="$CARD/custom/legacy-can"
echo "SD card: $CARD"

lcan_check_version || exit 1
echo "HMI version: $(lcan_hmi_version) (OK)"

lcan_check_unit || exit 1
echo "SAL & Bundle $BUNDLE_ID slot: OK"

if grep -q '>>> mst2-cluster-nav' "$HMI_SH"; then
  echo "PQ Patches (Bundle 58): detected (will be kept intact)"
else
  echo "PQ Patches (Bundle 58): not detected (factory Radio/Media/Nav mode)"
fi

lcan_verify_manifest "$SRC" || exit 1
echo "SD payload MANIFEST: OK"

echo "Running live J5 M30 BL-site check (read-only)..."
if lcan_j5_check "$SRC/m30_bridge_j5"; then
  echo "PASS: US Nav P0478T verified and ready for LegacyCAN install."
  exit 0
else
  echo "FAIL: J5 M30 BL-site check failed (do NOT install on this unit)."
  exit 1
fi
