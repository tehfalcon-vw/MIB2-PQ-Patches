"""Offline WirelessBridge compatibility and existing-installation regression checks."""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

upstream = Path('wireless').resolve()
assert subprocess.check_output(['git','-C',str(upstream),'rev-parse','HEAD'],text=True).strip() == '8fd6e41cac36e3b1757bd70cc677c391169a5399'
sys.path.insert(0, str(upstream))
from installer.firmware import INPUTS, resolve, UnsupportedFirmware

z = zipfile.ZipFile('preview.zip')
script = z.read('custom/greenmenu/scripts/pq_main.sh').decode()
guard = script[script.index('if [ "$action" != restore ]; then\n  [ ! -e /tsd/var/wireless-aa'):script.index('\nreport() {')]
for key in ('EU-nav','EU-plus','CN-nav'):
    for patched in (False,True):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for role, file in INPUTS.items():
                dest = folder/file
                dest.parent.mkdir(exist_ok=True,parents=True)
                data = (Path('wb')/key/'inputs'/file).read_bytes()
                if patched and role=='gal':
                    data = z.read(f'PQRegions/{key}/custom/mst2-cluster-nav/libext.google.gal.receiver.so')
                dest.write_bytes(data)
            try:
                result = resolve(folder)['profile']
            except UnsupportedFirmware as e:
                result = str(e).split(':')[0]
            print(key, 'PQ' if patched else 'stock', result)
            expected = 'Unknown WA/SAL combination' if key=='EU-plus' else (
                'p0478t-eu-cpu' if key=='EU-nav' and not patched else 'Unverified GAL implementation')
            assert result == expected

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    def check(action, rc):
        command = 'pq_abort() { exit 42; }\naction='+action+'\n'+guard.replace('/tsd/','./')+'\nexit 0\n'
        assert subprocess.run(['/bin/ksh','-c',command],cwd=tmp).returncode==rc
    check('install',0)
    for name in ('var/wireless-aa','bin/system/startup','etc/networking/pf.conf','etc/networking/pf_wlan.conf'):
        f = folder/name
        f.parent.mkdir(parents=True, exist_ok=True)
        if name=='var/wireless-aa':
            f.symlink_to('missing')
        else:
            f.write_bytes((Path('wb/EU-nav/package')/f.name).read_bytes())
        check('install',42)
        check('diagnose',42)
        check('restore',0)
        f.unlink()
print('PASS WirelessBridge conflict checks')
