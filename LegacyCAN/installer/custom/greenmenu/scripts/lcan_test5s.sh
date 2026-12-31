#!/bin/ksh
# Safe 5-second live dry-run on J5 M30 (auto-uninstalls after 5s, no reboot needed).
. /tsd/etc/persistence/esd/scripts/lcan_common.sh

echo "=== LegacyCAN 5-Second Live Dry-Run ==="
BIN=""
CARD=$(lcan_card 2>/dev/null) || CARD=""
if [ -n "$CARD" ] && [ -f "$CARD/custom/legacy-can/m30_bridge_j5" ]; then
  BIN="$CARD/custom/legacy-can/m30_bridge_j5"
elif [ -x "$LCAN_DIR/m30_bridge_j5" ]; then
  BIN="$LCAN_DIR/m30_bridge_j5"
else
  echo "FAIL: SD card not found and LegacyCAN not installed."
  exit 1
fi

[ -d /net/J5/tmp ] || { echo "FAIL: /net/J5/tmp not available."; exit 1; }
cp "$BIN" /net/J5/tmp/m30_bridge_j5.new && chmod 755 /net/J5/tmp/m30_bridge_j5.new && mv -f /net/J5/tmp/m30_bridge_j5.new /net/J5/tmp/m30_bridge_j5 || {
  echo "FAIL: could not stage m30_bridge_j5 on J5."
  exit 1
}

echo "Step 1: Pre-check..."
on -f J5 /tmp/m30_bridge_j5 --check || { echo "FAIL: pre-check failed."; exit 1; }

echo "Step 2: Running live hook for 5 seconds (auto-restores on exit)..."
on -f J5 /tmp/m30_bridge_j5 --duration-ms=5000
rc=$?
echo "run rc=$rc"

echo "Step 3: Post-check (confirming stock restored)..."
on -f J5 /tmp/m30_bridge_j5 --check
exit $rc
