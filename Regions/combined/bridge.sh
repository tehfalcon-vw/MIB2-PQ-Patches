# WirelessBridge joint transaction. Functions run inside the PQ worker lock.
wb=/tsd/var/wireless-aa
ws=$payload/WirelessBridge
wfiles="pf.conf pf_wlan.conf startup"
wstage=$MCN/wireless-stage
wmarker=$MCN/wireless-release
wid=
# PROFILES
wd=$wb/releases/$wid
wb_empty() { [ ! -e "$1" ] && [ ! -L "$1" ]; }
wb_file() { [ -f "$1" ] && [ ! -L "$1" ]; }
wb_pin() {
  wb_file "$1" && [ "$(mcn_sum "$1")" = "$2" ] && return 0
  echo "WirelessBridge mismatch $1"
  return 1
}
wb_paths() {
  case "$1" in
    startup) wp=/tsd/bin/system/startup ;;
    pf.conf|pf_wlan.conf) wp=/tsd/etc/networking/$1 ;;
    *) return 1 ;;
  esac
}
wb_inputs() {
  [ -n "$wid" ] || return 0
  [ ! -L "$ws" ] && [ ! -L /tsd/bin/system ] && [ ! -L /tsd/etc/networking ] || return 1
  for wpair in $wpins; do
    wb_pin "$ws/${wpair%:*}" "${wpair#*:}" || return 1
  done
  wb_pin /tsd/bin/wirelessadapter/tsd.mibstd2.system.wirelessadapter.main "$wwa" &&
    wb_pin /lib/libc.so.3 "$wlibc" && [ "$(cat "$ws/pq.owner")" = "$PQ_MANIFEST" ] &&
    cmp -s "$ws/pq.gal" "$SRC/$GAL" && cmp -s "$ws/pq.sal" "$SRC/libmcn_sal.so" || return 1
  echo "WirelessBridge $wid profile and SD verified"
}
wb_fresh() {
  [ -n "$wid" ] || return 0
  [ -r /dev/urandom ] || { echo "Bluetooth recovery needs /dev/urandom"; return 1; }
  wb_empty "$wb" && wb_empty "$wmarker" || { echo "Wireless state already exists"; return 1; }
  cmp -s "$CPU_CONF" "$ws/original.cpu.conf" || { echo "Expected stock cpu.conf"; return 1; }
  for wn in $wfiles; do
    wb_paths "$wn" && wb_file "$wp" && wb_empty "$wp.pq-new" &&
      cmp -s "$wp" "$ws/original.$wn" || { echo "Expected stock $wp"; return 1; }
  done
}
wb_layout() {
  wb_file "$wmarker" && [ "$(cat "$wmarker")" = "$wid" ] || return 1
  for wpath in "$wb" "$wb/run" "$wb/releases" "$wd"; do
    [ -d "$wpath" ] && [ ! -L "$wpath" ] || return 1
  done
  wb_file "$wb/current" && cmp -s "$wb/current" "$wmarker" && wb_file "$wb/mode" || return 1
  for wn in $wruntime; do
    wb_file "$wd/$wn" && cmp -s "$wd/$wn" "$ws/$wn" || { echo "WirelessBridge installed mismatch $wn"; return 1; }
  done
  for wn in run.sh select.sh wirelessadapter.waa wirelessadapter.restore sal.waa; do
    [ -x "$wd/$wn" ] || return 1
  done
}
wb_configs() {
  for wn in $wfiles; do
    echo "Checking wireless configuration $wn"
    wb_paths "$wn" && wb_file "$wp" && wb_file "$BACK/$wn" &&
      cmp -s "$BACK/$wn" "$ws/original.$wn" || { echo "Missing or damaged backup $wn"; return 1; }
    case "$1" in
      active) cmp -s "$wp" "$ws/$wn" || { echo "Unexpected edit to $wp. Preserving it."; return 1; } ;;
      original) cmp -s "$wp" "$BACK/$wn" || return 1 ;;
      either) cmp -s "$wp" "$BACK/$wn" || cmp -s "$wp" "$ws/$wn" || { echo "Unexpected edit to $wp. Preserving it."; return 1; } ;;
    esac
  done
}
wb_write() {
  wb_empty "$1.next" && (umask 077; set -C; echo "$2" > "$1.next") &&
    sync && mv -f "$1.next" "$1" && sync && [ "$(cat "$1")" = "$2" ]
}
wb_stage() {
  [ -n "$wid" ] || return 0
  wb_fresh || return 1
  for wn in $wfiles; do
    wb_paths "$wn" && backup "$wp" "$wn" && cp -p "$wp" "$BACK/$wn" || return 1
  done
  wb_configs original && mkdir "$wstage" && chmod 700 "$wstage" &&
    mkdir "$wstage/run" "$wstage/releases" "$wstage/releases/$wid" &&
    chmod 700 "$wstage/run" || return 1
  for wn in $wruntime; do
    wt=$wstage/releases/$wid/$wn
    cp "$ws/$wn" "$wt" && cmp -s "$ws/$wn" "$wt" || return 1
    case "$wn" in
      *.waa|*.restore|*.sh) chmod 700 "$wt" || return 1 ;;
      *) chmod 600 "$wt" || return 1 ;;
    esac
  done
  wb_write "$wstage/current" "$wid" && wb_write "$wstage/mode" disabled &&
    wb_write "$wmarker" "$wid" && wb_empty "$wb" && mv "$wstage" "$wb" && sync && wb_layout
}
# Copy attributes from live config, then replace only a known predecessor.
wb_replace() {
  cmp -s "$wp" "$1" && return 0
  wb_empty "$wp.pq-new" && cmp -s "$wp" "$2" && cp -p "$wp" "$wp.pq-new" || return 1
  if cat "$1" > "$wp.pq-new" && cmp -s "$wp.pq-new" "$1" && sync &&
     cmp -s "$wp" "$2" && mv -f "$wp.pq-new" "$wp"; then
    sync && cmp -s "$wp" "$1"
    return $?
  fi
  rm -f "$wp.pq-new"
  return 1
}
wb_publish() {
  [ -n "$wid" ] || return 0
  wb_layout && wb_configs original && cmp -s "$CPU_CONF" "$ws/pq.expected" || return 1
  for wn in $wfiles; do
    wb_paths "$wn" && wb_replace "$ws/$wn" "$BACK/$wn" || return 1
  done
  wb_configs active
}
wb_enable() {
  [ -n "$wid" ] || return 0
  wb_layout && wb_configs active && cmp -s "$CPU_CONF" "$wd/pq.expected" &&
    [ "$(cat "$wb/mode")" = disabled ] && wb_write "$wb/mode" normal
}
wb_status() {
  [ -n "$wid" ] || return 0
  wb_layout || { echo "Wireless files or owner differ. Keep matching SD."; return 1; }
  wb_configs active || return 1
  wmode=$(cat "$wb/mode") || return 1
  echo "WirelessBridge mode ${wmode%%:*}"
  case "$wmode" in
    normal) cmp -s "$CPU_CONF" "$wd/pq.expected" || { echo "Phone service configuration differs. Check cpu.conf."; return 1; } ;;
    restore:*) echo "Recovery scheduled. Restart, then select Uninstall again."; return 1 ;;
    restoring:*)
      if wb_receipt; then echo "Bluetooth recovery confirmed. Select Uninstall again."
      else echo "Waiting for Bluetooth. Keep backups. Check recovery instructions."; fi
      return 1 ;;
    pending|disabled) echo "Wireless disabled. Select Uninstall to finish."; return 1 ;;
    *) echo "Unknown wireless state. Preserve the original card."; return 1 ;;
  esac
  grep -q '^Active=true' /tsd/var/networking/wlanlastmode.conf 2>/dev/null &&
    grep -q '^WlanRole=1' /tsd/var/networking/wlanlastmode.conf 2>/dev/null ||
    wifi_hint="For wireless AA, turn on Wi-Fi in access point only mode."
}
wb_receipt() {
  wtoken=${wmode#*:}
  case "$wtoken" in *[!0-9a-f]*) return 1 ;; esac
  [ "${#wtoken}" = 32 ] && [ "$wmode" = "restoring:$wtoken" ] &&
    wb_file "$wb/run/restore-token" && wb_file "$wb/run/restore-result" &&
    [ "$(cat "$wb/run/restore-token")" = "$wtoken" ] &&
    cmp -s "$wb/run/restore-token" "$wb/run/restore-result" && wb_empty "$wb/run/wa.permit"
}
wb_recover() {
  [ -n "$wid" ] || return 0
  if wb_empty "$wb"; then
    # Either staged but never published, or already retired on a previous pass.
    if ! wb_empty "$wmarker"; then
      [ "$(cat "$wmarker")" = "$wid" ] && wb_configs original &&
        { [ -d "$wstage" ] || [ -d "$MCN/wireless-retired" ]; } || return 1
    else
      for wn in $wfiles; do
        wb_paths "$wn" && wb_file "$wp" && cmp -s "$wp" "$ws/original.$wn" || return 1
      done
    fi
    return 0
  fi
  wb_layout && wb_configs either || { echo "Wireless files or backups differ. No cleanup attempted."; return 1; }
  wmode=$(cat "$wb/mode") || return 1
  wt=$wb/run/restore-token
  wr=$wb/run/restore-result
  case "$wmode" in
    disabled) return 0 ;;
    normal|pending) ;;
    restore:*|restoring:*)
      wtoken=${wmode#*:}
      case "$wtoken" in *[!0-9a-f]*) return 1 ;; esac
      [ "${#wtoken}" = 32 ] && wb_file "$wt" && wb_file "$wr" &&
        [ "$(cat "$wt")" = "$wtoken" ] || return 1
      if wb_receipt; then
        echo "Bluetooth recovery receipt verified"
        wb_write "$wb/mode" disabled
        return $?
      fi
      if [ "$wmode" = "restore:$wtoken" ] || ! wb_empty /dev/shmem/wireless-aa.boot; then
        pq_abort "Awaiting Bluetooth receipt. Wait, then select Uninstall again."
      fi
      # A subsequent stock boot can safely retry an unconfirmed attempt.
      ;;
    *) return 1 ;;
  esac
  wb_configs active && wb_empty "$wb/mode.boot" || return 1
  wtoken=$(od -A n -N 16 -t x1 /dev/urandom | awk '{for(i=1;i<=NF;i++) printf "%s",$i}')
  [ "${#wtoken}" = 32 ] || return 1
  case "$wtoken" in *[!0-9a-f]*) return 1 ;; esac
  wb_write "$wb/mode" pending && rm -f "$wt" "$wr" &&
    wb_write "$wt" "$wtoken" && (umask 077; set -C; : > "$wr") && sync &&
    wb_write "$wb/mode" "restore:$wtoken" || return 1
  echo "Bluetooth recovery scheduled. Removal pending."
  echo "Reboot manually, wait for Bluetooth, then select Uninstall again."
  exit 2
}
wb_unpublish() {
  [ -n "$wid" ] || return 0
  wb_empty "$wb" && return 0
  wb_layout && wb_configs either && [ "$(cat "$wb/mode")" = disabled ] || return 1
  for wn in startup pf_wlan.conf pf.conf; do
    wb_paths "$wn" && wb_replace "$BACK/$wn" "$ws/$wn" || return 1
  done
  wb_configs original && wb_empty "$MCN/wireless-retired" &&
    mv "$wb" "$MCN/wireless-retired" && sync
}
