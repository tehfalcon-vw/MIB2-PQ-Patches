#!/bin/ksh
# PQ Patches. Derived from Anton Perk's mst2-cluster-nav installer.
# CC BY-NC-SA 4.0. See NOTICE and LICENSE in custom/mst2-cluster-nav.
scripts=/tsd/etc/persistence/esd/scripts
. "$scripts/mcn_common.sh" || exit 1
action=$1
pq_abort() { echo "STOP $*"; exit 1; }
CARD=$(mcn_card) || pq_abort "Insert PQ Patches SD."
STATE=/tsd/hmi/Resources/.pq0478dots
BACK=$MCN/backup
SDCOPY=$CARD/PQ-Patches-backup
GAL=libext.google.gal.receiver.so
LIBS="libmcn_sal.so libmcn_ipod.so $GAL"
JAR=mst2-cluster-nav.jar
dots() { [ "$profile_key" = CN-nav ] && { [ ! -e "$STATE" ]; return $?; }; ksh "$scripts/pq_dots.sh" "$1"; }
owned() { [ -f "$MCN/pq-owner" ] && [ "$(cat "$MCN/pq-owner")" = "$PQ_MANIFEST" ]; }
check() {
  [ "$(mcn_sum "$SRC/MANIFEST")" = "$PQ_MANIFEST" ] || pq_abort "Card version or manifest mismatch."
  mcn_verify_card "$SRC" && mcn_arm_so "$SRC/$GAL" || pq_abort "Damaged SD payload."
  mcn_check_version && mcn_check_unit "$SRC/preload.list" || pq_abort "Requires original $expected_train $variant firmware."
  if ! mcn_check_firmware "$SRC/firmware.list"; then
    [ "$action" = restore ] || pq_stock_stop "Non-stock or missing firmware file."
    pq_abort "Requires original $expected_train $variant firmware."
  fi
  for path in "$MCN" "$LIBDIR" "$HMI_SH" "$BUNDLES" "$CPU_CONF" "$HMI_BAK" "$STATE" "$BACK"; do
    [ ! -L "$path" ] && [ ! -L "$path.mcn" ] || pq_abort "Unexpected link $path"
  done
}
registered() {
  mcn_dots_ready && grep -q '^Bundle.Startup.Lateload = .*,58$' "$BUNDLES" &&
    grep -q "^Bundle.Name.58 = ClusterNav" "$BUNDLES" &&
    grep -q "$LIBDIR/libmcn_sal.so" "$CPU_CONF" &&
    grep -q "$LIBDIR:/tsd/lib/sal/gal" "$CPU_CONF" &&
    cmp -s "$SRC/$JAR" "$MCN/$JAR" || return 1
  for lib in $LIBS; do cmp -s "$SRC/$lib" "$LIBDIR/$lib" || return 1; done
}
fresh() {
  if mcn_traces || [ -e "$MCN" ] || [ -e "$LIBDIR" ] || [ -e "$STATE" ]; then
    if owned; then pq_abort "PQ Patches already installed. Use Restore first."; fi
    pq_stock_stop "Existing cluster patch or leftovers. Keep R4 recovery media."
  fi
  for v in /media/mp00?; do
    [ ! -e "$v/mst2-cluster-nav-disable" ] && [ ! -e "$v/pq0478-dots-restore" ] || pq_abort "Remove recovery card."
    [ "$v" = "$CARD" ] || [ ! -e "$v/custom/mst2-cluster-nav" ] || pq_abort "Use one patch card."
  done
  pq_phone_startup
  if mcn_navignore_lines; then pq_stock_stop "Dual navigation enabled."; fi
  if grep -Eq '^Bundle\.(Name|Activator)\.58 *=' "$BUNDLES" ||
     ! grep -q '^Bundle\.Startup\.Lateload = ' "$BUNDLES" ||
     grep '^Bundle\.Startup\.Lateload = ' "$BUNDLES" | grep -Eq '([, ]58)(,|$)' ; then pq_abort "Bundle 58 conflict or unexpected bundle list."; fi
}
. "$scripts/pq_report.sh" || exit 1
stage() {
  echo "STEP $(/bin/date -t) $*"
  sync || pq_abort "Stage sync failed. Keep power on."
}
echo "PQ Patches Regional preview | diagnostics v2"
pq_history
if [ "$action" = diagnose ] && [ -e /tsd/var/pq-patches.lock ]; then
  echo "Install or Restore lock present in /tsd/var. Check for an interrupted run."
