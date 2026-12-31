"""Disposable US P0478T Nav QNX6 installer test. No hardware or persistent profile."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from build import build, replace, trailer, MENU, PAYLOAD

TOOLBOX = 'cf74a774f4ba1842abb1b5fb3db71a2deba6d6691844de0ab1d32178750ee9a6'
PREFIX = 'cpu/onlineservices/1/default/tsd/etc/persistence/esd/'
SETUP = b"""set -e
cd /mnt/pqroot
cp -Rp /seed/tsd/. tsd/
ln -s /mnt/persist/media media
mkdir -p tsd/etc/persistence/esd/scripts
cp -Rf /toolbox-esd/. tsd/etc/persistence/esd/
chmod 755 tsd/etc/persistence/esd/scripts/*.sh
echo 'echo TEST-REBOOT-REQUEST; echo request >> /mnt/persist/request' > tsd/etc/persistence/esd/scripts/util_reboot.sh
echo TEST-SEEDED
"""
TEST = b"""set -e
cd /mnt/persist
mkdir -p media/mp001/backup
# This shell-only boot has no J5 persistence manager.
echo '46924065 401 25 MST2_US_VW_PQ_P0478T' > /tsd/var/persistence/.persistence.vault
for a in /cardroot/*; do ln -s "$a" "media/mp001/${a##*/}"; done
s=/tsd/etc/persistence/esd/scripts
echo TEST-TOOLBOX
ksh $s/copy_esd.sh
for a in /media/mp001/custom/greenmenu/scripts/*.sh; do cmp "$a" "$s/${a##*/}"; done
cmp /media/mp001/custom/greenmenu/mst2-cluster-nav.esd /tsd/etc/persistence/esd/mst2-cluster-nav.esd
echo TEST-COPY-EXACT
run() {
 echo TEST-RUN-$1
 (while sleep 20; do for f in /media/mp001/PQ-Patches-Logs/*-$1-*/*.txt; do tail -1 "$f"; done; done) &
 watch=$!
 ksh "$s/pq_$1.sh"
 result=$?
 kill $watch || :
 echo TEST-$1-EXIT-$result
 for f in /media/mp001/PQ-Patches-Logs/*-$1-*/*.txt; do tail -12 "$f"; done
 return $result
}
set +e
lock=/tsd/var/pq-patches.lock
mkdir "$lock" || exit 20
run install && exit 21
grep -q "Install or Restore lock exists" /media/mp001/PQ-Patches-Logs/*-install-*/*.txt || exit 30
[ -d "$lock" ] && [ ! -e request ] && [ ! -e /tsd/var/mst2-cluster-nav ] || exit 22
rmdir "$lock" || exit 23
echo TEST-BUSY-SAFE
run diagnose || exit 24
run install || exit 13
[ ! -e "$lock" ] && [ -s request ] || exit 25
cmp /cardroot/custom/mst2-cluster-nav/mst2-cluster-nav.jar /tsd/var/mst2-cluster-nav/mst2-cluster-nav.jar || exit 26
grep -q CameraActivator /tsd/hmi/HMI/config/bundles.properties || exit 27
echo TEST-INSTALLED
run diagnose || exit 15
# Verify the actual emergency block, without launching a target HMI.
touch /media/mp001/mst2-cluster-nav-disable || exit 31
VERSION=H29.319.93 ksh /cardroot/custom/mst2-cluster-nav/runHMI.block || exit 32
cmp /seed/tsd/etc/system/cpu.conf /tsd/etc/system/cpu.conf || exit 33
cmp /seed/tsd/hmi/HMI/config/bundles.properties /tsd/hmi/HMI/config/bundles.properties || exit 34
[ ! -e /tsd/var/mst2-cluster-nav/enabled ] || exit 35
echo TEST-EMERGENCY-EXACT
rm /media/mp001/mst2-cluster-nav-disable || exit 36
run restore || exit 16
[ ! -e "$lock" ] && [ ! -e /tsd/var/mst2-cluster-nav ] || exit 28
for f in etc/system/cpu.conf hmi/runHMI.sh hmi/HMI/config/bundles.properties hmi/HMI/res/configurationmanager.res hmi/Resources/skin1/images.mcf hmi/Resources/skin1/images.res hmi/Resources/skin1/view/skinanim.res hmi/Resources/skin1/viewhandler.zip; do
 cmp /seed/tsd/$f /tsd/$f || exit 19
