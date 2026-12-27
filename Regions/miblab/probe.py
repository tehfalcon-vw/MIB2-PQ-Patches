import os,sys,zipfile,time
from pathlib import Path
import technisat as t
from shims import car_images,host_tools,audi_disk as ad
t.check_network()
print('Denied both network probes')
root=Path(os.environ['TROOT'])
name=sys.argv[1];out=root/name;out.mkdir()
v=name.split('-')[1]
platform='cpuplus' if v=='plus' else 'cpu'
base=Path(os.environ['B'])
cache=Path(os.environ['D'])/'technisat'
fw=root.parent/name/'stock'
z=zipfile.ZipFile(root.parent/'preview.zip')
prefix='PQRegions/'+name+'/'
ad.SECTORS=655360
ad.SIZE=ad.SECTORS*512
orig=ad.Disk.__init__
def setup(self,*a,**kw):
 orig(self,*a,**kw);self.address=0x40000000
ad.Disk.__init__=setup
car_images.overlay=lambda *a:{}
prep=t.prepare
cmd=b"""exec 2>&1; echo MIBLAB-BEGIN; export JAVA_HOME=/j9; export LD_BOOTLIBRARY_PATH=$LD_LIBRARY_PATH; . /labfs/mount.sh; /bin/ksh /labsetup; echo TEST-EXIT-$?; cd /; . /labfs/close.sh; echo HMI-END"""
seed=b'''set -e
cd /mnt/persist
echo TEST-SEED
mkdir -p var media/mp001/backup esd; ln -s media/mp001 sd
cp -R /seed/system system
cp -R /seed/hmi hmi
cp -R /seed/lib lib
ln -s /ramifs /mnt/persist/hmi/ifs
cp -R /stockesd/. esd
for a in /cardroot/*; do ln -s "$a" "/mnt/persist/sd/${a##*/}"; done
rm sd/PQRegions; cp -R /cardroot/PQRegions sd/PQRegions
if [ -e sd/PQPlus ]; then rm sd/PQPlus; cp -R /cardroot/PQPlus sd/PQPlus; fi
echo TEST-TOOLBOX
cp -Rf /toolbox-esd/. esd
s=/tsd/etc/persistence/esd/scripts
chmod 755 $s/*.sh
ksh $s/copy_esd.sh
for a in /media/mp001/custom/greenmenu/scripts/*.sh; do cmp "$a" "$s/${a##*/}"; done
cmp /media/mp001/custom/greenmenu/mst2-cluster-nav.esd esd/mst2-cluster-nav.esd
echo TEST-COPY-EXACT
set +e
run() {
 echo TEST-RUN-$1
 (while sleep 10; do for l in /media/mp001/PQ-Patches-Logs/*-$1-*/*.txt; do tail -1 "$l"; done; done) &
 watch=$!
 ksh "$s/pq_$1.sh"
 result=$?
 kill $watch || :
 echo TEST-$1-EXIT-$result
 for a in /media/mp001/PQ-Patches-Logs/*-$1-*/*.txt; do cat "$a"; done
 return $result
}
echo TEST-REBOOT-STUB
echo 'echo TEST-REBOOT-REQUEST; touch /mnt/persist/request' > $s/util_reboot.sh
lock=/tsd/var/pq-patches.lock
mkdir "$lock" || exit 20
run install && exit 21
[ -d "$lock" ] && [ ! -e /mnt/persist/request ] && [ ! -e /tsd/var/mst2-cluster-nav ] || exit 22
rmdir "$lock" || exit 23
echo TEST-BUSY-SAFE
run diagnose || exit 24
echo TEST-ADAPT-MOUNTS
sed -e 's@/bin/mount -t qnx6 -o remount,rw /dev/hd0t177 /@true@g' -e 's@/bin/mount -t qnx6 -o remount,ro /dev/hd0t177 /@true@g' $s/mcn_common.sh > /mnt/persist/adapt
cp /mnt/persist/adapt $s/mcn_common.sh || exit 12
cmp /media/mp001/custom/greenmenu/scripts/pq_main.sh $s/pq_main.sh || exit 30
echo TEST-WORKER-EXACT
run install || exit 13
[ ! -e "$lock" ] || exit 25
echo TEST-INSTALL-UNLOCKED
if [ -d sd/PQRegions/CN-nav ]; then
 [ ! -e hmi/Resources/.pq0478dots ] || exit 31
 for f in HMI/res/configurationmanager.res Resources/skin1/images.mcf Resources/skin1/images.res Resources/skin1/view/skinanim.res Resources/skin1/viewhandler.zip; do cmp /seed/hmi/$f hmi/$f || exit 32; done
 echo TEST-CN-NATIVE
fi
test -e /mnt/persist/request || exit 14
run diagnose || exit 15
run restore || exit 16
[ ! -e "$lock" ] || exit 26
echo TEST-RESTORE-UNLOCKED
cmp /seed/system/cpu.conf system/cpu.conf || exit 17
cmp /seed/hmi/runHMI.sh hmi/runHMI.sh || exit 18
for f in HMI/config/bundles.properties HMI/res/configurationmanager.res Resources/skin1/images.mcf Resources/skin1/images.res Resources/skin1/view/skinanim.res Resources/skin1/viewhandler.zip; do cmp /seed/hmi/$f hmi/$f || exit 19; done
echo TEST-RESTORE-EXACT
sync
'''
def mod(items):
 items=list(items)
 for n in z.namelist():
  if n.startswith(('PQPlus/custom','PQPlus/PQDots','PQDots/')) or (n.startswith('PQRegions/') and not n.startswith(prefix)):continue
  yield 'cardroot/'+n,z.read(n),''
 for f in (base/'r4test/sd/cpu/onlineservices/1/default/tsd/etc/persistence/esd').rglob('*'):
  if f.is_file():yield 'toolbox-esd/'+str(f).split('/persistence/esd/')[1],f.read_bytes(),''
 yield 'media',b'','/mnt/persist/media'
 for fn,b,l in t.members(cache/f'support/{platform}_esd_sec_20_default.tar.gz'):
  if '/persistence/esd/' in fn:yield 'stockesd/'+fn.split('/persistence/esd/')[1],b,l
 for n,l in [('tsd/etc/persistence/esd','esd'),('tsd/hmi','hmi'),('tsd/etc/system','system'),('tsd/var','var'),('tsd/lib','lib')]:
  yield n,b'','/mnt/persist/'+l
 for n,b,l in t.members(cache/f'support/{platform}_cpubspfs_20_default.tar.gz'):
  if n.split('/')[-1] in 'gzip gawk hd awk cmp grep head od rmdir sed tail touch cksum chmod uname'.split():yield n[1:],b,l
 def adapt(n):
  if n.startswith('tsd/hmi/ifs/'):return n.replace('tsd/hmi/ifs/','ramifs/')
  if n.startswith(('tsd/hmi/','tsd/etc/system/','tsd/lib/')):return n.replace('tsd/hmi/','seed/hmi/').replace('tsd/etc/system/','seed/system/').replace('tsd/lib/','seed/lib/')
  return n
 for row in z.read(prefix+'custom/mst2-cluster-nav/firmware.list').decode().splitlines()[1:]:
  n=row.split()[0][1:]
  if n not in {r[0] for r in items}:yield adapt(n),(fw/n).read_bytes(),''
 yield 'labsetup',seed,''
 for n,b,l in items:
  if n=='tsd/var/root' or n.startswith('tsd/etc/persistence/esd/'):continue
  if (fw/n).is_file(): b=(fw/n).read_bytes();l=''
  yield adapt(n),b,l
def prepare(raw,items,*a,**kw):return prep(raw,mod(items),*a,**kw,ipc_command=cmd)
t.prepare=prepare
host_tools.session_expired=lambda folder,start:(folder/'stop').exists() or time.monotonic()-start>900
t.probe(v,True,result=out,profile_name='desktop')