fi
pq_detect
if ! pq_select "$CARD"; then
  if [ "$action" = diagnose ]; then
    SRC=$CARD/missing
    pq_inventory
  fi
  if [ "$action" != restore ] && [ "$variant" = unknown ] &&
     [ "$best" -ge 3 ]; then
    pq_stock_stop "${phone_issue:-Mixed or modified runtime} differs from stock."
  fi
  pq_abort "Selection failed. Preserve the report."
fi
echo "Selected $profile_key"
case "$profile_key" in
  CN-nav) echo "Factory dots preserved" ;;
esac
case "$profile_key" in EU-*|CN-*) echo "WirelessBridge excluded. Wired projection only." ;; esac
if [ "$action" != restore ]; then
  [ ! -e /tsd/var/wireless-aa ] && [ ! -L /tsd/var/wireless-aa ] || pq_abort "WirelessBridge detected. Restore it first."
  for wb in /tsd/bin/system/startup /tsd/etc/networking/pf.conf /tsd/etc/networking/pf_wlan.conf; do
    [ -e "$wb" ] || continue
    grep -q 'BEGIN wireless-aa' "$wb"
    [ "$?" = 1 ] || pq_abort "Check WirelessBridge in $wb before installing."
  done
fi
report() {
  pq_inventory
  echo "Manifest $(mcn_sum "$SRC/MANIFEST") expected $PQ_MANIFEST"
  check
  for entry in $entries; do
    if [ "$entry" = profile1 ]; then expected=$PQ1; else expected=$PQ2; fi
    profile=$payload/PQDots/$entry
    [ "$(mcn_sum "$profile")" = "$expected" ] || pq_abort "Damaged $entry"
    ( read map || exit 1
      while read rel old asset planned; do
        actual=$(mcn_sum "$payload/PQDots/$asset")
        echo "SD $asset $actual expected $planned"
        [ "$actual" = "$planned" ] || exit 1
      done
    ) < "$profile" || pq_abort "SD resource missing or damaged"
  done
  if [ -d "$STATE" ]; then dots status || pq_abort "Dots check failed"
  else dots probe || pq_abort "Dots preflight failed"; fi
  if owned; then
    [ "$profile_key" = CN-nav ] || [ -d "$STATE" ] || pq_abort "Dots absent or emergency restore used"
    registered && echo "Registration and libraries OK" || pq_abort "Registration or installed files differ"
    [ -e "$MCN/enabled" ] || pq_abort "Disabled or incomplete"
  else fresh; echo "Base installation checks passed"; fi
}
if [ "$action" = diagnose ]; then
  report
  exit $?
fi
case "$action" in install|restore) ;; *) pq_abort "Unknown action";; esac
# QNX /dev/shmem supports flat files only. Use the writable data partition
# for atomic mkdir. Never remove a pre-existing lock, even after a restart.
lock=/tsd/var/pq-patches.lock
if ! mkdir "$lock"; then
  if [ -d "$lock" ] && [ ! -L "$lock" ]; then
    pq_abort "Install or Restore lock exists. Check Diagnostics before retrying."
  fi
  pq_abort "Cannot create $lock. Check /tsd/var storage."
fi
rw=no
finish() {
  cleanup=0
  [ "$rw" = no ] || mcn_mount_ro || cleanup=1
  rm -f "$lock/compare" && rmdir "$lock" && sync || cleanup=1
  return "$cleanup"
}
trap finish EXIT
trap 'exit 1' HUP INT TERM
[ "$variant" != PLUS ] || echo "Experimental PLUS - NavSD cluster required"
stage "Verify SD and $variant firmware"
check
# Never overwrite later edits. Require an exact original after removing our additions.
original() {
  [ -s "$BACK/$2" ] && [ ! -L "$BACK/$2" ] && [ ! -L "$1" ] &&
    "$3" "$1" > "$lock/compare" && cmp -s "$lock/compare" "$BACK/$2" || return 1
  [ "$phase" = inspect ] && return 0
  cmp -s "$1" "$BACK/$2" && return 0
  cp -p "$BACK/$2" "$1.mcn" && cmp -s "$1.mcn" "$BACK/$2" && mv -f "$1.mcn" "$1"
}
originals() {
  original "$CPU_CONF" cpu.conf mcn_unpreload_conf &&
    original "$BUNDLES" bundles.properties mcn_bundles_remove &&
    original "$HMI_SH" runHMI.sh mcn_strip_block || return 1
  [ ! -f "$BACK/runHMI.sh.bak" ] || original "$HMI_BAK" runHMI.sh.bak mcn_strip_block
}
undo() {
  owned || pq_abort "No matching PQ Patches install."
  stage "Restore preflight and backup comparison"
  phase=inspect
  originals || pq_abort "Base files changed or backup missing. Preserve backups."
  if [ -e "$STATE" ]; then dots restore || pq_abort "Keep SD and guard. Dots recovery incomplete."; fi
  rw=yes
  mcn_mount_rw || pq_abort "Cannot mount system"
  stage "Restore startup files"
  phase=restore
  originals && ! mcn_traces && sync || pq_abort "Incomplete restore. Keep backups and do not reboot."
  for lib in $LIBS; do rm -f "$LIBDIR/$lib" "$LIBDIR/$lib.new"; done
  if [ -d "$LIBDIR" ]; then rmdir "$LIBDIR" || pq_abort "Unexpected library files preserved."; fi
  [ ! -e "$MCN.removed.$$" ] || pq_abort "Retired folder already exists. Originals restored."
  mv "$MCN" "$MCN.removed.$$" || pq_abort "Could not retire patch directory"
  rm -f "$MCN.removed.$$/enabled"
  echo "Startup and resources restored. Previous patch retained in $MCN.removed.$$"
}
if [ "$action" = restore ]; then
  undo
  trap - EXIT
  finish || pq_abort "Restore cleanup failed. Check storage before reboot."
  echo "Restore complete. Reboot."
  exit 0
