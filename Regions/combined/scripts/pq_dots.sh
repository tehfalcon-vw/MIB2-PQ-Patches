#!/bin/ksh
. /tsd/etc/persistence/esd/scripts/mcn_common.sh || exit 1
fail() { echo "Dots stopped. $*"; exit 1; }
mode=$1
case "$mode" in install|restore|check|status|probe) ;; *) exit 1;; esac
card=$(mcn_card) || fail "Insert PQ Patches SD"
. /tsd/etc/persistence/esd/scripts/pq_report.sh || exit 1
pq_detect > /dev/null
pq_select "$card" || fail "Cannot select matching payload"
pack=$payload/PQDots
fw=$SRC/firmware.list
res=/tsd/hmi/Resources
state=$res/.pq0478dots
skin=$res/skin1
cfg=/tsd/hmi/HMI/res/configurationmanager.res
good() { [ -f "$1" ] && [ ! -L "$1" ] && [ "$(mcn_sum "$1")" = "$2" ]; }

target=$cfg
[ -e "$target" ] || target=$cfg.pq0478before
id=$(mcn_sum "$target")
case "$profile_key/$id" in
 US-nav/5aa97b9ec8250100|US-nav/3be02ff736260100) selected=profile1; expected=$PQ1 ;;
 US-nav/0640658fc8250100|US-nav/670931e636260100) selected=profile2; expected=$PQ2 ;;
 US-plus/66e94490ca020100|US-plus/138e632a38030100) selected=profile1; expected=$PQ1 ;;
 EU-nav/f60944d178310100|EU-nav/b5314d17e6310100) selected=profile1; expected=$PQ1 ;;
 EU-plus/fcba1d8846080100|EU-plus/381a35eeb4080100) selected=profile1; expected=$PQ1 ;;
 RoA-plus/17af53b1fcf90000) selected=profile1; expected=$PQ1 ;;
 *) fail "Changed configurationmanager.res $id. Check skin patches." ;;
esac
echo "CN dots $variant $selected configuration $id"
selected_backup=$selected
[ "$variant" != PLUS ] || selected_backup=plus1
case "$profile_key" in US-*) ;; *) selected_backup=$profile_key-$selected ;; esac
prof=$pack/$selected
good "$prof" "$expected" && good "$fw" "$PQ_FW" || fail "Check SD profile"
read mapid < "$prof"
good "$res/skin0/imageidmap.res" "$mapid" || fail "Unexpected skin0 imageidmap.res. Check skin patches."
[ ! -L "$skin" ] && [ ! -L "$skin/view" ] && [ ! -L "$state" ] || fail "Unexpected link"
# Each file has a verified sibling backup until all originals have been restored.
walk() {
 read header || return 1
 count=0
 while read rel orig asset changed; do
   count=$((count+1))
   live=$skin/$rel
   [ "$rel" != configurationmanager.res ] || live=$cfg
   before=$live.pq0478before
   stage=$live.pq0478new
   copy=$card/PQDots-backup/$selected_backup/$asset
   [ ! -L "$live" ] && [ ! -L "$before" ] && [ ! -L "$stage" ] || return 1
   case "$1" in
    status)
      echo "$rel live $(mcn_sum "$live") expected $changed"
      good "$live" "$changed" && good "$before" "$orig" || return 1 ;;
    pre)
      echo "Checking $rel"
      good "$live" "$orig" || { echo "$rel actual $(mcn_sum "$live") expected $orig"; return 1; }
      good "$pack/$asset" "$changed" || { echo "Missing or damaged SD asset $asset"; return 1; }
      [ ! -e "$before" ] && [ ! -e "$stage" ] || return 1 ;;
    save)
      if [ -e "$copy" ]; then good "$copy" "$orig" || return 1
      else cp "$live" "$copy" && good "$copy" "$orig" || return 1; fi ;;
    prepare)
      cp "$live" "$before" && good "$before" "$orig" &&
        cp "$pack/$asset" "$stage" && chmod 644 "$stage" && good "$stage" "$changed" || return 1 ;;
    commit)
      mv -f "$stage" "$live" && good "$live" "$changed" || return 1 ;;
    inspect)
      if ! good "$live" "$orig"; then
        good "$live" "$changed" && good "$before" "$orig" || return 1
      fi ;;
    undo)
      if ! good "$live" "$orig"; then
        good "$before" "$orig" && mv -f "$before" "$live" && good "$live" "$orig" || return 1
      fi
      rm -f "$stage" "$before" || return 1 ;;
   esac
 done
 [ "$count" = 5 ]
}
restore_all() {
 walk inspect < "$prof" && walk undo < "$prof" && sync && rmdir "$state"
}
if [ "$mode" = status ]; then
 [ -d "$state" ] && walk status < "$prof" || fail "Installed skin or backup differs for $rel"
 exit 0
fi
if [ "$mode" != restore ]; then
 [ ! -e "$state" ] || fail "Restore previous dots first"
 [ "$mode" != install ] || mcn_dots_ready || fail "Install updated cluster package first for boot recovery"
 walk pre < "$prof" || fail "Check stock skin or SD file $rel"
 [ "$mode" != probe ] || exit 0
 mkdir -p "$card/PQDots-backup/$selected_backup" && walk save < "$prof" || fail "Check SD backup and space"
 [ "$mode" != check ] || exit 0
else
 [ -d "$state" ] || fail "No dots installation"
 walk inspect < "$prof" || fail "Skin or backup differs for $rel. Preserve SD."
fi
mcn_mount_rw || fail "Mount failed"
trap 'mcn_mount_ro' EXIT
if [ "$mode" = install ]; then
 mkdir "$state" || fail "Cannot reserve state"
 if ! walk prepare < "$prof" || ! sync || ! walk commit < "$prof"; then
   restore_all || fail "Rollback incomplete. Do not reboot. Keep SD and recover originals."
   fail "Rolled back. Check free space."
 fi
else
 restore_all || fail "Restore incomplete. Do not reboot. Preserve SD."
fi
mcn_mount_ro || fail "Cannot confirm read-only remount"
trap - EXIT
echo "CN dots $mode OK"
