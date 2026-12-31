#!/bin/ksh
# PQ Patches. Derived from Anton Perk's mst2-cluster-nav installer.
# CC BY-NC-SA 4.0. See NOTICE and LICENSE in custom/mst2-cluster-nav.
scripts=/tsd/etc/persistence/esd/scripts
. "$scripts/mcn_common.sh" || exit 1
action=$1
progress() {
  echo "$*"
  if [ "$PQ_SCREEN" = yes ]; then echo "$*" >&3; fi
}
pq_abort() {
  echo "STOP $*"
  case "$*" in
    *lock*|*interrupted*) echo "Keep the SD and power connected. Do not clear locks." ;;
    *"already installed"*) echo "Use Uninstall on the original installer card." ;;
    *"No matching"*) echo "Use the installer that made the backups." ;;
    *"awaiting"*|*"Awaiting"*|*"receipt"*) echo "Keep backups. Removal is still pending." ;;
    *"rolled back"*) echo "Run Diagnostics before another attempt." ;;
    *"SD"*|*"Card"*) echo "Keep backups. Check the matching combined ZIP and SD." ;;
    *"skin"*|*"Dots"*) echo "Check skin1 and the original skin backup." ;;
    *) echo "Keep backups. Save the report before retrying." ;;
  esac
  exit 1
}
CARD=$(mcn_card) || pq_abort "Insert PQ Patches SD."
for worker in pq_main.sh pq_report.sh pq_record.sh pq_dots.sh; do
  cmp -s "$CARD/custom/greenmenu/scripts/$worker" "$scripts/$worker" ||
    pq_abort "SD and menu differ at $worker. Use the matching card."
done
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
  wb_inputs || pq_abort "WirelessBridge inputs differ."
  mcn_verify_card "$SRC" && mcn_arm_so "$SRC/$GAL" || pq_abort "Damaged SD payload."
  mcn_check_version && mcn_check_unit "$SRC/preload.list" || pq_abort "Requires original $expected_train $variant firmware."
  [ "$(mcn_sum "$SRC/firmware.list")" = "$PQ_FW" ] || pq_abort "Wrong SD firmware.list for $profile_key."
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
  wb_fresh || pq_abort "WirelessBridge requires stock configuration."
  pq_phone_startup
  if mcn_navignore_lines; then pq_stock_stop "Dual navigation enabled."; fi
  if grep -Eq '^Bundle\.(Name|Activator)\.58 *=' "$BUNDLES" ||
     ! grep -q '^Bundle\.Startup\.Lateload = ' "$BUNDLES" ||
     grep '^Bundle\.Startup\.Lateload = ' "$BUNDLES" | grep -Eq '([, ]58)(,|$)' ; then pq_abort "Bundle 58 conflict or unexpected bundle list."; fi
}
. "$scripts/pq_report.sh" || exit 1
pq_step=0
stage() {
  pq_step=$((pq_step + 1))
  progress "Step $pq_step  $*"
  sync || pq_abort "Stage sync failed. Keep power on."
}
echo "PQ Patches rc.6 | Diagnostics v3"
pq_history
if [ "$action" = diagnose ] && [ -e /tsd/var/pq-patches.lock ]; then
  lock_seen=yes
  echo "Busy or interrupted operation in /tsd/var."
fi
progress "Identifying region and NAV or PLUS. Keep power on."
pq_detect || pq_abort "Ambiguous firmware. No profile selected."
if ! pq_select "$CARD"; then
  if [ "$action" = diagnose ]; then
    SRC=$CARD/missing
    pq_inventory
  fi
  if [ "$variant" = unknown ]; then
    if [ "$best" -ge 3 ] && [ "$ties" = 1 ]; then
      echo "Closest profile $nearest matches $best of 6 files."
      echo "Different or missing$differences"
      pq_abort "Mixed or modified firmware. Check stock files first."
    fi
    pq_abort "Unsupported or mixed radio. Check full train $train."
  fi
  if [ "$train" != unknown ] && [ "$train" != "$expected_train" ]; then
    pq_abort "Reported $train differs from $expected_train."
  fi
  pq_abort "SD layout for $profile_key is incomplete. Check PQPlus and PQRegions."
fi
progress "Selected $profile_key"
progress "$expected_train | $variant | HMI $(mcn_hmi_version)"
[ "$lock_seen" != yes ] || pq_abort "Busy or interrupted. Check the last operation log."
case "$profile_key" in
  CN-nav) plan="Wireless Android Auto and factory dots" ;;
  EU-*) plan="Wireless Android Auto and CN dots" ;;
  *) plan="Wired Android Auto and CN dots" ;;
esac
progress "CarPlay + Android Auto cluster guidance"
progress "$plan"
case "$profile_key" in
  CN-nav) echo "Factory dots preserved" ;;
