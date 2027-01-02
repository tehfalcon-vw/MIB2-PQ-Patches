#!/bin/ksh
# Uninstall PQ Vehicle Menu + Sport Monitor + Offroad (Bundle 57) cleanly.
# Preserves mst2-cluster-nav (Bundle 58) and LegacyPQ (Bundle 59).
. /tsd/etc/persistence/esd/scripts/vsport_common.sh

echo "=== Uninstall PQ Vehicle + Sport + Offroad (Bundle 57) ==="
vsport_mount_rw || { echo "Aborted: failed to remount / rw."; exit 1; }
rc=0

if [ -f "$HMI_SH" ]; then
  vsport_rewrite "$HMI_SH" vsport_strip_block "$HMI_SH" || rc=1
fi
if [ -f "$BUNDLES" ]; then
  vsport_rewrite "$BUNDLES" vsport_bundles_remove "$BUNDLES" || rc=1
fi
rm -f "$VSPORT_FLAG"
rm -rf "$VSPORT_DIR"

vsport_mount_ro || rc=1

if [ "$rc" = 0 ]; then
  echo "UNINSTALL OK! Hold POWER for 10s to reboot."
else
  echo "UNINSTALL FINISHED WITH WARNINGS (rc=$rc)."
fi
exit $rc
