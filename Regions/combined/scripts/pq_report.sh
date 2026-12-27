# Shared by Diagnostics and the installation log. Compare fixed system paths, never paths from the radio.
pq_id() {
  if [ ! -f "$1" ] || [ -L "$1" ]; then echo unavailable
  else mcn_sum "$1"; fi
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
  echo "--- PQ firmware identification ---"
  vault=/tsd/var/persistence/.persistence.vault
  train=unknown
  if [ -r "$vault" ] && [ -f "$vault" ]; then
    train=$(awk '/46924065 401 25/ {s=$4; gsub(/[^[:print:]]/,"",s); if (s ~ /^MST2_[A-Za-z0-9_]+$/ && length(s)<48) print s; exit}' < "$vault" 2>/dev/null)
  fi
  [ -n "$train" ] || train=unknown
  echo "Reported train=$train HMI=$(mcn_hmi_version)"
  profile_key=unknown
  variant=unknown
  best=0
  ties=0
  sig0=$(pq_id /tsd/lib/common/libtsd.common.so)
  echo "/tsd/lib/common/libtsd.common.so $sig0"
  sig1=$(pq_id /tsd/lib/connectivitycommon/libtsd.connectivity.common.so)
  echo "/tsd/lib/connectivitycommon/libtsd.connectivity.common.so $sig1"
  sig2=$(pq_id /tsd/bin/sal/tsd.mibstd2.sal.main)
  echo "/tsd/bin/sal/tsd.mibstd2.sal.main $sig2"
  sig3=$(pq_id /tsd/lib/sal/carplay/libext.apple.carplay.airplay.so)
  echo "/tsd/lib/sal/carplay/libext.apple.carplay.airplay.so $sig3"
  sig4=$(pq_id /tsd/lib/sal/carplay/libext.apple.carplay.support.so)
  echo "/tsd/lib/sal/carplay/libext.apple.carplay.support.so $sig4"
  sig5=$(pq_id /tsd/lib/sal/gal/libext.google.gal.receiver.so)
  echo "/tsd/lib/sal/gal/libext.google.gal.receiver.so $sig5"
  hits=0
  missing=
  if [ "$sig0" = 3cf7af5d78120c00 ]; then hits=$((hits+1)); else missing="$missing common"; fi
  if [ "$sig1" = ea04b5005c380200 ]; then hits=$((hits+1)); else missing="$missing connectivity"; fi
  if [ "$sig2" = 3577019e54b54600 ]; then hits=$((hits+1)); else missing="$missing SAL"; fi
  if [ "$sig3" = 02fb232eec310300 ]; then hits=$((hits+1)); else missing="$missing CarPlay-AirPlay"; fi
  if [ "$sig4" = 19574bd0346d0a00 ]; then hits=$((hits+1)); else missing="$missing CarPlay-support"; fi
  if [ "$sig5" = 9af29edda8361600 ]; then hits=$((hits+1)); else missing="$missing AA-receiver"; fi
  echo "US-nav $hits/6"
  if [ "$hits" -gt "$best" ]; then
    best=$hits; nearest=US-nav; differences=$missing; ties=1
  elif [ "$hits" = "$best" ]; then ties=$((ties+1)); fi
  if [ "$hits" = 6 ]; then
    [ "$profile_key" = unknown ] || return 1
    profile_key=US-nav
    variant=NAV
  fi
  hits=0
  missing=
  if [ "$sig0" = 9452a8d4900f0c00 ]; then hits=$((hits+1)); else missing="$missing common"; fi
  if [ "$sig1" = 0b1d11b05c380200 ]; then hits=$((hits+1)); else missing="$missing connectivity"; fi
  if [ "$sig2" = 4743b2060cb64600 ]; then hits=$((hits+1)); else missing="$missing SAL"; fi
  if [ "$sig3" = 6d3605e1ec310300 ]; then hits=$((hits+1)); else missing="$missing CarPlay-AirPlay"; fi
  if [ "$sig4" = f83ee6fc346d0a00 ]; then hits=$((hits+1)); else missing="$missing CarPlay-support"; fi
  if [ "$sig5" = ba32a62fb8361600 ]; then hits=$((hits+1)); else missing="$missing AA-receiver"; fi
  echo "US-plus $hits/6"
  if [ "$hits" -gt "$best" ]; then
    best=$hits; nearest=US-plus; differences=$missing; ties=1
  elif [ "$hits" = "$best" ]; then ties=$((ties+1)); fi
  if [ "$hits" = 6 ]; then
    [ "$profile_key" = unknown ] || return 1
    profile_key=US-plus
    variant=PLUS
  fi
  hits=0
  missing=
  if [ "$sig0" = 09b4c50794110c00 ]; then hits=$((hits+1)); else missing="$missing common"; fi
  if [ "$sig1" = 87923d0754380200 ]; then hits=$((hits+1)); else missing="$missing connectivity"; fi
  if [ "$sig2" = f0e5d7f1dcad4600 ]; then hits=$((hits+1)); else missing="$missing SAL"; fi
  if [ "$sig3" = f4f2ff9aec310300 ]; then hits=$((hits+1)); else missing="$missing CarPlay-AirPlay"; fi
  if [ "$sig4" = 1efc3a64046d0a00 ]; then hits=$((hits+1)); else missing="$missing CarPlay-support"; fi
  if [ "$sig5" = e84a3d8e98361600 ]; then hits=$((hits+1)); else missing="$missing AA-receiver"; fi
  echo "EU-nav $hits/6"
  if [ "$hits" -gt "$best" ]; then
    best=$hits; nearest=EU-nav; differences=$missing; ties=1
  elif [ "$hits" = "$best" ]; then ties=$((ties+1)); fi
  if [ "$hits" = 6 ]; then
    [ "$profile_key" = unknown ] || return 1
    profile_key=EU-nav
    variant=NAV
  fi
  hits=0
  missing=
  if [ "$sig0" = 44583a82ac0e0c00 ]; then hits=$((hits+1)); else missing="$missing common"; fi
  if [ "$sig1" = 754c9ae25c380200 ]; then hits=$((hits+1)); else missing="$missing connectivity"; fi
  if [ "$sig2" = 6966c5cc94ae4600 ]; then hits=$((hits+1)); else missing="$missing SAL"; fi
  if [ "$sig3" = 118ef73fec310300 ]; then hits=$((hits+1)); else missing="$missing CarPlay-AirPlay"; fi
  if [ "$sig4" = d992806f046d0a00 ]; then hits=$((hits+1)); else missing="$missing CarPlay-support"; fi
  if [ "$sig5" = 26120627a8361600 ]; then hits=$((hits+1)); else missing="$missing AA-receiver"; fi
  echo "EU-plus $hits/6"
  if [ "$hits" -gt "$best" ]; then
    best=$hits; nearest=EU-plus; differences=$missing; ties=1
  elif [ "$hits" = "$best" ]; then ties=$((ties+1)); fi
  if [ "$hits" = 6 ]; then
    [ "$profile_key" = unknown ] || return 1
    profile_key=EU-plus
    variant=PLUS
  fi
  hits=0
  missing=
  if [ "$sig0" = 2b231c7e9c110c00 ]; then hits=$((hits+1)); else missing="$missing common"; fi
  if [ "$sig1" = 91ccad3554380200 ]; then hits=$((hits+1)); else missing="$missing connectivity"; fi
  if [ "$sig2" = 4e0d0af20c184700 ]; then hits=$((hits+1)); else missing="$missing SAL"; fi
  if [ "$sig3" = caeae35bec310300 ]; then hits=$((hits+1)); else missing="$missing CarPlay-AirPlay"; fi
  if [ "$sig4" = 7c0c9991046d0a00 ]; then hits=$((hits+1)); else missing="$missing CarPlay-support"; fi
  if [ "$sig5" = 9a2f84fbe8361600 ]; then hits=$((hits+1)); else missing="$missing AA-receiver"; fi
  echo "CN-nav $hits/6"
  if [ "$hits" -gt "$best" ]; then
    best=$hits; nearest=CN-nav; differences=$missing; ties=1
  elif [ "$hits" = "$best" ]; then ties=$((ties+1)); fi
  if [ "$hits" = 6 ]; then
    [ "$profile_key" = unknown ] || return 1
    profile_key=CN-nav
    variant=NAV
  fi
  hits=0
  missing=
  if [ "$sig0" = 3863586f7c100c00 ]; then hits=$((hits+1)); else missing="$missing common"; fi
  if [ "$sig1" = 25a6152c5c380200 ]; then hits=$((hits+1)); else missing="$missing connectivity"; fi
  if [ "$sig2" = 10aba801bc1b4700 ]; then hits=$((hits+1)); else missing="$missing SAL"; fi
  if [ "$sig3" = 80f3c25aec310300 ]; then hits=$((hits+1)); else missing="$missing CarPlay-AirPlay"; fi
  if [ "$sig4" = a16f3c79346d0a00 ]; then hits=$((hits+1)); else missing="$missing CarPlay-support"; fi
  if [ "$sig5" = 4a1bbadb08371600 ]; then hits=$((hits+1)); else missing="$missing AA-receiver"; fi
  echo "RoA-plus $hits/6"
  if [ "$hits" -gt "$best" ]; then
    best=$hits; nearest=RoA-plus; differences=$missing; ties=1
  elif [ "$hits" = "$best" ]; then ties=$((ties+1)); fi
  if [ "$hits" = 6 ]; then
    [ "$profile_key" = unknown ] || return 1
    profile_key=RoA-plus
    variant=PLUS
  fi
  echo "Native profile=$profile_key"
}
pq_inventory() {
  for path in "$HMI_SH" "$CPU_CONF" "$BUNDLES" /tsd/hmi/ifs/MIBHMI.jxe /tsd/hmi/Resources/skin0/imageidmap.res /usr/lib/libiap2client.so.1 /usr/sbin/mm-ipod /lib/dll/ipod-drvr-iap2.so; do
    echo "$path $(pq_id "$path")"
  done
  for path in /tsd/hmi/HMI/res/configurationmanager.res /tsd/hmi/Resources/skin1/images.mcf /tsd/hmi/Resources/skin1/images.res /tsd/hmi/Resources/skin1/view/skinanim.res /tsd/hmi/Resources/skin1/viewhandler.zip; do echo "$path $(pq_id "$path")"; done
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
  echo "Check CarPlay, Android Auto, Bluetooth and skin changes."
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
