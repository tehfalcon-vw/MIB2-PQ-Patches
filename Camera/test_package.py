"""Offline test on macOS. Never run any extracted native binary."""
from pathlib import Path
import io
import subprocess
import sys
import tempfile
import zipfile

from build import build, MENU, PAYLOAD, JAR, trailer


def test(combined, fixtures=None, *, aftermarket=False, installer=False):
    if not __debug__:
        raise RuntimeError('Package checks require assertions')
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        out = root/'bench.zip'
        build(combined, out, aftermarket=aftermarket, installer=installer)
        with zipfile.ZipFile(out) as z, zipfile.ZipFile(combined) as original:
            assert set(z.namelist()) == set(original.namelist())
            changed = {n for n in z.namelist() if z.read(n) != original.read(n)}
            assert changed == {PAYLOAD+n for n in (JAR,'bundles.block','runHMI.block','MANIFEST')} | {
                MENU+n for n in ('scripts/pq_main.sh','scripts/mcn_common.sh','mst2-cluster-nav.esd')}
            old = zipfile.ZipFile(io.BytesIO(original.read(PAYLOAD+JAR)))
            new = zipfile.ZipFile(io.BytesIO(z.read(PAYLOAD+JAR)))
            assert set(new.namelist())-set(old.namelist()) == {'mst2/clusternav/CameraActivator.class'}
            assert all(new.read(n) == old.read(n) for n in old.namelist())
            camera = new.read('mst2/clusternav/CameraActivator.class')
            assert (b'CAM-AFTERMARKET' in camera) == aftermarket
            assert (b'pdcFailureNotificationDone' in camera) == aftermarket
            assert b'vpsFailureActive' not in camera and b'pdcFailureActive' not in camera
            z.extractall(root)
        scripts = root/MENU/'scripts'
        common = (scripts/'mcn_common.sh').read_text()
        main = (scripts/'pq_main.sh').read_text()
        payload = root/PAYLOAD
        for name in ['pq_main.sh','mcn_common.sh']:
            subprocess.run(['ksh','-n',scripts/name],check=True)
        # Run only the lab guard. Reaching the first unit path fails the test.
        prefix, divider, _ = main.partition('scripts=/tsd/etc/persistence/esd/scripts')
        assert divider and ('Installation disabled' in prefix) != installer
        if installer:
            assert 'ParkPilot alerts muted' in (root/MENU/'mst2-cluster-nav.esd').read_text()
        for action, expected in [('install', 73 if installer else 1), ('restore', 73), ('diagnose', 73)]:
            result = subprocess.run(['ksh', '-c', prefix+'exit 73', 'lab', action],
                                    capture_output=True, text=True)
            assert result.returncode == expected
            assert ('Installation disabled' in result.stdout) == (action == 'install' and not installer)
        gate = main.split('progress "Selected $profile_key"',1)[1].split('progress "Camera exit',1)[0]
        for profile, train, expected in [
                ('US-nav','MST2_US_VW_PQ_P0478T',0),('US-plus','MST2_US_VW_PQ_P0478T',1),
                ('US-nav','unknown',1),('EU-nav','MST2_EU_VW_PQ_P0478T',1),
                ('US-nav','MST2_US_VW_PQ_P0477T',1)]:
            result = subprocess.run(['ksh','-c',
                'pq_abort() { exit 1; }; action=install; profile_key=$1; train=$2\n'+gate,
                'gate',profile,train])
            assert result.returncode == expected
        manifest = trailer((payload/'MANIFEST').read_bytes()).decode()
        assert 'PQ_MANIFEST='+manifest in common.split('US-nav)')[-1].split(';;')[0]
        block = trailer((payload/'runHMI.block').read_bytes()).decode()
        assert 'PQ_BLOCK='+block in common
        # Exercise the packaged restore helper against local disposable paths.
        restore = main[main.index('original() {'):main.index('originals() {')]
        (root/'restore.sh').write_text(restore)
        if fixtures:
            (root/'hmi').write_bytes((fixtures/'runHMI.sh').read_bytes())
            (root/'bundles').write_bytes((fixtures/'bundles.properties').read_bytes())
        else:
            (root/'hmi').write_text('BOOTCLASSPATH="$IFSDIR/tsd.mibstd2.hmi.v2.jxe:test"\n')
            (root/'bundles').write_text('Bundle.Startup.Lateload = 1,2,3\n')
        startup = (payload/'runHMI.block').read_text()
        assert startup.count('CameraActivator') == 2
        begin = startup.index('if [ -z "$MCN_UNLOAD" ] && [ -e "$MCN/enabled" ]; then\n  camera_pin')
        guard = startup[begin:startup.index('if [ -n "$MCN_UNLOAD" ]; then', begin)]
        (root/'enabled').touch()
        data = (payload/JAR).read_bytes()
        for sample, reject in [(data, False), (data[:200], True), (None, True)]:
            if sample is None:
                (root/JAR).unlink()
            else:
                (root/JAR).write_bytes(sample)
            result = subprocess.run(['ksh', '-c', 'MCN=$1; MCN_UNLOAD=\n'+guard+'echo "$MCN_UNLOAD"',
                                     'guard', root], capture_output=True, check=True)
            assert bool(result.stdout.strip()) == reject
        subprocess.run(['ksh','-c',r'''
set -e
. ./custom/greenmenu/scripts/mcn_common.sh
MCN_TMP=.
HMI_SH=./hmi
BUNDLES=./bundles
SRC=./custom/mst2-cluster-nav
profile_key=US-nav
PQ_BLOCK=$1
mcn_verify_card "$SRC"
cp hmi saved.hmi
cp bundles saved.bundles
mcn_rewrite "$HMI_SH" mcn_strip_block mcn_hmi_with_block "$SRC/runHMI.block"
mcn_dots_ready
mcn_rewrite "$BUNDLES" mcn_bundles_remove mcn_bundles_with_block "$SRC/bundles.block"
grep -q '^Bundle.Activator.58 = mst2.clusternav.CameraActivator$' bundles
mcn_bundles_remove | cmp - saved.bundles
mcn_strip_block hmi | cmp - saved.hmi
. ./restore.sh
mkdir backup lock
BACK=./backup
lock=./lock
cp saved.hmi backup/runHMI.sh
cp saved.bundles backup/bundles.properties
cp hmi patched.hmi
phase=inspect
echo '# third-party edit' >> hmi
cp hmi conflict
if original hmi runHMI.sh mcn_strip_block; then exit 18; fi
cmp hmi conflict
cp patched.hmi hmi
mv backup/bundles.properties backup/saved
if original bundles bundles.properties mcn_bundles_remove; then exit 19; fi
mv backup/saved backup/bundles.properties
original hmi runHMI.sh mcn_strip_block
original bundles bundles.properties mcn_bundles_remove
phase=restore
touch hmi.mcn
if original hmi runHMI.sh mcn_strip_block; then exit 20; fi
cmp hmi patched.hmi
rm hmi.mcn
original hmi runHMI.sh mcn_strip_block
original hmi runHMI.sh mcn_strip_block
original bundles bundles.properties mcn_bundles_remove
cmp hmi saved.hmi
cmp bundles saved.bundles
echo broken >> "$SRC/mst2-cluster-nav.jar"
if mcn_verify_card "$SRC"; then exit 17; fi
''','test',block],cwd=root,check=True)
        print('PASS package scope, profile gate, registration, strip round trip and corrupt JAR rejection')


if __name__ == '__main__':
    for mode, install in ((False, False), (True, False), (True, True)):
        test(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None,
             aftermarket=mode, installer=install)
