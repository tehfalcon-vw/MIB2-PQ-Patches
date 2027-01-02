#!/bin/ksh
# 10-second Infotainment CAN bus sniffer (captures both M30-subscribed and extra IDs).
# Safe to run whether LegacyPQ is already running or not; never touches flash.
. /tsd/etc/persistence/esd/scripts/vsport_common.sh

echo "=== 10-Second Infotainment CAN Sniffer ==="
BIN=""
CARD=$(vsport_card 2>/dev/null) || CARD=""
if [ -n "$CARD" ] && [ -f "$CARD/custom/vehicle-sport/m30_bridge_j5" ]; then
  BIN="$CARD/custom/vehicle-sport/m30_bridge_j5"
elif [ -x "$VSPORT_DIR/m30_bridge_j5" ]; then
  BIN="$VSPORT_DIR/m30_bridge_j5"
else
  echo "FAIL: sniffer-capable m30_bridge_j5 not found on SD card or $VSPORT_DIR."
  exit 1
fi

[ -d /net/J5/tmp ] || { echo "FAIL: /net/J5/tmp not available."; exit 1; }
SNIFF_BIN=/net/J5/tmp/m30_bridge_j5_sniff
cp "$BIN" "${SNIFF_BIN}.new" && chmod 755 "${SNIFF_BIN}.new" && mv -f "${SNIFF_BIN}.new" "$SNIFF_BIN" || {
  echo "FAIL: could not stage m30_bridge_j5 on J5."
  exit 1
}

OUT=/tmp/legacy_can_sniff.txt
echo "Sniffing Infotainment CAN on J5 for 10 seconds..."
on -f J5 /tmp/m30_bridge_j5_sniff --sniff-ms=10000 > "$OUT" 2>&1
rc=$?
if [ "$rc" = 5 ] && [ -x /tsd/var/legacy-can/legacy_can_stop.sh ] && [ -x /tsd/var/legacy-can/legacy_can_start.sh ]; then
  echo "LegacyPQ is running a pre-sniffer hook; pausing it for 10s sniff..."
  /tsd/var/legacy-can/legacy_can_stop.sh >/dev/null 2>&1
  on -f J5 /tmp/m30_bridge_j5_sniff --sniff-ms=10000 > "$OUT" 2>&1
  rc=$?
  /tsd/var/legacy-can/legacy_can_start.sh >/dev/null 2>&1
fi
rm -f "$SNIFF_BIN" 2>/dev/null
cat "$OUT"

if [ -n "$CARD" ] && [ -d "$CARD" ]; then
  mkdir -p "$CARD/PQ-Patches-Logs" 2>/dev/null
  if cp "$OUT" "$CARD/PQ-Patches-Logs/can_sniff.txt" 2>/dev/null; then
    sync
    echo "Saved to $CARD/PQ-Patches-Logs/can_sniff.txt"
  fi
fi
exit $rc
