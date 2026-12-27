#!/bin/ksh
# mst2-cluster-nav - shared definitions for the Green Engineering Menu scripts.
# Copyright (c) 2026 Anton Perk. CC BY-NC-SA 4.0, see LICENSE and NOTICE.

MCN=/tsd/var/mst2-cluster-nav
# The libraries LD_PRELOAD names live on the system partition, next to cpu.conf: a service whose
# preload is missing does not start (DisplayManager: the unit resets), so they must not depend on
# /tsd/var. They change only together with cpu.conf, by this installer or a firmware update.
LIBDIR=/tsd/lib/mst2-cluster-nav
HMI_SH=/tsd/hmi/runHMI.sh
BUNDLES=/tsd/hmi/HMI/config/bundles.properties
CPU_CONF=/tsd/etc/system/cpu.conf
BUNDLE_ID=58
# Scratch space in RAM for comparisons.
MCN_TMP=/dev/shmem
# HMI builds this mod was verified on; datapool ids differ between builds.
HMI_VERSIONS="H29.319.93"
# The unit's awk is GNU Awk 3.1.5: given a file it cannot open, it frees a buffer that is not on
# the heap, takes SIGSEGV and aborts, and the unit's mcproot resets the whole unit on any crashed
# process (mQbEMU: "Process crash detected: usr/bin/awk", "About to reset"). awk therefore only
# ever reads stdin here: "awk '...' < file" lets the shell report a missing file instead.

# The toolbox card that holds custom/mst2-cluster-nav. A card with the package's MANIFEST comes
# first: the other slot may hold an older copy, or the repository's source tree (no MANIFEST).
mcn_card() {
  for f in MANIFEST .; do
    for v in /media/mp00?; do
      if [ -e $v/custom/mst2-cluster-nav/$f ]; then
        echo $v
        return 0
      fi
    done
  done
  return 1
}

# One line in the event history the guards keep across boots (runHMI.block rotates it).
mcn_history() {
  echo "$(/bin/date -t) gem: $*" >> $MCN/history
}

mcn_hmi_version() {
  sed -n 's/^VERSION=//p' $HMI_SH | head -1
}

mcn_check_version() {
  v=$(mcn_hmi_version)
  for ok in $HMI_VERSIONS; do
    [ "$v" = "$ok" ] && return 0
  done
  echo "Aborted: HMI version $v is not verified for this mod (verified: $HMI_VERSIONS)."
  return 1
}

# Both 0478T builds must supply the exact matching SAL service.
mcn_check_unit() {
  if [ ! -x /tsd/bin/sal/tsd.mibstd2.sal.main ]; then
    echo "Required PQ SAL service unavailable"
    return 1
  fi
  for svc in $(awk '!/^#/ && NF == 2 && $1 !~ /:/ { print $1 }' < "$1"); do
    if ! grep -q "^service $svc\$" $CPU_CONF; then
      echo "Aborted: $CPU_CONF has no service $svc; this unit is not supported."
      return 1
    fi
  done
  # Our entry is appended to a service's LD_PRELOAD line as it stands: a carriage return or a
  # blank at its end (another tool's edit) would join it to the stock library before it, and
  # the service would not start. Stock has every such line as "   envar LD_PRELOAD <list>".
  # The unit has no printf (mQbEMU: "printf: cannot execute"); ksh's own print makes the CR.
  if grep -q "$(print -n '\r')" $CPU_CONF ||
      grep 'LD_PRELOAD' $CPU_CONF | grep -v '^   envar LD_PRELOAD [^ 	]*$' > /dev/null; then
    echo "Aborted: $CPU_CONF is not as the firmware has it (line ends or LD_PRELOAD lines were"
    echo "edited by another tool); nothing was changed."
    return 1
  fi
  return 0
}

# The toolbox's "dual navigation" patch puts $NAVIGNORE_JAR ($MIBJAR in runHMI.sh) on the boot
# class path. It is active only while a line outside our block that is not a comment names it
# and the jar is there: its "Disable" restores an older runHMI.sh copy, which may still carry the
# line, and a commented line loads nothing. Prints those lines; fails when the patch is off.
NAVIGNORE_JAR=/tsd/hmi/HMI/jar/NavActiveIgnore.jar
mcn_navignore_lines() {
  [ -e $NAVIGNORE_JAR ] || return 1
  mcn_strip_block $HMI_SH | grep -v '^[ 	]*#' | grep 'NavActiveIgnore.jar'
}

