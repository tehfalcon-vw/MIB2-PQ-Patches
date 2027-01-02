#!/bin/ksh
# Shared helpers for PQ Vehicle + Sport + Offroad (Bundle 57) Green Menu scripts.
# Coexists with mst2-cluster-nav (Bundle 58) and LegacyPQ (Bundle 59).
# QNX ksh safe: no printf, no nohup, never passes filenames directly to awk.

VSPORT_DIR=/tsd/var/pq-sport
VSPORT_FLAG=/tsd/var/pq_sport.enabled
HMI_SH=/tsd/hmi/runHMI.sh
BUNDLES=/tsd/hmi/HMI/config/bundles.properties
VSPORT_BUNDLE_ID=57
VSPORT_TMP=/dev/shmem
VSPORT_HMI_VERSIONS="H29.319.93 H29.319.76"

vsport_card() {
  for f in MANIFEST .; do
    for v in /media/mp00?; do
      if [ -e "$v/custom/vehicle-sport/$f" ]; then
        echo "$v"
        return 0
      fi
    done
  done
  return 1
}

vsport_hmi_version() {
  sed -n 's/^VERSION=//p' "$HMI_SH" | head -1
}

vsport_check_version() {
  v=$(vsport_hmi_version)
  for ok in $VSPORT_HMI_VERSIONS; do
    [ "$v" = "$ok" ] && return 0
  done
  echo "Aborted: HMI version '$v' is not supported (expected: $VSPORT_HMI_VERSIONS)."
  return 1
}

vsport_check_unit() {
  if [ ! -x /tsd/bin/sal/tsd.mibstd2.sal.main ]; then
    echo "Aborted: /tsd/bin/sal/tsd.mibstd2.sal.main not found (not PQ MIB2)."
    return 1
  fi
  if [ ! -f "$HMI_SH" ] || [ ! -f "$BUNDLES" ]; then
    echo "Aborted: missing $HMI_SH or $BUNDLES."
    return 1
  fi
  if vsport_bundles_remove "$BUNDLES" | grep -q "^Bundle\..*\.$VSPORT_BUNDLE_ID *="; then
    echo "Aborted: Bundle $VSPORT_BUNDLE_ID is already in use by another patch in $BUNDLES."
    return 1
  fi
  if [ "$(grep -c '^Bundle\.Startup\.Lateload = ' "$BUNDLES")" != "1" ]; then
    echo "Aborted: expected exactly one Bundle.Startup.Lateload line in $BUNDLES."
    return 1
  fi
  return 0
}

vsport_sum() {
  gzip -1 -c "$1" | tail -c 8 | od -A n -t x1 | awk '{ for (i = 1; i <= NF; i++) s = s $i } END { print s }'
}

vsport_verify_manifest() {
  src="$1"
  if [ ! -f "$src/MANIFEST" ]; then
    echo "Aborted: missing $src/MANIFEST on SD card."
    return 1
  fi
  while read want rel; do
    case "$want" in
      ''|'#'*) continue ;;
    esac
    if [ ! -f "$src/$rel" ]; then
      echo "Aborted: missing payload file $src/$rel"
      return 1
    fi
    got=$(vsport_sum "$src/$rel")
    if [ "$got" != "$want" ]; then
      echo "Aborted: checksum mismatch for $rel (got $got, expected $want)"
      return 1
    fi
  done < "$src/MANIFEST"
  return 0
}

vsport_mount_rw() {
  /bin/mount -t qnx6 -o remount,rw /dev/hd0t177 /
}

vsport_mount_ro() {
  mount_sync=ok
  sync || { echo "WARNING: sync failed"; mount_sync=failed; }
  /bin/mount -t qnx6 -o remount,ro /dev/hd0t177 / || { echo "WARNING: remount ro failed"; return 1; }
  [ "$mount_sync" = ok ]
}

vsport_strip_block() {
  awk '
    /^# >>> pq-vehicle-sport$/ { skip = 1; next }
    /^# <<< pq-vehicle-sport$/ { skip = 0; next }
    !skip { print }
  ' < "$1"
}

vsport_hmi_with_block() {
  blk="$1"
  src="$2"
  vsport_strip_block "$src" | awk -v blk="$blk" '
    {
      print
      if (!inserted && /^BOOTCLASSPATH=/) {
        while ((getline line < blk) > 0) print line
        close(blk)
        inserted = 1
      }
    }
    END { if (!inserted) exit 42 }
  '
}

vsport_bundles_remove() {
  vsport_strip_block "$1" | awk -v id="$VSPORT_BUNDLE_ID" '
    /^Bundle\.Startup\.Lateload = / {
      sub(/^Bundle\.Startup\.Lateload = /, "")
      n = split($0, a, ",")
      out = ""
      for (i = 1; i <= n; i++) {
        gsub(/^ +| +$/, "", a[i])
        if (a[i] != "" && a[i] != id) {
          out = (out == "" ? a[i] : out "," a[i])
        }
      }
      print "Bundle.Startup.Lateload = " out
      next
    }
    { print }
  '
}

vsport_bundles_with_block() {
  blk="$1"
  src="$2"
  vsport_bundles_remove "$src" | awk -v id="$VSPORT_BUNDLE_ID" '
    /^Bundle\.Startup\.Lateload = / {
      sub(/^Bundle\.Startup\.Lateload = /, "")
      print "Bundle.Startup.Lateload = " id "," $0
      found = 1
      next
    }
    { print }
    END { if (!found) exit 42 }
  ' || return 1
  cat "$blk"
}

vsport_rewrite() {
  target="$1"
  shift
  fn="$1"
  shift
  tmp="$VSPORT_TMP/vsport_rewrite.$$"
  "$fn" "$@" > "$tmp" || { rm -f "$tmp"; return 1; }
  if [ ! -s "$tmp" ]; then
    rm -f "$tmp"
    return 1
  fi
  cp -p "$target" "$target.new" && cat "$tmp" > "$target.new" &&
    cmp -s "$tmp" "$target.new" && mv -f "$target.new" "$target"
  rc=$?
  rm -f "$tmp" "$target.new"
  return $rc
}
