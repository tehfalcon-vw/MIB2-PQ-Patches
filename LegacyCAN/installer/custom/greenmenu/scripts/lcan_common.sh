#!/bin/ksh
# Shared helpers for LegacyPQ (PQ MIB2 Mk5/Red MFD) Green Menu scripts.
# Coexists with an existing MIB2-PQ-Patches (mst2-cluster-nav Bundle 58) installation.
# Never passes filenames directly to awk (MIB2 GNU awk 3.1.5 segfaults on missing files)
# and never uses printf (not present on MIB2 QNX).

LCAN_DIR=/tsd/var/legacy-can
LCAN_FLAG=/tsd/var/legacy_can.enabled
LCAN_CRASH=/tsd/var/legacy_can_boot.count
HMI_SH=/tsd/hmi/runHMI.sh
HMI_BAK=/tsd/hmi/runHMI.sh.bak
BUNDLES=/tsd/hmi/HMI/config/bundles.properties
LCAN_BUNDLE_ID=59
LCAN_TMP=/dev/shmem
LCAN_HMI_VERSIONS="H29.319.93 H29.319.76"

lcan_card() {
  for f in MANIFEST .; do
    for v in /media/mp00?; do
      if [ -e "$v/custom/legacy-can/$f" ]; then
        echo "$v"
        return 0
      fi
    done
  done
  return 1
}

lcan_hmi_version() {
  sed -n 's/^VERSION=//p' "$HMI_SH" | head -1
}

lcan_check_version() {
  v=$(lcan_hmi_version)
  for ok in $LCAN_HMI_VERSIONS; do
    [ "$v" = "$ok" ] && return 0
  done
  echo "Aborted: HMI version '$v' is not supported (expected: $LCAN_HMI_VERSIONS)."
  return 1
}

lcan_check_unit() {
  if [ ! -x /tsd/bin/sal/tsd.mibstd2.sal.main ]; then
    echo "Aborted: /tsd/bin/sal/tsd.mibstd2.sal.main not found (not PQ MIB2)."
    return 1
  fi
  if [ ! -f "$HMI_SH" ] || [ ! -f "$BUNDLES" ]; then
    echo "Aborted: missing $HMI_SH or $BUNDLES."
    return 1
  fi
  # Ensure Bundle 59 is either unused or already ours.
  if lcan_bundles_remove "$BUNDLES" | grep -q "^Bundle\..*\.$LCAN_BUNDLE_ID *="; then
    echo "Aborted: Bundle $LCAN_BUNDLE_ID is already in use by another patch in $BUNDLES."
    return 1
  fi
  if [ "$(grep -c '^Bundle\.Startup\.Lateload = ' "$BUNDLES")" != "1" ]; then
    echo "Aborted: expected exactly one Bundle.Startup.Lateload line in $BUNDLES."
    return 1
  fi
  return 0
}

# RFC 1952 gzip trailer (8 hex bytes: CRC32 + ISIZE), matching MIB2-PQ-Patches MANIFEST style.
lcan_sum() {
  gzip -1 -c "$1" | tail -c 8 | od -A n -t x1 | awk '{ for (i = 1; i <= NF; i++) s = s $i } END { print s }'
}

lcan_verify_manifest() {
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
    got=$(lcan_sum "$src/$rel")
    if [ "$got" != "$want" ]; then
      echo "Aborted: checksum mismatch for $rel (got $got, expected $want)"
      return 1
    fi
  done < "$src/MANIFEST"
  return 0
}

lcan_mount_rw() {
  /bin/mount -t qnx6 -o remount,rw /dev/hd0t177 /
}

lcan_mount_ro() {
  mount_sync=ok
  sync || { echo "WARNING: sync failed"; mount_sync=failed; }
  /bin/mount -t qnx6 -o remount,ro /dev/hd0t177 / || { echo "WARNING: remount ro failed"; return 1; }
  [ "$mount_sync" = ok ]
}

lcan_strip_block() {
  sed '/^# >>> pq-legacy-can/,/^# <<< pq-legacy-can/d' "$1"
}

lcan_bundles_remove() {
  lcan_strip_block "${1:-$BUNDLES}" | sed \
    -e 's/^\(Bundle\.Startup\.Lateload = \)'$LCAN_BUNDLE_ID',/\1/' \
    -e 's/^\(Bundle\.Startup\.Lateload = .*\),'$LCAN_BUNDLE_ID',/\1,/' \
    -e 's/^\(Bundle\.Startup\.Lateload = .*\),'$LCAN_BUNDLE_ID'$/\1/'
}

# Insert # >>> pq-legacy-can block right after the stock BOOTCLASSPATH line.
lcan_hmi_with_block() {
  lcan_strip_block "${2:-$HMI_SH}" | sed '/^BOOTCLASSPATH="\$IFSDIR\/tsd\.mibstd2\.hmi\.v2\.jxe:/r '"$1"
}

# Prepend Bundle 59 at the START of Bundle.Startup.Lateload so trailing ,58 stays intact
# for mst2-cluster-nav's own emergency unregister check.
lcan_bundles_with_block() {
  lcan_bundles_remove "${2:-$BUNDLES}" | sed 's/^\(Bundle\.Startup\.Lateload = \)/\1'$LCAN_BUNDLE_ID',/' && cat "$1"
}

# Atomic rewrite with byte-for-byte stripped-content verification.
lcan_rewrite() {
  f="$1"
  strip="$2"
  shift 2
  cp -p "$f" "$f.lcan" && "$@" > "$f.lcan" && [ -s "$f.lcan" ] &&
    $strip "$f" > "$LCAN_TMP/lcan-old" && $strip "$f.lcan" > "$LCAN_TMP/lcan-new" &&
    cmp -s "$LCAN_TMP/lcan-old" "$LCAN_TMP/lcan-new" && mv -f "$f.lcan" "$f"
  rc=$?
  rm -f "$f.lcan" "$LCAN_TMP/lcan-old" "$LCAN_TMP/lcan-new"
  [ $rc = 0 ] || echo "ERROR: $f not changed (stripped content verification failed)."
  return $rc
}

lcan_j5_check() {
  bin_path="$1"
  if [ ! -d /net/J5/tmp ]; then
    echo "Aborted: /net/J5/tmp not available (Qnet to J5 not up)."
    return 1
  fi
  staged_tmp=0
  if [ ! -x /net/J5/tmp/m30_bridge_j5 ]; then
    cp "$bin_path" /net/J5/tmp/m30_bridge_j5.chk || { echo "Aborted: copy to J5 failed."; return 1; }
    chmod 755 /net/J5/tmp/m30_bridge_j5.chk
    mv -f /net/J5/tmp/m30_bridge_j5.chk /net/J5/tmp/m30_bridge_j5
    staged_tmp=1
  fi
  on -f J5 /tmp/m30_bridge_j5 --check
  rc=$?
  if [ "$staged_tmp" = 1 ] && [ ! -e "$LCAN_FLAG" ]; then
    rm -f /net/J5/tmp/m30_bridge_j5
  fi
  return $rc
}