esac
# INCLUDE_BRIDGE
if [ "$action" != restore ] && { [ -z "$wid" ] || ! owned; }; then
  [ ! -e /tsd/var/wireless-aa ] && [ ! -L /tsd/var/wireless-aa ] || pq_abort "WirelessBridge detected. Restore it first."
  for conflict_path in /tsd/bin/system/startup /tsd/etc/networking/pf.conf /tsd/etc/networking/pf_wlan.conf; do
    [ -e "$conflict_path" ] || continue
    grep -q 'BEGIN wireless-aa' "$conflict_path"
    [ "$?" = 1 ] || pq_abort "Check WirelessBridge in $conflict_path before installing."
  done
fi
report() {
  progress "Checking firmware, SD and existing patches."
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
  if owned; then
    [ ! -e "$MCN/installing" ] || pq_abort "Interrupted install. Use Uninstall with this SD."
    wb_status || pq_abort "Wireless check incomplete. Keep original SD."
    [ -e "$MCN/enabled" ] || pq_abort "Disabled by recovery. Use Uninstall to finish."
  fi
  if [ -d "$STATE" ]; then dots status || pq_abort "Dots check failed"
  else dots probe || pq_abort "Dots preflight failed"; fi
  if owned; then
    [ "$profile_key" = CN-nav ] || [ -d "$STATE" ] || pq_abort "Dots absent or emergency restore used"
    for part in cpu.conf bundles.properties runHMI.sh; do
      [ -s "$BACK/$part" ] && [ ! -L "$BACK/$part" ] || pq_abort "Missing local backup $part. Preserve SD."
      cmp -s "$BACK/$part" "$SDCOPY/$part" || pq_abort "SD and radio backups differ for $part."
    done
    for part in $LIBS; do
      cmp -s "$SRC/$part" "$LIBDIR/$part" || pq_abort "Installed library differs $part"
    done
    cmp -s "$SRC/$JAR" "$MCN/$JAR" || pq_abort "Cluster application missing or changed."
    registered && echo "Registration and libraries OK" || pq_abort "Check startup guard, bundle 58 and phone services."
    for flag in installing off-sal off-ipod off-dm off-reason; do
      [ ! -e "$MCN/$flag" ] || pq_abort "Guard flag $flag present. Use Uninstall."
    done
    [ -f "$MCN/enabled" ] || pq_abort "Patch disabled. Use Uninstall to finish cleanup."
    echo "PASS $profile_key installed files verified."
    echo "$plan"
    [ -z "$wifi_hint" ] || echo "$wifi_hint"
  else
    fresh
    echo "PASS $profile_key ready for Install."
    echo "$plan"
    echo "Confirm Bluetooth and skin patches are removed."
  fi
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
  echo "Checking original $2"
  [ -s "$BACK/$2" ] && [ ! -L "$BACK/$2" ] && [ ! -L "$1" ] &&
    "$3" "$1" > "$lock/compare" && cmp -s "$lock/compare" "$BACK/$2" || { echo "Changed file or missing backup $2"; return 1; }
  [ "$phase" = inspect ] && return 0
  cmp -s "$1" "$BACK/$2" && return 0
  [ ! -e "$1.mcn" ] && [ ! -L "$1.mcn" ] && cp -p "$BACK/$2" "$1.mcn" && cmp -s "$1.mcn" "$BACK/$2" && mv -f "$1.mcn" "$1"
}
originals() {
  original "$CPU_CONF" cpu.conf mcn_unpreload_conf &&
    original "$BUNDLES" bundles.properties mcn_bundles_remove &&
    original "$HMI_SH" runHMI.sh mcn_strip_block || return 1
  if [ -e "$HMI_BAK" ] || [ -e "$BACK/runHMI.sh.bak" ]; then
    [ -f "$BACK/runHMI.sh.bak" ] || return 1
    original "$HMI_BAK" runHMI.sh.bak mcn_strip_block || return 1
  fi
  return 0
}
undo() {
  owned || pq_abort "No matching PQ Patches install."
  stage "Restore preflight and backup comparison"
  phase=inspect
  originals || pq_abort "Base files changed or backup missing. Preserve backups."
  if [ -n "$wid" ]; then progress "Checking wireless backups and Bluetooth recovery."; fi
  wb_recover || pq_abort "Wireless recovery incomplete. Preserve backups."
  if [ -e "$STATE" ]; then
    progress "Restoring original skin and configuration."
    dots restore || pq_abort "Keep SD and guard. Dots recovery incomplete."; fi
  rw=yes
  mcn_mount_rw || pq_abort "Cannot mount system"
  stage "Restore original startup and phone services"
  phase=restore
  wb_unpublish && originals && ! mcn_traces && sync || pq_abort "Incomplete restore. Keep backups and do not reboot."
  for lib in $LIBS; do rm -f "$LIBDIR/$lib" "$LIBDIR/$lib.new"; done
  if [ -d "$LIBDIR" ]; then rmdir "$LIBDIR" || pq_abort "Unexpected library files preserved."; fi
  [ ! -e "$MCN.removed.$$" ] && [ ! -L "$MCN.removed.$$" ] || pq_abort "Retired folder already exists. Originals restored."
  mv "$MCN" "$MCN.removed.$$" || pq_abort "Could not retire patch directory"
  rm -f "$MCN.removed.$$/enabled"
  echo "Startup and resources restored. Previous patch retained in $MCN.removed.$$"
}
if [ "$action" = restore ]; then
  undo
  trap - EXIT
  finish || pq_abort "Restore cleanup failed. Check storage before reboot."
  echo "Uninstall complete. Restart the radio manually."
  exit 0