# Its Enable copies runHMI.sh to $HMI_BAK once, when there is none, and never removes it; its
# Disable copies $HMI_BAK back over runHMI.sh. A copy made before Install would drop our block, and
# with it the guard and the boot-loop breaker, while cpu.conf still preloads the libraries. So an
# existing copy gets the block too (Uninstall takes it out again). $1 is the card's runHMI.block.
HMI_BAK=$HMI_SH.bak
mcn_bak_with_block() {
  [ -e $HMI_BAK ] || return 0
  mcn_rewrite $HMI_BAK mcn_strip_block mcn_hmi_with_block "$1" $HMI_BAK &&
    grep -q '^# >>> mst2-cluster-nav' $HMI_BAK && return 0
  echo "$HMI_BAK (the dual navigation patch's copy of runHMI.sh, put back when it is"
  echo "disabled) could not take the mod's block."
  return 1
}

# Any part of the mod left in the stock files.
mcn_traces() {
  grep -q 'mst2-cluster-nav' $HMI_SH $BUNDLES $CPU_CONF && return 0
  [ -e $HMI_BAK ] && grep -q 'mst2-cluster-nav' $HMI_BAK
}

mcn_installed() {
  grep -q '>>> mst2-cluster-nav' $HMI_SH
}

# The toolbox's own helpers remount the system partition (/dev/hd0t177).
mcn_mount_rw() {
  /bin/mount -t qnx6 -o remount,rw /dev/hd0t177 /
}

mcn_mount_ro() {
  mount_sync=ok
  sync || { echo "WARNING sync failed"; mount_sync=failed; }
  /bin/mount -t qnx6 -o remount,ro /dev/hd0t177 / || { echo "WARNING system remount failed"; return 1; }
  [ "$mount_sync" = ok ]
}

# Append $MCN/<lib> to LD_PRELOAD of each service in preload.list ($1), or give the service an
# LD_PRELOAD line when it has none. Writes the result to stdout.
mcn_preload_conf() {
  awk -v list="$1" -v dir="$LIBDIR" '
    BEGIN { while ((getline l < list) > 0) if (l !~ /^#/ && split(l, f) == 2) lib[f[1]] = dir "/" f[2] }
    function flush() { if (svc != "" && (svc in lib) && !done) print "   envar LD_PRELOAD " lib[svc] }
    /^service / { flush(); svc = $2; done = 0; print; next }
    (svc in lib) && $1 == "envar" && $2 == "LD_PRELOAD" && !done { print $0 ":" lib[svc]; done = 1; next }
    { print }
    END { flush() }' < ${2:-$CPU_CONF}
}

# Remove our libraries from every LD_PRELOAD in cpu.conf ($1, default $CPU_CONF; any earlier
# location too). To stdout.
mcn_unpreload_conf() {
  sed -e "s#$LIBDIR:/tsd/lib/sal/gal#/tsd/lib/sal/gal#g" -e '\#^   envar LD_PRELOAD /tsd/[a-z]*/mst2-cluster-nav/[^:]*$#d' \
      -e 's#:/tsd/[a-z]*/mst2-cluster-nav/[^: ]*##g' "${1:-$CPU_CONF}"
}

# The packaged files' check value (package.sh writes the same into the card's MANIFEST): the
# trailer gzip appends, CRC-32 and length of the input (RFC 1952), as hex bytes. The unit has no
# cksum or md5; gzip, tail and od are there.
mcn_sum() {
  gzip -1 -c "$1" | tail -c 8 | od -A n -t x1 | awk '{ for (i = 1; i <= NF; i++) s = s $i } END { print s }'
}

# A shared library the unit's loader can map: 32-bit little-endian ELF (bytes 0-5), shared
# object for ARM (e_type 3, e_machine 40 at bytes 16-19). Never ldd: it would run the library.
mcn_arm_so() {
  case $(od -A n -t x1 -N 20 "$1" | awk '{ for (i = 1; i <= NF; i++) s = s $i } END { print s }') in
    7f454c460101????????????????????03002800) return 0 ;;
  esac
  return 1
}

# Every file the card's MANIFEST names is there, not empty and matches it, and every library
# preload.list names is one of them and a shared library for ARM. $1 is the card's directory.
# Prints what is wrong; changes nothing.
mcn_verify_card() {
  if [ ! -s "$1/MANIFEST" ]; then
    echo "$1/MANIFEST is missing. The folder holds:"
    ls "$1"
    if [ ! -e "$1/libmcn_sal.so" ]; then
      echo "No libraries either: this is the source code, not the package."
      echo "Download the PQ Patches Combined ZIP from the release's"
      echo "Assets (not 'Source code') and unzip it onto the card."
    else
      echo "Copy the whole package to the card again."
    fi
    return 1
  fi
  bad=0
  while read f sum; do
    case "$f" in ''|'#'*) continue ;; esac
    if [ ! -s "$1/$f" ]; then
      echo "$f is missing or empty on the card."
      bad=1
    elif [ "$(mcn_sum "$1/$f")" != "$sum" ]; then
      echo "$f on the card is damaged (check value differs from MANIFEST)."
      bad=1
    fi
  done < "$1/MANIFEST"
  for lib in $(awk '!/^#/ && NF == 2 { print $2 }' < "$1/preload.list"); do
    if ! grep -q "^$lib " "$1/MANIFEST"; then
      echo "$lib is not in MANIFEST."
      bad=1
    elif [ -s "$1/$lib" ] && ! mcn_arm_so "$1/$lib"; then
      echo "$lib is not an ARM shared library."
      bad=1
    fi
  done
  return $bad
}

