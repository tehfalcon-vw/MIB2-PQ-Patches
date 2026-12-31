"""Run one exact regional installer on disposable QNX6. Never boot the seeded services."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile

import transaction
from build import MENU, PAYLOAD, replace, trailer
from regional import PROFILES
from regional_bench import ARCHIVES

STOCK = """etc/system/cpu.conf hmi/runHMI.sh hmi/HMI/config/bundles.properties
hmi/HMI/res/configurationmanager.res hmi/Resources/skin1/images.mcf
hmi/Resources/skin1/images.res hmi/Resources/skin1/view/skinanim.res
hmi/Resources/skin1/viewhandler.zip hmi/Resources/skin0/imageidmap.res""".split()

class Scenario:
    def __init__(self, profile, downloads, standard=False):
        self.standard = standard
        self.profile = profile
        self.downloads = downloads
        self.prefix, self.train = PROFILES[profile]
        self.wireless = profile.startswith('EU-')

    def stock(self, home, card, pins, archive):
        from formats import ifs
        from miblab import members
        region, variant = self.profile.split('-')
        platform = 'cpuplus' if variant == 'plus' else 'cpu'
        stem = archive.stem+'/'
        if region != 'US':
            name, digest, stem = ARCHIVES[region]
            archive = self.downloads/name
            with archive.open('rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=digest:
                    raise ValueError(name)
        wanted = set(pins) | {'tsd/'+p for p in STOCK}
        modules = ['config*','hmipq*','sal','connectivitycommon','cpubspfs',
                   'systemimage*' if variant=='plus' else 'common']
        stock = {}
        if self.wireless:
            modules.append('wirelessadapter_sec')
            wanted.add('tsd/bin/wirelessadapter/tsd.mibstd2.system.wirelessadapter.main')
            base = self.prefix+'WirelessBridge/'
            for key in ['startup','pf.conf','pf_wlan.conf']:
                path = 'tsd/bin/system/' if key=='startup' else 'tsd/etc/networking/'
                stock[path+key] = card.read(base+'original.'+key)
            startup = card.read(base+'startup')
            self.selection = b'CFG=/tsd/etc/system/cpu.conf\n'+startup[startup.index(b'# BEGIN wireless-aa'):startup.index(b'# END wireless-aa')]+b'\necho "$CFG"\n'
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            subprocess.run(['7zz','e','-o'+tmp,'-y',archive,
                            *(stem+platform+'/'+m+'/20/default/*.tar.gz' for m in modules)],
                            check=True,stdout=subprocess.DEVNULL)
            for tar in Path(tmp).glob('*.tar.gz'):
                for n,b,l in members(tar):
                    n = n.lstrip('/').replace('tsd/tmp/hmi/','tsd/hmi/')
                    if n.endswith(('.hmi.ifs','/system.ifs')):
                        for sub,body,_ in ifs(b):
                            if sub.lstrip('/') in pins: stock[sub.lstrip('/')] = body
                    elif n in wanted and not l:
                        stock[n] = b
        missing = wanted-stock.keys()
        if missing or any(trailer(stock[n])!=v for n,v in pins.items()):
            raise ValueError(missing, [n for n,v in pins.items() if trailer(stock.get(n,b''))!=v])
        print('Verified stock',self.profile,flush=True)
        return stock

    def fixtures(self):
        if self.wireless:
            yield 'dev/urandom',os.urandom(32),''
            yield 'selection',self.selection,''

    def test(self, template):
        script = template.split(b'# Replay')[0].decode()
        script = replace(script,'MST2_US_VW_PQ_P0478T',self.train)
        script = script.replace('/cardroot/custom/', '/cardroot/'+self.prefix+'custom/')
        script = replace(script,'echo TEST-TOOLBOX','''for dir in PQPlus PQRegions PQCamera; do
  if [ -L "media/mp001/$dir" ]; then
    rm "media/mp001/$dir"
    cp -R "/cardroot/$dir" "media/mp001/$dir"
  fi
done
echo TEST-TOOLBOX''')
        if self.wireless:
            script = script[:script.index('# Verify the actual emergency')] + '''
wb=/tsd/var/wireless-aa
dir=$wb/releases/$(cat "$wb/current")
[ "$(ksh /selection)" = "$dir/cpu.conf" ] && [ -f "$wb/run/sal.permit" ] || exit 71
run restore
[ $? = 2 ] && [ ! -d "$lock" ] || exit 72
rm -f /dev/shmem/wireless-aa.boot
[ "$(ksh /selection)" = "$dir/recovery.conf" ] && [ ! -e "$wb/run/sal.permit" ] || exit 73
rm "$wb/run/wa.permit" || exit 74
echo wrong > "$wb/run/restore-result"
run restore && exit 75
[ -d "$wb" ] && [ -d /tsd/var/mst2-cluster-nav ] || exit 76
echo TEST-RECEIPT-REFUSED
# Model the Bluetooth callback without reaching hardware.
cat "$wb/run/restore-token" > "$wb/run/restore-result" || exit 77
run restore || exit 16
[ ! -e "$wb" ] || exit 78
for f in bin/system/startup etc/networking/pf.conf etc/networking/pf_wlan.conf; do
 cmp /seed/tsd/$f /tsd/$f || exit 79
done
echo TEST-WIRELESS-EXACT
''' + script[script.index('[ ! -e "$lock" ] && [ ! -e /tsd/var/mst2-cluster-nav ]'):]
        if not self.standard:
            script = replace(script, ' ksh "$s/pq_$1.sh"', ' if [ "$1" = install ]; then ksh "$s/pq_camera.sh"; else ksh "$s/pq_$1.sh"; fi')
            script = script.replace('/cardroot/'+self.prefix+'custom/mst2-cluster-nav/', '/cardroot/PQCamera/'+self.profile+'/cluster/')
        else:
            script = replace(script, 'grep -q CameraActivator', '! grep -q CameraActivator')
        return (script+'sync\n').encode()

    def verify(self, log):
        marks = ['TEST-COPY-EXACT','TEST-BUSY-SAFE','TEST-INSTALLED','TEST-RESTORE-EXACT',
                 'TEST-EXIT-0','LABFS-CLOSED','Selected '+self.profile]
        marks += ['TEST-RECEIPT-REFUSED','TEST-WIRELESS-EXACT'] if self.wireless else ['TEST-EMERGENCY-EXACT']
        for mark in marks:
            if mark not in log: raise RuntimeError('Missing '+mark)
        import re
        # The harness tails the last log line every 20s and replays the
        # summary. Compare first occurrences within each successful action.
        for action, count in (('install',6),('restore',3)):
            section=log.rsplit('TEST-RUN-'+action,1)[1]
            live,end,_=section.partition('TEST-'+action+'-EXIT-0')
            steps=list(dict.fromkeys(re.findall(r'^Step ([0-9]+) ',live,re.M)))
            if not end or steps != [str(i) for i in range(1,count+1)]:
                raise RuntimeError('Check '+action+' step ordering '+repr(steps))
        mode='Aftermarket camera | ParkPilot alerts muted'
        if self.standard and mode in log or not self.standard and mode not in log.split('TEST-INSTALLED')[-1]:
            raise RuntimeError('Incorrect edition')
        print('PASS installer',self.profile,'standard' if self.standard else 'camera')

if __name__ == '__main__':
    transaction.main(*(Path(p).resolve() for p in sys.argv[1:5]),
                     Scenario(sys.argv[6],Path(sys.argv[5]).resolve(),'--standard' in sys.argv[7:]))
