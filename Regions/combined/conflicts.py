"""Run the preflight against synthetic inputs only, stopping before any installer writes."""
from pathlib import Path
import tempfile
import subprocess

root = Path(__file__).resolve().parents[2]
scripts = root / 'Regions/combined/scripts'
import zipfile
card = zipfile.ZipFile('joint.zip')
menu = card.read('custom/greenmenu/mst2-cluster-nav.esd').decode()
assert 'Diagnostics v3' in menu and 'Uninstall / Restore' in menu
assert 'screen PQ_Patches Customization' in menu and 'Cluster_Navigation' not in menu
stock = """service iMX6.SAL
   envar LD_PRELOAD /lib/libmmappriofix.so.1
   envar LD_LIBRARY_PATH /tsd/lib/common:/tsd/lib/sal/carplay:/tsd/lib/sal/gal:/tsd/lib/connectivitycommon
   command /tsd/bin/sal/tsd.mibstd2.sal.main
service other
   envar LD_PRELOAD unrelated
"""
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    common = (scripts / 'mcn_common.sh').read_text()
    report = (scripts / 'pq_report.sh').read_text().replace('/tsd/var/persistence/.persistence.vault', '/dev/null')
    main = (scripts / 'pq_main.sh').read_text()
    header = main[main.index('action=$1'):main.index('CARD=$(mcn_card)')]
    fresh = main[main.index('fresh()'):main.index('. "$scripts/pq_report.sh"')]
    choose = main[main.index('pq_detect ||'):main.index('# INCLUDE_BRIDGE')]
    setup = """
wb_fresh() { return 0; }
CARD=.
MCN=cluster
LIBDIR=libs
STATE=state
HMI_SH=runHMI.sh
HMI_BAK=runHMI.sh.bak
NAVIGNORE_JAR=NavActiveIgnore.jar
BUNDLES=bundles.properties
CPU_CONF=cpu.conf
owned() { return 1; }
pq_inventory() { echo inventory; }
"""
    (folder / 'PQPlus').mkdir()
    (folder / 'PQPlus/PLUS-EXPERIMENTAL').touch()

    def check(action, expected='', cpu=stock, startup='', backup='', changed=''):
        (folder / 'cpu.conf').write_text(cpu)
        (folder / 'runHMI.sh').write_text('VERSION=H29.319.93\n' + startup)
        (folder / 'runHMI.sh.bak').write_text(backup)
        (folder / 'bundles.properties').write_text('Bundle.Startup.Lateload = 1,2\n')
        mock = 'pq_id() { case "$1" in\n'
        for name, value in ids.items():
            mock += name + ') echo ' + ('unknown' if changed and name.endswith(changed) else value) + ' ;;\n'
        code = '\n'.join([common, report, header, fresh.replace('/media/', './media/'), setup,
                          mock, 'esac\n}', choose, 'fresh'])
        run = subprocess.run(['/bin/ksh', '-c', code, 'test', action], cwd=tmp, text=True, capture_output=True)
        if expected:
            tail = '\n'.join(run.stdout.splitlines()[-6:])
            assert run.returncode == 1 and expected in tail and ('Restore to stock first' in tail or 'Check stock files first' in tail), run
        else:
            assert run.returncode == 0, run

    for tree in ('SD', 'PLUS/overlay', 'Regions/overlay/PQRegions/CN-nav', 'Regions/overlay/PQRegions/EU-nav', 'Regions/overlay/PQRegions/EU-plus', 'Regions/overlay/PQRegions/RoA-plus'):
        lines = (root / tree / 'custom/mst2-cluster-nav/firmware.list').read_text().splitlines()
        ids = dict(line.split() for line in lines if line.startswith('/'))
        for action in ('install', 'diagnose'):
            check(action, startup='# AAtoKombi disabled')
            check(action, 'AA-receiver', changed='receiver.so')
            check(action, 'CarPlay-AirPlay', changed='airplay.so')
            check(action, 'CarPlay-support', changed='support.so')
            check(action, 'SAL', changed='sal.main')
            check(action, 'runHMI.sh', startup='load AAtoKombi.jar')
            check(action, 'runHMI.sh.bak', backup='load CarPlayNowPlaying.jar')
            check(action, 'cpu.conf', cpu=stock.replace('/tsd/lib/common', '/override:/tsd/lib/common'))
            check(action, 'cpu.conf', cpu=stock.replace('fix.so.1', 'fix.so.1:/extra.so'))
print('PASS: PQ_Patches menu and six-profile phone patch preflight for Install and Diagnostics')