fi
fresh
stage "Check profile and save originals"
echo "Checking resources and backing up originals. Keep power on."
dots check || pq_abort "Dots preflight failed. No installation."
mkdir -p "$SDCOPY" || pq_abort "SD backup unavailable"
backup() {
  [ -s "$1" ] && [ ! -e "$1.mcn" ] && [ ! -L "$1.mcn" ] || return 1
  if [ ! -e "$SDCOPY/$2" ]; then cp "$1" "$SDCOPY/$2" || return 1; fi
  cmp -s "$1" "$SDCOPY/$2"
}
backup "$CPU_CONF" cpu.conf && backup "$HMI_SH" runHMI.sh && backup "$BUNDLES" bundles.properties &&
  { [ ! -e "$HMI_BAK" ] || backup "$HMI_BAK" runHMI.sh.bak; } && sync || pq_abort "Use a fresh card or check backups."
stage "Create local recovery copies"
mkdir "$MCN" && mkdir "$BACK" || pq_abort "Cannot create backup area."
for file in "$CPU_CONF" "$HMI_SH" "$BUNDLES" "$HMI_BAK"; do
  [ -e "$file" ] || continue
  cp -p "$file" "$BACK/" && cmp -s "$file" "$BACK/${file##*/}" || pq_abort "Backup failed before registration."
done
touch "$MCN/installing" && echo "$PQ_MANIFEST" > "$MCN/pq-owner" && owned && sync || pq_abort "Backup storage failed."
install_cluster() {
  stage "Stage cluster JAR and native libraries"
  mkdir "$LIBDIR" && mcn_put "$SRC/$JAR" "$MCN/$JAR" 644 && mcn_put_commit "$MCN/$JAR" || return 1
  for lib in $LIBS; do
    mcn_put "$SRC/$lib" "$LIBDIR/$lib" 755 && mcn_put_commit "$LIBDIR/$lib" || return 1
  done
  stage "Register guard, bundle, SAL and AA override"
  echo arrows > "$MCN/mode" && sync &&
    mcn_rewrite "$HMI_SH" mcn_strip_block mcn_hmi_with_block "$SRC/runHMI.block" &&
    mcn_bak_with_block "$SRC/runHMI.block" && mcn_dots_ready &&
    mcn_rewrite "$BUNDLES" mcn_bundles_remove mcn_bundles_with_block "$SRC/bundles.block" &&
    mcn_rewrite "$CPU_CONF" mcn_unpreload_conf mcn_conf_with_preload "$SRC/preload.list" &&
    registered && sync
}
rw=yes
mcn_mount_rw && install_cluster || { undo; pq_abort "Registration failed and was rolled back."; }
mcn_mount_ro || { undo; pq_abort "Remount failed. Check rollback."; }
rw=no
stage "Apply profile and enable permanent startup"
phase=inspect
if ! dots install || ! dots status || ! owned || ! registered || ! originals ||
   [ "$(cat "$MCN/mode")" != arrows ] || ! touch "$MCN/enabled" || ! sync || ! rm "$MCN/installing" || ! sync; then
  undo
  pq_abort "Install failed and was rolled back."
fi
[ -f "$MCN/enabled" ] && [ ! -e "$MCN/installing" ] || pq_abort "Activation check failed."
trap - EXIT
finish || pq_abort "Final cleanup or sync failed."
echo "PQ Patches installed permanently. Verified $variant"
