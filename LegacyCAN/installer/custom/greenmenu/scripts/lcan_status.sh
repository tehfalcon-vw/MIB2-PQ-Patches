#!/bin/ksh
# Live status & J5 M30 health check for LegacyCAN.
. /tsd/etc/persistence/esd/scripts/lcan_common.sh

echo "=== LegacyCAN Live Status ==="
if grep -q '>>> pq-legacy-can' "$HMI_SH" 2>/dev/null; then
  echo "runHMI.sh hook: INSTALLED"
else
  echo "runHMI.sh hook: not installed"
fi

if grep -q '>>> pq-legacy-can' "$BUNDLES" 2>/dev/null; then
  echo "bundles.properties (Bundle $BUNDLE_ID): INSTALLED"
else
  echo "bundles.properties (Bundle $BUNDLE_ID): not installed"
fi

if [ -e "$LCAN_FLAG" ]; then
  echo "Enable flag ($LCAN_FLAG): ENABLED"
else
  echo "Enable flag ($LCAN_FLAG): disabled"
fi

if [ -f "$LCAN_CRASH" ]; then
  read c < "$LCAN_CRASH" 2>/dev/null || c="?"
  echo "Boot crash-guard count: $c (trips at 2)"
fi

if [ -f /net/J5/tmp/m30_bridge_j5.pid ]; then
  read jpid < /net/J5/tmp/m30_bridge_j5.pid 2>/dev/null || jpid="?"
  echo "J5 daemon PID: $jpid"
else
  echo "J5 daemon PID: not running"
fi

if [ -x /net/J5/tmp/m30_bridge_j5 ]; then
  echo "--- J5 --status ---"
  on -f J5 /tmp/m30_bridge_j5 --status
  echo "status rc=$?"
fi

if [ -f /net/J5/tmp/m30_bridge_diag.txt ]; then
  echo "--- J5 DDP Session Diag ---"
  cat /net/J5/tmp/m30_bridge_diag.txt
fi

if [ -f /net/J5/tmp/legacy_can.bap ]; then
  echo "--- BAP stream file ---"
  ls -l /net/J5/tmp/legacy_can.bap
else
  echo "BAP stream file: NOT FOUND (/net/J5/tmp/legacy_can.bap)"
fi

if [ -f /tmp/legacy_can_java.log ]; then
  echo "--- Java Bridge Log ---"
  tail -n 10 /tmp/legacy_can_java.log
else
  echo "Java Bridge Log: NOT FOUND (Bundle 59 may not have started)"
fi

if [ -f /tmp/legacy_can.log ]; then
  echo "--- Last 10 lines of /tmp/legacy_can.log ---"
  tail -n 10 /tmp/legacy_can.log
fi

if [ -f "$LCAN_DIR/boot.log" ]; then
  echo "--- Last 12 lines of $LCAN_DIR/boot.log (persistent) ---"
  tail -n 12 "$LCAN_DIR/boot.log"
fi

echo "--- PQ Patches (mst2-cluster-nav) status ---"
MCN=/tsd/var/mst2-cluster-nav
if [ -e "$MCN/enabled" ]; then
  echo "MCN enabled: YES"
else
  echo "MCN enabled: NO (disabled)"
fi
if [ -f "$MCN/off-reason" ]; then
  echo "MCN off-reason: $(cat "$MCN/off-reason")"
fi
if grep -q '/mst2-cluster-nav/' /tsd/etc/system/cpu.conf 2>/dev/null; then
  echo "MCN cpu.conf preload: PRESENT"
else
  echo "MCN cpu.conf preload: REMOVED (reinstall via PQ Patches SD)"
fi
if grep -q 'Bundle\.Activator\.58' "$BUNDLES" 2>/dev/null; then
  echo "MCN Bundle 58: $(grep 'Bundle\.Activator\.58' "$BUNDLES" | head -1)"
else
  echo "MCN Bundle 58: NOT REGISTERED"
fi
if [ -f /dev/shmem/mst2-cluster-nav.log ]; then
  echo "--- Last 8 lines of /dev/shmem/mst2-cluster-nav.log ---"
  tail -n 8 /dev/shmem/mst2-cluster-nav.log
else
  echo "MCN log: NOT FOUND (/dev/shmem/mst2-cluster-nav.log)"
fi
exit 0
