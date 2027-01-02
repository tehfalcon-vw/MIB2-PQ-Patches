#!/bin/ksh
# Auto-start passive M30 CAN telemetry daemon (--telem-only) on J5 for standard
# (non-LegacyPQ) installs so Coolant Temp (0x35B), Oil Temp (0x555), and
# Steering Angle (0x3C3) work out of the box without any CAN TX or frame edits.
# If LegacyPQ is enabled, exits immediately (LegacyPQ already publishes telemetry).
# QNX 6.5 ksh safe: no printf, no nohup, no direct-file awk.

VSPORT_DIR=/tsd/var/pq-sport
FLAG=/tsd/var/pq_sport_telem.enabled
LEGACY_FLAG=/tsd/var/legacy_can.enabled
COUNT_FILE=/tsd/var/pq_sport_telem_boot.count
TIME_FILE=/tsd/var/pq_sport_telem_boot.time
J5_BIN=/net/J5/tmp/m30_bridge_j5
LOG="$VSPORT_DIR/telem_boot.log"

log_msg() {
  echo "$(date '+%H:%M:%S') [pq-sport-telem] $*" >> "$LOG" 2>/dev/null
}

# Rotate log if > 32 KB.
if [ -f "$LOG" ]; then
  sz=$(wc -c < "$LOG" 2>/dev/null)
  if [ -n "$sz" ] && [ "$sz" -gt 32768 ] 2>/dev/null; then
    mv -f "$LOG" "$LOG.old" 2>/dev/null
  fi
fi

# Skip if disabled or if LegacyPQ is enabled (LegacyPQ runs full m30_bridge_j5).
[ -f "$FLAG" ] || exit 0
[ -f "$LEGACY_FLAG" ] && exit 0

# Emergency disable file on any SD slot.
for v in /media/mp000 /media/mp001 /media/mp002 /media/mp003; do
  if [ -f "$v/pq_sport_disable.txt" ] || [ -f "$v/legacy_can_disable.txt" ]; then
    log_msg "Emergency disable file found on $v; disabling telemetry daemon"
    rm -f "$FLAG"
    exit 0
  fi
done

# Boot-loop crash guard: trips only on 3 consecutive failed starts within 5 min.
NOW=$(/bin/date -t 2>/dev/null)
case "$NOW" in ''|*[!0-9]*) NOW=0 ;; esac

CNT=0
if [ -f "$COUNT_FILE" ]; then
  CNT=$(cat "$COUNT_FILE" 2>/dev/null)
  case "$CNT" in ''|*[!0-9]*) CNT=0 ;; esac
fi

PREV_T=0
if [ -f "$TIME_FILE" ]; then
  PREV_T=$(cat "$TIME_FILE" 2>/dev/null)
  case "$PREV_T" in ''|*[!0-9]*) PREV_T=0 ;; esac
fi

if [ "$CNT" -gt 0 ]; then
  if [ "$NOW" -gt 0 ] && [ "$PREV_T" -gt 0 ]; then
    if [ "$NOW" -lt "$PREV_T" ] || [ $((NOW - PREV_T)) -ge 300 ]; then
      CNT=0
    fi
  fi
fi

CNT=$((CNT + 1))
if ! (echo "$CNT" > "$COUNT_FILE" && echo "$NOW" > "$TIME_FILE"); then
  log_msg "Cannot write crash-guard counter; skipping telemetry launch"
  exit 1
fi

if [ "$CNT" -ge 4 ]; then
  log_msg "Crash-guard tripped (count=$CNT within 5m); disabling passive telemetry"
  rm -f "$FLAG"
  exit 0
fi

# Wait briefly for Qnet /net/J5 to come up.
i=0
while [ ! -d /net/J5/tmp ] && [ "$i" -lt 20 ]; do
  sleep 1
  i=$((i + 1))
done
if [ ! -d /net/J5/tmp ]; then
  log_msg "ERROR: /net/J5/tmp not available after 20s"
  exit 1
fi

[ -x "$VSPORT_DIR/m30_bridge_j5" ] || { log_msg "ERROR: missing m30_bridge_j5"; exit 1; }

# Stage binary to J5 RAM if not already there.
if [ ! -x "$J5_BIN" ] || ! cmp -s "$VSPORT_DIR/m30_bridge_j5" "$J5_BIN" 2>/dev/null; then
  cp "$VSPORT_DIR/m30_bridge_j5" "$J5_BIN.new" &&
    chmod 755 "$J5_BIN.new" &&
    mv -f "$J5_BIN.new" "$J5_BIN" || { log_msg "ERROR: failed staging m30_bridge_j5"; exit 1; }
fi

# Launch passive --telem-only daemon on J5.
trap '' HUP
( on -f J5 /tmp/m30_bridge_j5 --telem-only </dev/null >/dev/null 2>&1 ) &
log_msg "Launched m30_bridge_j5 --telem-only on J5"

# Reset crash-guard counter once J5 reports healthy after 25s.
(
  sleep 25
  if [ -f "$FLAG" ] && on -f J5 /tmp/m30_bridge_j5 --status >/dev/null 2>&1; then
    echo 0 > "$COUNT_FILE" 2>/dev/null
    log_msg "Healthy 25s J5 telemetry status; crash-guard reset"
  fi
) </dev/null >/dev/null 2>&1 &

exit 0
