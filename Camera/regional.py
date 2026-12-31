"""Build a single-profile camera package. Defaults to diagnostics only."""
import argparse
import hashlib
from pathlib import Path
import zipfile

from build import MENU, PAYLOAD, RC, replace, trailer, update_payload

# Exact combined archive previously verified against rc.6 base-pins.json.
RC6 = 'be05608d0019e3cec2897e0c57183db2894d0a58b3b6e3228bdf21b5d71ff4da'
PROFILES = {
    'US-nav': ('', 'MST2_US_VW_PQ_P0478T'),
    'US-plus': ('PQPlus/', 'MST2_US_VW_PQ_P0478T'),
    'EU-nav': ('PQRegions/EU-nav/', 'MST2_EU_VW_PQ_P0478T'),
    'EU-plus': ('PQRegions/EU-plus/', 'MST2_EU_VW_PQ_P0478T'),
}


def read_rc6(path):
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != RC6:
            raise ValueError('Expected original rc.6 Combined.zip')
        f.seek(0)
        with zipfile.ZipFile(f) as z:
            return {n: z.read(n) for n in z.namelist()}


def gate(profile):
    _, train = PROFILES[profile]
    return f'''
[ "$profile_key" = {profile} ] || pq_abort "Wrong camera profile. Requires {profile}."
if [ "$action" != restore ]; then
  [ "$train" = {train} ] || pq_abort "Cannot confirm {train}."
fi
progress "Camera exit | {profile} | No parking sensors"
'''.encode()


def candidate(original, profile, *, installer=False):
    prefix, _ = PROFILES[profile]
    files = original.copy()
    update_payload(files, prefix + PAYLOAD, True)
    main = MENU+'scripts/pq_main.sh'
    if profile in ('EU-nav','EU-plus'):
        owner = prefix+'WirelessBridge/pq.owner'
        manifest = prefix+PAYLOAD+'MANIFEST'
        if original[owner] != trailer(original[manifest])+b'\n':
            raise ValueError('Wrong WirelessBridge ownership before camera update')
        files[owner] = trailer(files[manifest])+b'\n'
        files[main] = replace(files[main], b'pq.owner:'+trailer(original[owner]),
                              b'pq.owner:'+trailer(files[owner]))
    anchor = b'progress "Selected $profile_key"'
    files[main] = replace(files[main], anchor, anchor + gate(profile))
    if installer:
        menu = MENU+'mst2-cluster-nav.esd'
        files[menu] = replace(files[menu], b'PQ Patches rc.6 | US EU CN 0478T / RoA 0475T',
                              f'PQ rc.6 Camera | {profile} | No sensors only'.encode())
        files[menu] = replace(files[menu], b'Install permanently - restarts on success',
                              b'Install + mute ParkPilot alerts | Reboots')
        return files
    # Never enable an untested profile by changing the customer menu.
    anchor = b'scripts=/tsd/etc/persistence/esd/scripts'
    files[main] = replace(files[main], anchor, b'''if [ "$1" != diagnose ]; then
  echo "STOP Camera lab build. Install and restore disabled."
  exit 1
fi
''' + anchor)
    menu = MENU+'mst2-cluster-nav.esd'
    for old, new in [
        (b'PQ Patches rc.6 | US EU CN 0478T / RoA 0475T', f'Camera lab | {profile} | Diagnostics only'.encode()),
        (b'EU/CN Wireless AA beta. NavSD cluster required.', b'No parking sensors. ParkPilot alerts muted.'),
        (b'Install permanently - restarts on success', b'Install disabled'),
        (b'Uninstall / Restore (EU/CN needs recovery boot)', b'Restore disabled')]:
        files[menu] = replace(files[menu], old, new)
    return files


# Each entry is a digest of every path and uncompressed file in the tested
# installer. Changing a menu, script, JAR or payload invalidates approval.
TESTED = {}

def fingerprint(files):
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode() + bytes(1) + hashlib.sha256(files[name]).digest())
    return digest.hexdigest()


def export(combined, profile, output, *, installer=False):
    if profile not in PROFILES:
        raise ValueError('Unsupported camera profile '+profile)
    if installer and profile not in TESTED:
        raise ValueError('No qualified regional installer for '+profile)
    files = candidate(read_rc6(combined), profile, installer=installer)
    if installer and fingerprint(files) != TESTED[profile]:
        raise ValueError('Build differs from tested files')
    import tempfile
    import os
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        tmp = Path(directory)/'card.zip'
        with zipfile.ZipFile(tmp, 'x') as out:
            for name, data in files.items():
                out.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(tmp) as check:
            if check.namelist()!=list(files) or any(check.read(n)!=b for n,b in files.items()):
                raise ValueError('ZIP verification failed')
        os.link(tmp, output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('combined', type=Path)
    parser.add_argument('profile', choices=PROFILES)
    parser.add_argument('output', type=Path)
    parser.add_argument('--aftermarket-no-sensors', action='store_true',
                        help='Experimental full installation. Mutes genuine ParkPilot alerts too.')
    args = parser.parse_args()
    export(args.combined, args.profile, args.output, installer=args.aftermarket_no_sensors)
