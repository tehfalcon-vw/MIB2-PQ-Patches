#!/bin/ksh
# Re-enable mst2-cluster-nav if its HMI crash-guard disabled /tsd/var/mst2-cluster-nav/enabled
# during earlier LegacyCAN v1/v2 reboots. Refuses if cpu.conf or Bundle 58 was unloaded.
. /tsd/etc/persistence/esd/scripts/lcan_common.sh

MCN=/tsd/var/mst2-cluster-nav
echo "=== Re-enable PQ Patches (mst2-cluster-nav) ==="
if [ ! -s "$MCN/mst2-cluster-nav.jar" ]; then
  echo "FAIL: $MCN/mst2-cluster-nav.jar not found."
  exit 1
fi
if ! grep -q '/mst2-cluster-nav/' /tsd/etc/system/cpu.conf 2>/dev/null; then
  echo "FAIL: cpu.conf preload was unloaded by PQ Patches boot-loop breaker."
  echo "Please use your PQ Patches SD card to reinstall PQ Patches."
  exit 1
fi
if ! grep -q 'Bundle\.Activator\.58' "$BUNDLES" 2>/dev/null; then
  echo "FAIL: Bundle 58 is not registered in $BUNDLES."
  echo "Please use your PQ Patches SD card to reinstall PQ Patches."
  exit 1
fi

rm -f "$MCN/off-reason" "$MCN/boot-up" "$MCN/boot-loops" "$MCN/hmi-busy" "$MCN/hmi-strikes" /dev/shmem/mst2-cluster-nav-off
touch "$MCN/enabled" || { echo "FAIL: cannot create $MCN/enabled"; exit 1; }
sync
echo "PASS: Re-enabled $MCN/enabled and cleared crash counters."
echo "Reboot the radio (hold power 10s) to activate CarPlay/AA cluster patches."
exit 0
