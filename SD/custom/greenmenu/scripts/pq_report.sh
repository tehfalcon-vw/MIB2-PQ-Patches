# Shared by Diagnostics and the installation log. Compare fixed system paths, never paths from the radio.
pq_id() {
  if [ ! -f "$1" ] || [ -L "$1" ]; then echo unavailable
  else mcn_sum "$1"; fi
}
pq_compare() {
  actual=$(pq_id "$1")
  tag=DIFF
  if [ "$actual" = "$2" ]; then tag=NAV; nav_hits=$((nav_hits+1)); fi
  if [ "$actual" = "$3" ]; then tag=PLUS; plus_hits=$((plus_hits+1)); fi
  case "$actual" in
    76b6b89e38d9c700|c49b6ddcc0070300|f184afe267350400|9220123a7ed28e00|138e632a38030100) tag=PLUS-patched ;;
    0640658fc8250100) tag=NAV-alternate ;;
    3be02ff736260100|670931e636260100|fe003d38e4ac2601|1ca90109b8ad0300|ff4b947fa2d50500|2c5008ee3e7eba00) tag=NAV-patched ;;
  esac
  echo "$tag $1 actual=$actual NAV=$2 PLUS=$3"
}
pq_history() {
  echo "--- Guard history before $action (radio epoch, oldest first) ---"
  for item in history.old history; do
    if [ -s "$MCN/$item" ] && [ ! -L "$MCN/$item" ]; then
      echo "$item"
      tail -n 60 "$MCN/$item" | awk '
        $1 ~ /^[0-9]+$/ && $2 ~ /^(hmi|sal|ipod|dm|dots):$/ {
          if ($2=="hmi:" || $2=="dots:") print substr($0,1,180)
          else if ($0 ~ /: (ended while busy, in a row:|off after repeated crashes, strikes) [0-9]+$/) print substr($0,1,120)
          else print $1, $2, "native guard event"
        }'
    fi
  done
  for flag in enabled installing off-reason off-sal off-ipod off-dm hmi-busy pq-owner; do
    [ ! -e "$MCN/$flag" ] || echo "Present $flag"
  done
  for flag in boot-up boot-loops hmi-strikes strikes-sal strikes-ipod strikes-dm; do
    if [ -f "$MCN/$flag" ] && [ ! -L "$MCN/$flag" ]; then
      n=$(head -1 "$MCN/$flag")
      case "$n" in ''|*[!0-9]*) n=invalid;; esac
      echo "$flag=$n"
    fi
  done
  if [ -s "$MCN/off-reason" ] && [ ! -L "$MCN/off-reason" ]; then
    echo "Last disable reason"
    head -1 "$MCN/off-reason"
  fi
}
pq_detect() {
  echo "--- Compatibility for MST2_US_VW_PQ_P0478T ---"
  vault=/tsd/var/persistence/.persistence.vault
  train=unknown
  if [ -r "$vault" ] && [ -f "$vault" ]; then
    train=$(awk '/46924065 401 25/ {s=$4; gsub(/[^[:print:]]/,"",s); if (s ~ /^MST2_[A-Za-z0-9_]+$/ && length(s)<48) print s; exit}' < "$vault" 2>/dev/null)
  fi
  [ -n "$train" ] || train=unknown
  echo "Reported train=$train HMI=$(mcn_hmi_version) expected H29.319.93"
  phone_issue=
  nav_hits=0
  plus_hits=0
  pq_compare /tsd/lib/common/libtsd.common.so 3cf7af5d78120c00 9452a8d4900f0c00
  pq_compare /tsd/lib/connectivitycommon/libtsd.connectivity.common.so ea04b5005c380200 0b1d11b05c380200
  pq_compare /tsd/bin/sal/tsd.mibstd2.sal.main 3577019e54b54600 4743b2060cb64600
  [ "$tag" != DIFF ] || phone_issue="SAL service"
  pq_compare /tsd/lib/sal/carplay/libext.apple.carplay.airplay.so 02fb232eec310300 6d3605e1ec310300
  [ "$tag" != DIFF ] || phone_issue="CarPlay AirPlay"
  pq_compare /tsd/lib/sal/carplay/libext.apple.carplay.support.so 19574bd0346d0a00 f83ee6fc346d0a00
  [ "$tag" != DIFF ] || phone_issue="CarPlay support"
  pq_compare /tsd/lib/sal/gal/libext.google.gal.receiver.so 9af29edda8361600 ba32a62fb8361600
  [ "$tag" != DIFF ] || phone_issue="Android Auto receiver"
  variant=unknown
  [ "$nav_hits" != 6 ] || variant=NAV
  [ "$plus_hits" != 6 ] || variant=PLUS
  echo "Native profile=$variant NAV=$nav_hits/6 PLUS=$plus_hits/6"
}
pq_inventory() {
  for path in "$HMI_SH" "$CPU_CONF" "$BUNDLES" /tsd/hmi/ifs/MIBHMI.jxe /tsd/hmi/Resources/skin0/imageidmap.res /usr/lib/libiap2client.so.1 /usr/sbin/mm-ipod /lib/dll/ipod-drvr-iap2.so; do
    echo "$path $(pq_id "$path")"
  done
  skinroot=/tsd/hmi/Resources/skin1
  pq_compare /tsd/hmi/HMI/res/configurationmanager.res 5aa97b9ec8250100 66e94490ca020100
  echo "PLUS patched=138e632a38030100"
  echo "NAV alternate stock=0640658fc8250100 patched=3be02ff736260100/670931e636260100"
  pq_compare "$skinroot/images.mcf" b3d73343607d2201 d339aabdb4a9c300
  pq_compare "$skinroot/images.res" f3133c9c68800300 a531e8b370da0200
  pq_compare "$skinroot/view/skinanim.res" 7e5d87125ac90500 f284e8b71f290400
  pq_compare "$skinroot/viewhandler.zip" a29450697414bb00 38e2d22645be8e00
  for lib in $LIBS $JAR; do
    live=$LIBDIR/$lib
    [ "$lib" != "$JAR" ] || live=$MCN/$JAR
    echo "$lib installed=$(pq_id "$live") card=$(pq_id "$SRC/$lib")"
  done
  grep -q '^service iMX6.SAL$' "$CPU_CONF" && echo "SAL service present" || echo "SAL service missing"
  grep -q "$LIBDIR:/tsd/lib/sal/gal" "$CPU_CONF" && echo "AA override configured" || echo "AA override absent"
  grep -q "$LIBDIR/libmcn_sal.so" "$CPU_CONF" && echo "SAL preload configured" || echo "SAL preload absent"
  mcn_dots_ready && echo "Startup guard matches" || echo "Startup guard absent or differs"
  [ ! -d "$STATE" ] || echo "CN dots state present"
  echo "--- $variant checks ---"
}

