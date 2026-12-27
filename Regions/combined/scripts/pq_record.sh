#!/bin/ksh
# Keep the worker's exit status independent of SD logging. No pipelines around writes.
scripts=/tsd/etc/persistence/esd/scripts
. "$scripts/mcn_common.sh" || exit 1
action=$1
case "$action" in diagnose|install|restore) ;; *) exit 1;; esac
card=$(mcn_card) || { echo "Insert the PQ Patches SD card."; exit 1; }
root=$card/PQ-Patches-Logs
stamp=$(/bin/date -t 2>/dev/null)
case "$stamp" in ''|*[!0-9]*) stamp=undated;; esac
reserve() {
  [ ! -L "$root" ] && mkdir -p "$root" || return 1
  seq=1
  while [ "$seq" -le 999 ]; do
    name=$stamp-$action-$seq
    dir=$root/$name
    if mkdir "$dir" 2>/dev/null; then
      file=$dir/$action.txt
      echo "PQ Patches rc.5 diagnostics v3 | $action | radio epoch $stamp | run $seq" > "$file" &&
        [ -s "$file" ] && sync
      return $?
    fi
    [ -d "$dir" ] || return 1
    seq=$((seq+1))
  done
  return 1
}
if ! reserve; then
  echo "Cannot create log. Check SD space and write protection."
  [ "$action" = restore ] || exit 1
  echo "Continuing recovery without logging."
  exec ksh "$scripts/pq_main.sh" restore
fi
echo "Starting $action. Keep power and SD connected."
echo "PQ-Patches-Logs/$name"
# Keep stderr distinct for Install so even an unrecognized tool error vetoes reboot.
export PQ_SCREEN=yes
verified=no
if [ "$action" = install ]; then
  err=$dir/install.stderr
  ksh "$scripts/pq_main.sh" "$action" 3>&1 >> "$file" 2> "$err"
  rc=$?
  if [ ! -f "$err" ] || [ -s "$err" ]; then
    cat "$err" >> "$file" && rm -f "$err"
    echo "WARNING installer stderr. Automatic reboot blocked." >> "$file"
  elif rm -f "$err" && [ "$rc" = 0 ]; then
    case "$(tail -n 1 "$file")" in
      "PQ Patches installed permanently. Verified NAV"|"PQ Patches installed permanently. Verified PLUS")
        grep -Ei '(^|[^a-z])(warning|error|failed|stop|aborted|fatal|rollback|rolled back)([^a-z]|$)' "$file" >/dev/null
        [ "$?" = 1 ] && verified=yes ;;
    esac
  fi
  if [ "$rc" = 0 ] && [ "$verified" != yes ]; then
    echo "STOP No clean success confirmation. Check Diagnostics." >> "$file"
    rc=1
  fi
else
  ksh "$scripts/pq_main.sh" "$action" 3>&1 >> "$file" 2>&1
  rc=$?
fi
end=$(/bin/date -t 2>/dev/null)
marker="END $action exit=$rc time=$end"
if echo "$marker" >> "$file" && sync && [ "$(tail -n 1 "$file")" = "$marker" ]; then
  tail -n 9 "$file" || exit 1
  case "$action/$rc" in
    restore/2) echo "NEXT Restart manually, then select Uninstall again." ;;
    */0) ;;
    *) echo "Paused. Keep this report and your backups." ;;
  esac
  echo "Saved PQ-Patches-Logs/$name/$action.txt"
else
  echo "WARNING incomplete log. Worker exit $rc. Check status before retrying."
  exit 1
fi
if [ "$action" = install ] && [ "$rc" = 0 ] && [ "$verified" = yes ]; then
  helper=$scripts/util_reboot.sh
  if [ ! -s "$helper" ] || [ ! -r "$helper" ] || [ -L "$helper" ] || ! sync; then
    echo "No automatic reboot. Check Toolbox and Diagnostics."
    exit 1
  fi
  echo "Install verified. Restarting radio. Keep power on."
  ksh "$helper" || { echo "Restart request failed. Check Diagnostics."; exit 1; }
fi
exit "$rc"
