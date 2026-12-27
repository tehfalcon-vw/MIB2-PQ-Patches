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
fw=Path(__file__).resolve().parents[1]/name/'stock'
z=zipfile.ZipFile(Path(__file__).resolve().parents[1]/'preview.zip')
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
seed=(Path(__file__).parent/'seed').read_bytes()
def mod(items):
 import json
 items=list(items)
 source=Path(__file__).parent/name
 pkg=source/'fixture'
 release=json.loads((pkg/'LAB-ONLY.json').read_text())['release']
 yield 'selection',(source/'selection').read_bytes(),''
 yield 'tsd/etc/system',b'','/mnt/persist/system'
 yield 'media',b'','/mnt/persist/media'
 yield 'releaseid' ,release.encode()+b'\n',''
 yield 'labsetup',seed,''
 yield 'probe',(source/'probe').read_bytes(),''
 yield 'tsd/var',b'','/mnt/persist/var'
 for f in pkg.iterdir():yield 'testpackage/'+f.name,f.read_bytes(),''
 for n in ('libmcn_sal.so','libext.google.gal.receiver.so'):
  yield 'tsd/lib/mst2-cluster-nav/'+n,z.read(prefix+'custom/mst2-cluster-nav/'+n),''
 for f in (fw/'tsd/lib').rglob('*.so'):
  yield str(f.relative_to(fw)),f.read_bytes(),''
 have={n for n,b,l in items}
 for fn,b,l in t.members(cache/f'support/{platform}_cpubspfs_20_default.tar.gz'):
  n=fn.lstrip('/')
  if n not in have and n.split('/')[-1] in 'libcrypto.so.2 libssl.so.2 libmmappriofix.so.1 gawk awk chmod grep cmp touch'.split(): yield n,b,l
 for n,b,l in items:
  if n.startswith(('tsd/var/','tsd/lib/','tsd/etc/system/')):continue
  yield n,b,l
def prepare(raw,items,*a,**kw):return prep(raw,mod(items),*a,**kw,ipc_command=cmd)
t.prepare=prepare
host_tools.session_expired=lambda folder,start:(folder/'stop').exists() or time.monotonic()-start>900
t.probe(v,True,result=out,profile_name='desktop')
