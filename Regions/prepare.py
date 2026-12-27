"""Rebuild regional inputs into an empty scratch directory. Run offline."""
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.home()/'Applications/MIBLab PQ.app/Contents/Resources/Backend'))
from formats import ifs
import importlib.util
spec = importlib.util.spec_from_file_location('plus', here.parent/'PLUS/build.py')
plus = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plus)

def require_digest(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'Unexpected input, expected SHA256 {expected}')
    return data

def save(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as f:
        f.write(data)

if any(Path.cwd().iterdir()):
    sys.exit('Start in an empty working directory.')
downloads = Path(sys.argv[1]).resolve()
inputs = json.loads((here/'inputs.json').read_text())
for region in ['EU', 'RoA', 'CN']:
    archive, = downloads.glob(f'MST2_{region}_VW_PQ_P04*T*.7z')
    names = [Path(n).name for n in inputs if n.startswith(region+'/')]
    subprocess.run(['7zz','e','-r',str(archive),'-o'+region,'-aos',*names],check=True)

paths = {line.split()[0][1:] for line in (here.parent/'SD/custom/mst2-cluster-nav/firmware.list').read_text().splitlines()[1:]}
paths.update(['tsd/etc/system/cpu.conf', 'tsd/hmi/runHMI.sh'])
paths.update('tsd/hmi/'+p for p in [
    'HMI/config/bundles.properties','HMI/res/configurationmanager.res','Resources/skin0/imageidmap.res',
    'Resources/skin1/images.mcf','Resources/skin1/images.res',
    'Resources/skin1/view/skinanim.res','Resources/skin1/viewhandler.zip'])
for filename, digest in inputs.items():
    require_digest(Path(filename).read_bytes(),digest)
    region, name = filename.split('/')
    key = region + ('-plus' if name.startswith('cpuplus_') else '-nav')
    dest = Path(key)/'stock'
    with tarfile.open(filename) as tf:
        for entry in tf:
            if not entry.isfile():
                continue
            path = entry.name.lstrip('/').replace('tsd/tmp/hmi/', 'tsd/hmi/')
            if path.endswith(('.hmi.ifs','/system.ifs')):
                for n, data, _ in ifs(tf.extractfile(entry).read()):
                    if n.lstrip('/') in ('tsd/hmi/ifs/MIBHMI.jxe','tsd/lib/common/libtsd.common.so'):
                        save(dest/n.lstrip('/'), data)
            elif path in paths:
                save(dest/path, tf.extractfile(entry).read())

for name, (source, old, patch, new) in json.loads((here/'delta.json').read_text()).items():
    original = require_digest(Path(source).read_bytes(),old)
    delta = require_digest((here/(name+'.bz2')).read_bytes(),patch)
    save(Path(name),require_digest(plus.apply_delta(original, delta),new))
for profile in here.glob('*/PQDots/profile1'):
    shutil.copyfile(profile,profile.relative_to(here))
subprocess.run([sys.executable,str(here/'build.py')],check=True)