done
[ "$(cat request)" = request ] || exit 29
echo TEST-RESTORE-EXACT
# Replay the radio's stderr pattern only after the real transaction.
# The reboot helper is still a counter in this disposable guest.
mkdir /mnt/persist/replay || exit 39
cp "$s/mcn_common.sh" "$s/util_reboot.sh" /mnt/persist/replay/ || exit 39
s=/mnt/persist/replay
cp /replay-recorder "$s/pq_record.sh" || exit 39
cat > "$s/pq_main.sh" <<'WORKER' || exit 40
echo 'Selected US-nav'
cat /mnt/persist/trace >&2
echo 'PQ Patches installed permanently. Verified NAV'
WORKER
prefix='awk:1:SignalAction:libsigsevfix.so.1@sigaction+0x44(0x000037e8):SignalAction_2(pid=0, sigstub=1019c34, signo='
echo "${prefix}11, act=ffb80, oact=ffb80) denied" > trace || exit 41
echo "${prefix}10, act=ffb80, oact=ffb80) allowed" >> trace || exit 42
rm request || exit 43
ksh "$s/pq_record.sh" install || exit 44
[ "$(cat request)" = request ] || exit 45
rm request || exit 46
echo unexpected >> trace || exit 47
ksh "$s/pq_record.sh" install && exit 48
[ ! -e request ] || exit 49
echo TEST-TRACE-SAFE
sync
"""
COMMAND = b"""exec 2>&1; echo TEST-BEGIN; export JAVA_HOME=/j9; export LD_BOOTLIBRARY_PATH=$LD_LIBRARY_PATH; . /labfs/mount.sh; /bin/ksh /labsetup; echo TEST-EXIT-$?; cd /; . /labfs/close.sh; echo HMI-END"""


def main(source, resources, combined, toolbox, scenario=None):
    sys.path.insert(0, str(source))
    from miblab import check_network
    check_network()
    if hashlib.sha256(toolbox.read_bytes()).hexdigest() != TOOLBOX:
        raise ValueError('Expected original Toolbox v1.5.1')
    home = Path(tempfile.mkdtemp(prefix='camera-install-'))
    print(home, flush=True)
    os.environ.update(HOME=str(home), MIBLAB_DESKTOP_WORK=str(home/'work'),
                      MIBLAB_PREBUILT=str(resources/'Prebuilt'), MIBLAB_TS_GL='0',
                      MIBLAB_ARCHIVES=str(resources/'Firmware'))
    os.environ.pop('MIBLAB_LIVE', None)
    import technisat as t
    from shims import host_tools
    host_tools.qemu = t.QEMU = str(resources/'Runtime/bin/qemu-system-arm')
    cache = home/'work/technisat'
    cache.mkdir(parents=True)
    t.WORK.mkdir()
    if t.WORK.parent != home/'work':
        raise RuntimeError('Non-disposable profile')
    profile = getattr(scenario, 'profile', None)
    variant = profile.split('-')[1] if profile else 'nav'
    platform = 'cpuplus' if variant=='plus' else 'cpu'
    prefix = ''
    if profile:
        import json, runpy
        from build import RC
        runpy.run_path(str(RC/'verify.py'))['verify'](combined, json.loads((RC/'release-pins.json').read_text()))
        from regional import PROFILES
        prefix = PROFILES[profile][0]
        import shutil
        shutil.copyfile(combined,home/'lab.zip')
    else:
        build(combined, home/'lab.zip', aftermarket=True, installer=True)
    card = zipfile.ZipFile(home/'lab.zip')
    tb = zipfile.ZipFile(toolbox)
    archive = next((resources/'Firmware').glob('*US_VW_PQ_P0478T*.7z'))
    pins = {p[1:]: crc.encode() for p,crc in (line.split() for line in
            card.read(prefix+PAYLOAD+'firmware.list').decode().splitlines()[1:])}
    stock = scenario.stock(home,card,pins,archive) if profile else {}
    for module in ('sal','connectivitycommon','common','cpubspfs','media','serviceapple_vw','serviceusb_sec'):
        if profile: break
        path = home/(module+'.tar.gz')
        with path.open('wb') as out:
            subprocess.run([host_tools.seven,'x','-so',archive,archive.stem+'/cpu/'+module+'/20/default/*.tar.gz'],
                           stdout=out,check=True)
        for n,b,l in t.members(path):
            if n[1:] in pins:
                stock[n[1:]] = b
    prep = t.prepare
    t.dsi_launcher = lambda b: b
    def items(rows):
        rows = list(rows)
        for n in card.namelist():
            if n.startswith('PQCamera/') and not n.startswith('PQCamera/'+str(profile)+'/'): continue
            if n.startswith(('PQRegions/','PQPlus/')) and n != "PQPlus/PLUS-EXPERIMENTAL" and not (prefix and n.startswith(prefix)): continue
            b = card.read(n)
            yield 'cardroot/'+n,b,''
        for n in tb.namelist():
            if n.startswith(PREFIX) and not n.endswith('/'):
                yield 'toolbox-esd/'+n[len(PREFIX):],tb.read(n),''
        if scenario:
            yield from scenario.fixtures()
        yield 'replay-recorder', replace(card.read(MENU+'scripts/pq_record.sh'),
            b'scripts=/tsd/etc/persistence/esd/scripts', b'scripts=/mnt/persist/replay'), ''
        yield 'labsetup', scenario.test(TEST) if scenario else TEST, ''
        yield 'labseed', SETUP, ''
        for n,b,l in t.members(cache/f'support/{platform}_cpubspfs_20_default.tar.gz'):
            if n.split('/')[-1] in 'gzip gawk hd awk cmp grep head od rmdir sed tail touch cksum chmod uname tr'.split():
                yield n[1:],b,l
        for n,b,l in rows:
            if not profile and n in pins: stock[n] = b
        if profile:
            rows = [(n,b,l) for n,b,l in rows if n not in stock]
            rows.extend((n,b,'') for n,b in stock.items())
        for n,crc in pins.items():
            if n not in stock or trailer(stock[n]) != crc: raise ValueError(n)
            if not any(p==n for p,_,_ in rows): rows.append((n,stock[n],''))
        for n,b,l in rows:
            if n=='labfs/mount.sh':
                b=replace(b,b'umount /mnt/pqroot',b'/bin/ksh /labseed || exit 1\numount /mnt/pqroot')
            if n.startswith('tsd/') and not n.startswith('tsd/hmi/ifs/'):
                n='seed/'+n
            yield n,b,l
    t.prepare=lambda raw,rows,*a,**kw:prep(raw,items(rows),*a,**kw,ipc_command=COMMAND)
    check_network()
    t.probe(variant,True,result=home,profile_name='installer',hmi_timeout=1200)
    log=(home/'console.txt').read_text(errors='replace')
    if scenario:
        return scenario.verify(log)
    for marker in ('TEST-COPY-EXACT','TEST-BUSY-SAFE','TEST-INSTALLED','TEST-EMERGENCY-EXACT','TEST-RESTORE-EXACT',
                   'TEST-TRACE-SAFE','TEST-EXIT-0','LABFS-CLOSED'):
        if marker not in log: raise RuntimeError('Missing '+marker)
    print('PASS Toolbox copy, lock, install and exact restore')


if __name__ == '__main__':
    main(*(Path(p).resolve() for p in sys.argv[1:]))
