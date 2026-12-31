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
      echo "PQ Patches rc.6 diagnostics v3 | $action | radio epoch $stamp | run $seq" > "$file" &&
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
# US P0478T logs paired signal-handler registrations when awk starts.
# Reconstruct and compare every byte so partial records, binary data and
# additional diagnostics still veto reboot. Do not invoke awk to check awk.
awk_trace_pairs() {
  prefix='awk:1:SignalAction:libsigsevfix.so.1@sigaction+0x44(0x000037e8):SignalAction_2(pid=0, sigstub=1019c34, signo='
  while IFS= read -r denied; do
    IFS= read -r allowed || return 1
    addr=${denied#*act=}
    addr=${addr%%,*}
    case "$addr" in
      ffb80|ffb90) ;;
      *) return 1 ;;
    esac
    print -r -- "${prefix}11, act=$addr, oact=$addr) denied" || return 1
    print -r -- "${prefix}10, act=$addr, oact=$addr) allowed" || return 1
  done
}
install_stderr_ok() {
  [ -f "$err" ] && [ ! -L "$err" ] || return 1
  if [ ! -s "$err" ]; then
    rm -f "$err"
    return $?
  fi
  [ "$rc" = 0 ] && [ "$(tail -n 1 "$file")" = "PQ Patches installed permanently. Verified NAV" ] &&
    grep '^Selected US-nav$' "$file" >/dev/null &&
    awk_trace_pairs < "$err" > "$dir/trace.check" &&
    cmp -s "$dir/trace.check" "$err" && rm -f "$dir/trace.check"
  # Keep recognized traces in install.stderr beside the success log.
}
verified=no
if [ "$action" = install ]; then
  err=$dir/install.stderr
  ksh "$scripts/pq_main.sh" "$action" 3>&1 >> "$file" 2> "$err"
  rc=$?
  if ! install_stderr_ok; then
    cat "$err" >> "$file" && rm -f "$err"
    echo "WARNING installer stderr. Automatic reboot blocked." >> "$file"
  elif [ "$rc" = 0 ]; then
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
