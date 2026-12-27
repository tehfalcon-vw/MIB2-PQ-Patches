"""Local compatibility build only. No device or remote operations."""
from pathlib import Path as P
import os, hashlib, json, shutil, subprocess, sys, zipfile
from elftools.elf.elffile import ELFFile
import io
if not __debug__: raise RuntimeError("Lab checks require assertions")
root=P.cwd().parent
repo=P(os.environ['R'])/'Regions'
fork=P('binding').resolve()
origin=root/'wireless'
def check(ok,what):
    if not ok: raise ValueError(what)
def sha(b):return hashlib.sha256(b).hexdigest()
rev='8fd6e41cac36e3b1757bd70cc677c391169a5399'
check(subprocess.check_output(['git','-C',origin,'rev-parse','HEAD']).decode().strip()==rev,'revision')
check(not subprocess.check_output(['git','-C',origin,'status','--porcelain']),'source changes')
for part in ['native','profiles','installer']:
    shutil.copytree(origin/part,fork/part)
sys.path.insert(0,str(fork))
from installer import firmware,build,configuration
from installer.elf import Image
from installer.paths import REMOTE
z=zipfile.ZipFile(root/'preview.zip')
pins=json.loads((repo/'pins.json').read_text())
check(all(sha(z.read(n))==v for n,v in pins.items()),'preview')
import plus
plus.generate(fork/'profiles',firmware.INPUTS)
keys={'EU-plus':('p0478t-eu-cpuplus','5f1f702da404fab028213a0fbf701e8a376da226002bb4ed2b952f51b1fdc196','04780000000000e2'),
      'EU-nav':('p0478t-eu-cpu','b4fae78e25ebe8db87e972cfb9be1103df822f4441f2f5ff8e97a5fa5ca3a92c','04780000000000e1'),
      'CN-nav':('p0478t-cpu','391689b4ac05912b0c7530fc8a202cf743c52c4525bdf4fef54e0d63bc5ac41c','04780000000000c1')}
for key,(profile,stockhash,release) in keys.items():
    base=P(key).resolve()
    os.environ['WAA_WORKDIR']=str(base)
    inp=base/'inputs'
    shutil.copytree(root/'wb'/key/'inputs',inp)
    for n,h in json.loads(P('inputs.json').read_text())[key].items():
        check(sha((inp/n).read_bytes())==h, key+' mismatched input '+n)
    pkg='PQRegions/'+key+'/custom/mst2-cluster-nav/'
    gal=inp/firmware.INPUTS['gal']
    stock=gal.read_bytes()
    pq=z.read(pkg+P(REMOTE['gal']).name)
    check(sha(stock)==stockhash and sha(pq)==pins[pkg+P(REMOTE['gal']).name], 'wrong GAL')
    def reader(b):
        image=Image(b,'ET_DYN')
        name='_ZN15GalReaderThread3runEv'
        addr=image.function(name)
        elf=ELFFile(io.BytesIO(b))
        length,=[s['st_size'] for s in elf.get_section_by_name('.dynsym').get_symbol_by_name(name)]
        check(length==1024,'reader size')
        return (addr,image.read(addr,length,flags=1),image.got('memcpy'))
    check(reader(stock)==reader(pq),'GAL reader changed')
    path=fork/'profiles'/(profile+'.json')
    spec=json.loads(path.read_text())
    check(firmware.select(*[(inp/firmware.INPUTS[n]).read_bytes() for n in ('wa','sal')])['id']==profile,'profile')
    # Dedicated, one-input variants for offline validation. Keep the resolver unchanged.
    bindings=[]
    for label,data in [('factory',stock),('pq',pq)]:
        spec['gal_sha256']=[sha(data)]
        spec['id']=profile+'-lab-'+label
        path.write_text(json.dumps(spec,indent=2))
        gal.write_bytes(data)
        bound=firmware.resolve(inp)
        bindings.append({k:v for k,v in bound['gal'].items() if k!='sha256'})
    check(bindings[0]==bindings[1],'GAL interfaces differ')
    print(key,'full reader, PLT, GOT and ABI checks passed')
    cpu=inp/'config/cpu.conf'
    original=cpu.read_bytes()
    check(original==(root/key/'stock/tsd/etc/system/cpu.conf').read_bytes(),'cpu.conf')
    (base/'preload.list').write_bytes(z.read(pkg+'preload.list'))
    common=z.read('custom/greenmenu/scripts/mcn_common.sh').decode()
    conf=subprocess.check_output(['/bin/ksh','-c',common+'\nMCN=.; CPU_CONF=inputs/config/cpu.conf; mcn_conf_with_preload preload.list'],cwd=base)
    check(conf.count(b'/tsd/lib/mst2-cluster-nav')==2,'PQ configuration')
    (base/'pq.conf').write_bytes(conf)
    cpu.write_bytes(conf)
    manifest=build.build_package(base/'package',release)
    alt=(base/'package/cpu.conf').read_bytes()
    check(alt==configuration.cpu(conf,release),'service routing')
    for n in ['startup','pf.conf','pf_wlan.conf']:
        before=(inp/'config'/n).read_bytes()
        check(configuration.undo(n,(base/'package'/n).read_bytes(),before)==before,'rollback '+n)
    for n,h in manifest['files'].items():
        check(sha((base/'package'/n).read_bytes())==h,n)
    print(key,'OK',release)
