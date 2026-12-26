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
      echo "PQ Patches diagnostics v2 | $action | radio epoch $stamp | run $seq" > "$file" &&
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
echo "Running $action. Keep power and SD connected until completion."
echo "PQ-Patches-Logs/$name"
ksh "$scripts/pq_main.sh" "$action" >> "$file" 2>&1
rc=$?
end=$(/bin/date -t 2>/dev/null)
marker="END $action exit=$rc time=$end"
if echo "$marker" >> "$file" && sync && [ "$(tail -n 1 "$file")" = "$marker" ]; then
  tail -n 7 "$file"
  echo "Saved PQ-Patches-Logs/$name/$action.txt"
else
  echo "WARNING incomplete log. Worker exit $rc. Check status before retrying."
fi
exit "$rc"