# Every file the card's firmware.list ($1) names is on the unit and matches its check value: the
# native hooks are made for that build, and one that does not fit crashes DisplayManager or SAL,
# which resets the unit on every boot. Prints what differs; changes nothing.
mcn_check_firmware() {
  if [ ! -s "$1" ]; then
    echo "$1 is missing."
    return 1
  fi
  bad=0
  while read f sum; do
    case "$f" in ''|'#'*) continue ;; esac
    if [ ! -f "$f" ] || [ -L "$f" ]; then
      echo "$f is not on this unit."
      bad=1
    elif [ "$(mcn_sum "$f")" != "$sum" ]; then
      echo "$f is another build."
      bad=1
    fi
  done < "$1"
  return $bad
}

# Stock copy $MCN/backup/$1 of file $2, with the mod's parts stripped by $3 (from an earlier
# install left in the file).
mcn_backup() {
  cp -p $2 $MCN/backup/$1.new && $3 $2 > $MCN/backup/$1.new && [ -s $MCN/backup/$1.new ] &&
    mv -f $MCN/backup/$1.new $MCN/backup/$1
  rc=$?
  rm -f $MCN/backup/$1.new
  return $rc
}

# The three stock copies, complete, to directory $1 on the card.
mcn_backup_card() {
  mkdir -p $1 || return 1
  for f in runHMI.sh bundles.properties cpu.conf; do
    [ -s $MCN/backup/$f ] && cp -p $MCN/backup/$f $1/ && cmp -s $MCN/backup/$f $1/$f || return 1
  done
  return 0
}

# Copy $1 to $2.new and check it byte for byte; mcn_put_commit renames it into place later,
# so a set of files changes together. Running services keep the old file mapped.
mcn_put() {
  cp $1 $2.new && cmp -s $1 $2.new && chmod $3 $2.new
}

mcn_put_commit() {
  mv -f $1.new $1
}

# Our marked block removed from a file (the stock content around it is untouched), to stdout.
# The markers start their lines; the block's own guard quotes them inside a command.
mcn_strip_block() {
  sed '/^# >>> mst2-cluster-nav/,/^# <<< mst2-cluster-nav/d' "$1"
}

# bundles.properties ($1, default $BUNDLES) without our block and our id in the Lateload list,
# wherever it stands there (first, middle or last).
mcn_bundles_remove() {
  mcn_strip_block "${1:-$BUNDLES}" | sed \
    -e 's/^\(Bundle\.Startup\.Lateload = \)'$BUNDLE_ID',/\1/' \
    -e 's/^\(Bundle\.Startup\.Lateload = .*\),'$BUNDLE_ID',/\1,/' \
    -e 's/^\(Bundle\.Startup\.Lateload = .*\),'$BUNDLE_ID'$/\1/'
}

# The three files with the mod in, built from their content without it, so installing again
# (an update) replaces our parts instead of adding them twice. All write to stdout.
# mcn_hmi_with_block <block> [runHMI.sh or its copy]
mcn_hmi_with_block() {
  mcn_strip_block ${2:-$HMI_SH} | sed '/^BOOTCLASSPATH="\$IFSDIR\/tsd.mibstd2.hmi.v2.jxe:/r '"$1"
}

mcn_bundles_with_block() {
  case "$profile_key" in
    EU-nav|CN-nav) cat "$1" && { mcn_bundles_remove | sed 's/^\(Bundle\.Startup\.Lateload = .*\)$/\1,'$BUNDLE_ID'/'; } ;;
    *) mcn_bundles_remove | sed 's/^\(Bundle\.Startup\.Lateload = .*\)$/\1,'$BUNDLE_ID'/' && cat "$1" ;;
  esac
}

mcn_conf_with_preload() {
  mcn_preload_conf "$1" "$CPU_CONF" > "$MCN/cpu.conf.mcn" || return 1
  awk -v dir="$LIBDIR" '
  /^service / {sal=($2=="iMX6.SAL")}
  sal && $1=="envar" && $2=="LD_LIBRARY_PATH" {
    n+=sub("/tsd/lib/sal/gal",dir ":/tsd/lib/sal/gal")
  }
  {print}
  END {if(n!=1) exit 1}' < "$MCN/cpu.conf.mcn"
  rc=$?
  rm -f $MCN/cpu.conf.mcn
  return $rc
}