# These messages must fit the final seven lines displayed by pq_record.
pq_stock_stop() {
  echo "STOP $1"
  echo "Possible CarPlay or Android Auto patch."
  echo "Restore to stock first with the previous patch's undo."
  echo "Reboot and run Diagnostics before installing."
  exit 1
}

# Called only for unowned installations. PQ Patches itself overrides SAL.
pq_phone_startup() {
  for f in "$HMI_SH" "$HMI_BAK" "$BUNDLES" "$CPU_CONF"; do
    [ "$f" != "$HMI_BAK" ] || [ -e "$f" ] || continue
    [ -f "$f" ] && [ -r "$f" ] || pq_abort "Cannot inspect $f"
    if grep -Ei 'AAto(Kombi|Comi)|CarPlayNowPlaying[.]jar|CarPlayTo(Kombi|MFD)|libmcn_(sal|ipod)[.]so|mst2-carplay-(navigation|music)-mfd' "$f" | grep -qv '^[[:space:]]*#'; then
      pq_stock_stop "Phone patch entry in ${f##*/}"
    fi
  done
  # Check the effective service paths even if an override has an arbitrary name.
  awk '
    $1 == "service" { sal = ($2 == "iMX6.SAL"); if (sal) count++ }
    sal && $1 == "envar" && $2 == "LD_LIBRARY_PATH" {
      paths++
      if (NF != 3 || $3 != "/tsd/lib/common:/tsd/lib/sal/carplay:/tsd/lib/sal/gal:/tsd/lib/connectivitycommon") bad=1
    }
    sal && $1 == "envar" && $2 == "LD_PRELOAD" {
      loads++
      if (NF != 3 || $3 != "/lib/libmmappriofix.so.1") bad=1
    }
    sal && $1 == "command" {
      commands++
      if (NF != 2 || $2 != "/tsd/bin/sal/tsd.mibstd2.sal.main") bad=1
    }
    END { exit (bad || count != 1 || paths != 1 || loads != 1 || commands != 1) }
  ' < "$CPU_CONF" || pq_stock_stop "Unexpected SAL startup in cpu.conf"
}
