"""Add a per-install camera choice to the pinned RC6 base archive."""
import sys
import zipfile
from pathlib import Path
from regional import PROFILES, read_rc6, candidate
from build import MENU, PAYLOAD, replace, trailer

MAIN = MENU+'scripts/pq_main.sh'
ESD = MENU+'mst2-cluster-nav.esd'
CHOICE = b'''script
    value   sys 1 0x0100 "/tsd/etc/persistence/esd/scripts/pq_install.sh"
    label   "Install standard - keep factory camera"

keyValue
    value   String sys 0x00000000 0
    label   "US/EU aftermarket only. No parking sensors!"
    poll    0

script
    value   sys 1 0x0100 "/tsd/etc/persistence/esd/scripts/pq_camera.sh"
    label   "Install + camera fix (mutes ParkPilot)"'''

SELECT = b'''# Select the camera payload only for an explicit install or its recorded owner.
camera=no
case "$action/$2" in
  install/camera) camera=yes ;;
  install/|diagnose/|restore/) ;;
  *) pq_abort "Invalid installer option." ;;
esac
camera_manifest=
case "$profile_key" in
@TABLE@
esac
if [ "$action" != install ] && [ -n "$camera_manifest" ] &&
   [ -f "$MCN/pq-owner" ] && [ ! -L "$MCN/pq-owner" ] &&
   [ "$(cat "$MCN/pq-owner")" = "$camera_manifest" ]; then
  camera=yes
fi
if [ "$camera" = yes ]; then
  [ -n "$camera_manifest" ] || pq_abort "Camera option requires US or EU P0478T."
  [ "$action" = restore ] || [ "$train" = "$expected_train" ] ||
    pq_abort "Confirm the full firmware train for camera mode."
  root_cam=$CARD/PQCamera/$profile_key
  SRC=$root_cam/cluster
  for folder in "$CARD/PQCamera" "$root_cam" "$SRC"; do
    [ -d "$folder" ] && [ ! -L "$folder" ] || pq_abort "Check camera SD folder."
  done
  PQ_MANIFEST=$camera_manifest
  PQ_BLOCK=$camera_block
  if [ -n "$wid" ]; then
    ws=$root_cam/WirelessBridge
    wpins=$camera_pins
  fi
  progress "Aftermarket camera | ParkPilot alerts muted"
else
  progress "Standard | Factory camera"
fi
'''

def assemble(base):
    files = base.copy()
    table = []
    for key,(prefix,_) in PROFILES.items():
        variant = candidate(base,key,installer=True)
        dest = 'PQCamera/'+key+'/'
        path = prefix+PAYLOAD
        for name,data in variant.items():
            if name.startswith(path):
                files[dest+'cluster/'+name[len(path):]] = data
        manifest = trailer(variant[path+'MANIFEST'])
        block = trailer(variant[path+'runHMI.block'])
        row = key.encode()+b') camera_manifest='+manifest+b'; camera_block='+block
        if key.startswith('EU-'):
            wireless = prefix+'WirelessBridge/'
            for name,data in variant.items():
                if name.startswith(wireless):
                    files[dest+name[len(prefix):]] = data
            owner = b'pq.owner:'+trailer(variant[wireless+'pq.owner'])
            pins, = [line.strip() for line in variant[MAIN].splitlines()
                     if line.strip().startswith(b'wpins=') and owner in line]
            row += b'; camera_pins='+pins.split(b'=',1)[1]
        table.append(row+b' ;;')
    # Dots runs in a new shell and repeats pq_select. Match its boot guard
    # to the verified owner written before registration, never to a user flag.
    dots = MENU+'scripts/pq_dots.sh'
    guards = b'case "$profile_key" in\n'+b'\n'.join(
        row.split(b'; camera_pins=')[0].removesuffix(b' ;;')+b' ;;' for row in table)
    guards += b'''
  *) camera_manifest= ;;
esac
if [ -n "$camera_manifest" ] && [ -f "$MCN/pq-owner" ] && [ ! -L "$MCN/pq-owner" ] &&
   [ "$(cat "$MCN/pq-owner")" = "$camera_manifest" ]; then
  PQ_BLOCK=$camera_block
fi
'''
    files[dots] = replace(base[dots], b'pack=$payload/PQDots', guards+b'pack=$payload/PQDots')
    main = replace(base[MAIN],b'for worker in pq_main.sh',b'for worker in mcn_common.sh pq_camera.sh pq_install.sh pq_main.sh')
    anchor = b'if [ "$action" != restore ] && { [ -z "$wid" ]'
    files[MAIN] = replace(main,anchor,replace(SELECT,b'@TABLE@',b'\n'.join(table))+anchor)
    recorder = MENU+'scripts/pq_record.sh'
    files[recorder] = replace(base[recorder], b'  ksh "$scripts/pq_main.sh" "$action" 3>&1 >> "$file" 2> "$err"',
        b'  ksh "$scripts/pq_main.sh" "$action" "$2" 3>&1 >> "$file" 2> "$err"')
    files[MENU+'scripts/pq_camera.sh'] = replace(base[MENU+'scripts/pq_install.sh'],b'pq_record.sh install',b'pq_record.sh install camera')
    begin = base[ESD].index(b'script\n',base[ESD].index(b'Diagnostics v3'))
    end = base[ESD].index(b'\n\n',begin)
    files[ESD] = replace(base[ESD],base[ESD][begin:end],CHOICE)
    return files

if __name__=='__main__':
    source,output=map(Path,sys.argv[1:])
    files=assemble(read_rc6(source))
    with zipfile.ZipFile(output,'x') as archive:
        for name in sorted(files):
            archive.writestr(zipfile.ZipInfo(name),files[name],compress_type=zipfile.ZIP_DEFLATED)
