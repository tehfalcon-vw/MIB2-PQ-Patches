#!/bin/ksh
# Stop passive M30 telemetry daemon (--telem-only) on J5 and restore stock M30 BLs.
# Does not disturb LegacyPQ if LegacyPQ is enabled.
[ -f /tsd/var/legacy_can.enabled ] && exit 0

J5_PID=/net/J5/tmp/m30_bridge_j5.pid
J5_BIN=/net/J5/tmp/m30_bridge_j5

if [ -f "$J5_PID" ]; then
  pid=$(cat "$J5_PID" 2>/dev/null)
  case "$pid" in
    ''|*[!0-9]*) ;;
    *) on -f J5 /bin/kill -TERM "$pid" >/dev/null 2>&1 || true ;;
  esac
  sleep 1
fi

if [ -x "$J5_BIN" ]; then
  on -f J5 /tmp/m30_bridge_j5 --uninstall >/dev/null 2>&1 || true
fi
rm -f /net/J5/tmp/pq_sport_telem "$J5_PID"
exit 0
