#!/bin/ksh
# Cleanly stop remote J5 m30_bridge_j5 by its J5 PID and restore stock P0478T M30 BLs.
set -u

PATH=/bin:/usr/bin:/sbin:/usr/sbin
export PATH

LOG="/tmp/legacy_can.log"
J5_PID_FILE="/net/J5/tmp/m30_bridge_j5.pid"

if [ -f "$J5_PID_FILE" ]; then
  read j5pid < "$J5_PID_FILE" 2>/dev/null || j5pid=""
  case "$j5pid" in
    ''|*[!0-9]*) j5pid="" ;;
  esac
  if [ -n "$j5pid" ]; then
    on -f J5 /bin/kill -TERM "$j5pid" >> "$LOG" 2>&1 || true
    i=0
    while [ -f "$J5_PID_FILE" ] && [ "$i" -lt 5 ]; do
      sleep 1
      i=$((i + 1))
    done
  fi
fi

if [ -x /net/J5/tmp/m30_bridge_j5 ]; then
  on -f J5 /tmp/m30_bridge_j5 --uninstall >> "$LOG" 2>&1 || true
fi
exit 0
