"""Exercise the generated recovery shell with local files and simulated mounts only."""
from pathlib import Path
import tempfile, subprocess, zipfile, shutil, sys

joint = '--joint' in sys.argv
z = zipfile.ZipFile('joint.zip' if joint else 'preview.zip')
common = z.read('custom/greenmenu/scripts/mcn_common.sh').decode()
keys = ['EU-nav','CN-nav','EU-plus','RoA-plus']
if joint: keys += ['US-nav','US-nav-alt','US-plus']
for key in keys:
    prefix = {'US-nav':'','US-nav-alt':'','US-plus':'PQPlus/'}.get(key,f'PQRegions/{key}/')
    pkg = prefix + 'custom/mst2-cluster-nav/'
    block = z.read(pkg+'runHMI.block').decode()
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        source = Path(key)/'stock/tsd/hmi'
        (home/'bundle').write_bytes(z.read(pkg+'bundles.block'))
        original = (source/'HMI/config/bundles.properties').read_bytes()
        (home/'stock').write_bytes(original)
        code = common + '\nprofile_key='+key+'''
BUNDLES=stock
mcn_bundles_with_block bundle > changed || exit 1
mcn_bundles_remove changed > clean || exit 2
cmp stock clean || exit 3
'''
        guard = block[block.index('mcn_unregister()'):block.index('mcn_unpreload()')]
        code += guard.replace('/dev/shmem/mst2-cluster-nav-regcheck','regcheck')
        code += '''
MCN_REG=changed
mcn_unregister || exit 4
cmp stock changed || exit 5
'''
        subprocess.run(['/bin/ksh','-c',code],cwd=home,check=True)
        print(key,'bundle registration and emergency removal passed')
        if key=='CN-nav':
            assert 'pq0478-dots-restore' not in block
            continue
        dots = prefix+'PQDots/'
        files = []
        for line in z.read(dots+('profile2' if key=='US-nav-alt' else 'profile1')).decode().splitlines()[1:]:
            n,_,asset,_ = line.split()
            rel = ('HMI/res/' if n=='configurationmanager.res' else 'Resources/skin1/') + n
            target = home/rel
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(source/rel,str(target)+'.pq0478before')
            target.write_bytes(z.read(dots+asset))
            files.append(rel)
        (home/'ifs').mkdir()
        shutil.copyfile(source/'ifs/MIBHMI.jxe',home/'ifs/MIBHMI.jxe')
        (home/'Resources/.pq0478dots').mkdir()
        part = block[block.index('      R=/tsd/hmi/Resources'):block.index('      exit 0\n    ); then',block.index('      R=/tsd/hmi/Resources'))]
        part = part.replace('/tsd/hmi','.')
        if '--gzip' in sys.argv:
            part = part.replace('fast=yes','fast=')
        for mode in ('ro','rw'):
            part = part.replace('/bin/mount -t qnx6 -o remount,'+mode+' /dev/hd0t177 /','true')
        assert '/bin/mount' not in part and '/tsd/' not in part
        env = 'VERSION=H29.319.'+('76' if key=='RoA-plus' else '93')+'\n'
        last = home/files[-1]
        backup = Path(str(last)+'.pq0478before')
        suspect = next(Path(str(home/f)+'.pq0478before') for f in files if 'viewhandler' in f)
        old = suspect.read_bytes()
        suspect.write_bytes(b'bad')
        assert subprocess.run(['/bin/ksh','-c',env+part],cwd=home).returncode != 0
        assert (home/files[0]).read_bytes()==z.read(dots+'images.mcf')
        suspect.write_bytes(old)
        subprocess.run(['/bin/ksh','-c',env+part],cwd=home,check=True)
        assert all((home/f).read_bytes()==(source/f).read_bytes() for f in files)
        assert not backup.exists()
        print(key,'corrupt backup blocked and emergency restoration exact')
