#!/bin/ksh
# Live status and log for PQ Vehicle + Sport + Offroad (Bundle 57).
. /tsd/etc/persistence/esd/scripts/vsport_common.sh

echo "=== PQ Vehicle + Sport + Offroad Status ==="
echo "HMI version: $(vsport_hmi_version)"
if grep -q '^# >>> pq-vehicle-sport$' "$HMI_SH" 2>/dev/null; then
  echo "runHMI.sh hook: INSTALLED"
else
  echo "runHMI.sh hook: NOT installed"
fi
if grep -q '^# >>> pq-vehicle-sport$' "$BUNDLES" 2>/dev/null; then
  echo "bundles.properties (Bundle 57): INSTALLED"
else
  echo "bundles.properties (Bundle 57): NOT installed"
fi
if [ -f "$VSPORT_FLAG" ]; then
  echo "Enable flag: ENABLED"
else
  echo "Enable flag: DISABLED"
fi
if [ -f "$VSPORT_DIR/mst2-pq-sport.jar" ]; then
  echo "JAR: PRESENT ($VSPORT_DIR/mst2-pq-sport.jar)"
else
  echo "JAR: MISSING"
fi
echo "--- Live J5 CAN telemetry (/net/J5/tmp/pq_sport_telem) ---"
if [ -f /net/J5/tmp/pq_sport_telem ]; then
  cat /net/J5/tmp/pq_sport_telem
else
  echo "(no /net/J5/tmp/pq_sport_telem yet)"
fi
echo "--- /tmp/pq_sport.log (last 20 lines) ---"
if [ -f /tmp/pq_sport.log ]; then
  tail -20 /tmp/pq_sport.log
else
  echo "(no /tmp/pq_sport.log yet)"
fi
