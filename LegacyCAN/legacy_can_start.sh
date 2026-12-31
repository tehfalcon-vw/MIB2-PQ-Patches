#!/bin/ksh
# Optional US Nav P0478T Mk5/Red MFD J5 A8 bridge launcher (runs on i.MX6 QNX).
# Safety gates:
#   1. Emergency SD disable flag (mst2-cluster-nav-disable) stops any running daemon,
#      clears enable flag, and aborts immediately.
#   2. 2-boot crash-guard (/tsd/var/legacy_can_boot.count) fails CLOSED if counter
#      cannot be written, and resets ONLY after a J5-side `--status` health check at 60s.
#   3. Pre-flight `on -f J5 /tmp/m30_bridge_j5 --check` verifies stock P0478T M30 BL sites.
set -u

SCRIPT_DIR=$(dirname "$0")
BIN_SRC="/tsd/bin/legacycan/m30_bridge_j5"
ENABLE_FLAG="/tsd/var/legacy_can.enabled"
CRASH_FILE="/tsd/var/legacy_can_boot.count"
J5_BIN="/net/J5/tmp/m30_bridge_j5"
LOG="/tmp/legacy_can.log"

log() { echo "$(date '+%H:%M:%S') [legacycan] $*" >> "$LOG"; }

# 1. Respect Emergency SD disable file on either SD slot.
for sd in /media/mp000 /media/mp001; do
  if [ -e "$sd/mst2-cluster-nav-disable" ]; then
    log "Emergency disable file found on $sd; stopping daemon and disabling"
    [ -x "$SCRIPT_DIR/legacy_can_stop.sh" ] && "$SCRIPT_DIR/legacy_can_stop.sh" || true
    rm -f "$ENABLE_FLAG" 2>/dev/null || true
    exit 0
  fi
done

[ -e "$ENABLE_FLAG" ] || exit 0
[ -f "$BIN_SRC" ] || { log "Missing $BIN_SRC"; exit 1; }

# 2. 2-boot crash-guard (fail CLOSED if counter is unreadable or unwritable).
count=0
if [ -f "$CRASH_FILE" ]; then
  read count < "$CRASH_FILE" 2>/dev/null || { log "Unreadable $CRASH_FILE; aborting"; exit 1; }
fi
if [ "$count" -ge 2 ]; then
  log "Crash-guard tripped (count=$count); disabling legacy_can"
  rm -f "$ENABLE_FLAG" 2>/dev/null || true
  exit 0
fi
if ! echo $((count + 1)) > "$CRASH_FILE" 2>/dev/null; then
  log "Cannot write crash counter $CRASH_FILE (read-only?); failing closed"
  exit 1
fi

# 3. Wait up to 30s for Qnet /net/J5/tmp.
i=0
while [ ! -d /net/J5/tmp ] && [ "$i" -lt 30 ]; do
  sleep 1
  i=$((i + 1))
done
[ -d /net/J5/tmp ] || { log "J5 Qnet unavailable"; exit 1; }

# 4. Stage binary atomically onto J5 /tmp and run stock-site verification.
cp "$BIN_SRC" "${J5_BIN}.new" || { log "Copy to J5 failed"; exit 1; }
chmod 755 "${J5_BIN}.new"
mv -f "${J5_BIN}.new" "$J5_BIN"

if ! on -f J5 /tmp/m30_bridge_j5 --check >> "$LOG" 2>&1; then
  log "Pre-flight P0478T M30 check FAILED; refusing to install hook"
  exit 1
fi

# 5. Launch J5 A8 daemon in background; reset crash counter ONLY after J5-side --status passes at 60s.
nohup on -f J5 /tmp/m30_bridge_j5 >> "$LOG" 2>&1 </dev/null &
log "Launched m30_bridge_j5 on J5"

nohup /bin/ksh -c "
  sleep 60
  if on -f J5 /tmp/m30_bridge_j5 --status >> '$LOG' 2>&1; then
    echo 0 > '$CRASH_FILE' 2>/dev/null || true
    echo \"\$(date '+%H:%M:%S') [legacycan] Healthy 60s J5 status; crash-guard reset\" >> '$LOG'
  else
    echo \"\$(date '+%H:%M:%S') [legacycan] J5 status unhealthy at 60s; keeping crash count\" >> '$LOG'
  fi
" >/dev/null 2>&1 </dev/null &
exit 0