fi
fresh
stage "Verify the skin and save originals to SD"
echo "Checking resources and backing up originals. Keep power on."
dots check || pq_abort "Dots preflight failed. No installation."
[ ! -L "$SDCOPY" ] && mkdir -p "$SDCOPY" || pq_abort "SD backup unavailable"
backup() {
  [ -s "$1" ] && [ ! -e "$1.mcn" ] && [ ! -L "$1.mcn" ] || return 1
  [ ! -L "$SDCOPY/$2" ] || return 1
  if [ ! -e "$SDCOPY/$2" ]; then cp "$1" "$SDCOPY/$2" || return 1; fi
  cmp -s "$1" "$SDCOPY/$2"
}
backup "$CPU_CONF" cpu.conf && backup "$HMI_SH" runHMI.sh && backup "$BUNDLES" bundles.properties &&
  { [ ! -e "$HMI_BAK" ] || backup "$HMI_BAK" runHMI.sh.bak; } && sync || pq_abort "Use a fresh card or check backups."
stage "Save recovery copies on the radio"
mkdir "$MCN" && mkdir "$BACK" || pq_abort "Cannot create backup area."
for file in "$CPU_CONF" "$HMI_SH" "$BUNDLES" "$HMI_BAK"; do
  [ -e "$file" ] || continue
  cp -p "$file" "$BACK/" && cmp -s "$file" "$BACK/${file##*/}" || pq_abort "Backup failed before registration."
done
touch "$MCN/installing" && echo "$PQ_MANIFEST" > "$MCN/pq-owner" && owned && sync || pq_abort "Backup storage failed."
[ -z "$wid" ] || progress "Backing up network settings and staging wireless AA."
wb_stage || { undo; pq_abort "Wireless staging failed."; }
install_cluster() {
  stage "Copy cluster app and phone libraries"
  mkdir "$LIBDIR" && mcn_put "$SRC/$JAR" "$MCN/$JAR" 644 && mcn_put_commit "$MCN/$JAR" || return 1
  for lib in $LIBS; do
    mcn_put "$SRC/$lib" "$LIBDIR/$lib" 755 && mcn_put_commit "$LIBDIR/$lib" || return 1
  done
  stage "Set up recovery guard, CarPlay and Android Auto"
  echo arrows > "$MCN/mode" && sync &&
    mcn_rewrite "$HMI_SH" mcn_strip_block mcn_hmi_with_block "$SRC/runHMI.block" &&
    mcn_bak_with_block "$SRC/runHMI.block" && mcn_dots_ready &&
    mcn_rewrite "$BUNDLES" mcn_bundles_remove mcn_bundles_with_block "$SRC/bundles.block" &&
    mcn_rewrite "$CPU_CONF" mcn_unpreload_conf mcn_conf_with_preload "$SRC/preload.list" &&
    registered && sync
}
rw=yes
mcn_mount_rw && install_cluster && wb_publish || { undo; pq_abort "Registration failed and was rolled back."; }
mcn_mount_ro || { undo; pq_abort "Remount failed. Check rollback."; }
rw=no
stage "Verify screen resources and enable startup"
phase=inspect
if ! dots install || ! dots status || ! owned || ! registered || ! originals ||
   [ "$(cat "$MCN/mode")" != arrows ] || ! touch "$MCN/enabled" || ! sync || ! rm "$MCN/installing" || ! sync; then
  undo
  pq_abort "Install failed and was rolled back."
fi
[ -f "$MCN/enabled" ] && [ ! -e "$MCN/installing" ] || pq_abort "Activation check failed."
[ -z "$wid" ] || progress "Checking wireless files before activation."
wb_enable || { undo; pq_abort "Wireless activation failed."; }
trap - EXIT
finish || pq_abort "Final cleanup or sync failed."
echo "$profile_key | $plan"
echo "PQ Patches installed permanently. Verified $variant"