# Replace file $1 by the output of the command that follows ($2 strips the mod's parts from a
# file given as its argument). The new content is written in full next to it, with the old
# file's mode, and renamed over it only when, with the mod's parts stripped, it is byte for byte
# the old file stripped the same way: nothing of the stock content may be lost or changed. A power
# cut leaves either the old or the new file, never a half-written one.
mcn_rewrite() {
  f=$1
  strip=$2
  shift 2
  cp -p "$f" "$f.mcn" && "$@" > "$f.mcn" && [ -s "$f.mcn" ] &&
    $strip "$f" > $MCN_TMP/mcn-old && $strip "$f.mcn" > $MCN_TMP/mcn-new &&
    cmp -s $MCN_TMP/mcn-old $MCN_TMP/mcn-new && mv -f "$f.mcn" "$f"
  rc=$?
  rm -f "$f.mcn" $MCN_TMP/mcn-old $MCN_TMP/mcn-new
  [ $rc = 0 ] || echo "$f: not changed (the new content would not keep the stock lines intact)."
  return $rc
}

mcn_dots_ready() {
  actual=$(sed -n '/^# >>> mst2-cluster-nav/,/^# <<< mst2-cluster-nav/p' "$HMI_SH" |
    gzip -1 -c | tail -c 8 | od -A n -t x1 | awk '{for(i=1;i<=NF;i++)s=s $i} END{print s}')
  [ "$actual" = "$PQ_BLOCK" ]
}

# Select one complete set of pinned payloads. No user override or fallback.
pq_select() {
  case "$profile_key" in
    US-nav)
      payload=$1
      expected_train=MST2_US_VW_PQ_P0478T
      HMI_VERSIONS=H29.319.93
      PQ_BLOCK=202e3149a4390000
      PQ_MANIFEST=3db1360295010000
      PQ_FW=14d054cf61020000
      entries="profile1 profile2"
      PQ1=193a6d414b010000
      PQ2=969cf2e54c010000
      ;;
    US-plus)
      payload=$1/PQPlus
      expected_train=MST2_US_VW_PQ_P0478T
      HMI_VERSIONS=H29.319.93
      PQ_BLOCK=82789ef6e8380000
      PQ_MANIFEST=233a94a89e010000
      PQ_FW=3d39cece60020000
      entries="profile1"
      PQ1=a8b3ca404b010000
      ;;
    EU-nav)
      payload=$1/PQRegions/EU-nav
      expected_train=MST2_EU_VW_PQ_P0478T
      HMI_VERSIONS=H29.319.93
      PQ_BLOCK=1f38296ee5380000
      PQ_MANIFEST=c4fcb015a8010000
      PQ_FW=a7facdec4c020000
      entries="profile1"
      PQ1=34b404014b010000
      ;;
    EU-plus)
      payload=$1/PQRegions/EU-plus
      expected_train=MST2_EU_VW_PQ_P0478T
      HMI_VERSIONS=H29.319.93
      PQ_BLOCK=1eead324e0380000
      PQ_MANIFEST=cd41b65aa9010000
      PQ_FW=f813528b4d020000
      entries="profile1"
      PQ1=73457ba44b010000
      ;;
    CN-nav)
      payload=$1/PQRegions/CN-nav
      expected_train=MST2_CN_VW_PQ_P0478T
      HMI_VERSIONS=H29.319.93
      PQ_BLOCK=d3af740b132b0000
      PQ_MANIFEST=fbdfd21ca8010000
      PQ_FW=566ca835a0030000
      entries=""
      ;;
    RoA-plus)
      payload=$1/PQRegions/RoA-plus
      expected_train=MST2_RoA_VW_PQ_P0475T
      HMI_VERSIONS=H29.319.76
      PQ_BLOCK=9b6fc2c8e7380000
      PQ_MANIFEST=f45186cfab010000
      PQ_FW=48add3ba4f020000
      entries="profile1"
      PQ1=38a197614b010000
      ;;
    *) echo "Unknown or mixed runtime. No patch selected."; return 1 ;;
  esac
  echo "Profile $profile_key requires $expected_train $HMI_VERSIONS"
  [ "$train" = unknown ] || [ "$train" = "$expected_train" ] || {
    echo "Different firmware train. No patch selected."
    return 1
  }
  [ ! -L "$payload" ] && [ ! -L "$1/PQRegions" ] || return 1
  SRC=$payload/custom/mst2-cluster-nav
  [ "$variant" != PLUS ] || [ -f "$1/PQPlus/PLUS-EXPERIMENTAL" ] || return 1
  return 0
}
