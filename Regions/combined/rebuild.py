"""Rebuild the rc.6 ZIP offline from local archives and checked-in deltas."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import zipfile

import build

here = build.here
regions = here.parent
spec = importlib.util.spec_from_file_location('plus', regions.parent/'PLUS/build.py')
plus = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plus)


def verified(data, sha, name):
    build.require(build.digest(data) == sha, 'Unexpected bytes for ' + str(name))
    return data


def prepare_wireless(archives):
    from technisat import decode, ifs
    expected = json.loads((regions/'wireless_lab/inputs.json').read_text())
    deltas = json.loads((here/'delta.json').read_text())
    src = Path('wb')
    for key, hashes in expected.items():
        region, variant = key.split('-')
        platform = 'cpuplus' if variant == 'plus' else 'cpu'
        boot = ('mibstd2plus' if variant == 'plus' else 'mibstd2') + '_cpu.boot'
        names = [platform+'_'+part+'_sec_20_default.tar.gz' for part in ('networkmgr','wirelessadapter')]
        archive, = archives.glob(f'MST2_{region}_VW_PQ_P04*T*.7z')
        subprocess.run(['7zz','e','-r',str(archive),'-o'+region,'-aos',boot,*names],check=True)
        files = {}
        native = Path(key)/'stock/tsd'
        files['runtime/gal.so'] = (native/'lib/sal/gal/libext.google.gal.receiver.so').read_bytes()
        files['firmware/sal/tsd.mibstd2.sal.main'] = (native/'bin/sal/tsd.mibstd2.sal.main').read_bytes()
        files['config/cpu.conf'] = (native/'etc/system/cpu.conf').read_bytes()
        for n,data,_ in ifs(bytes(504)+decode(Path(region,boot).read_bytes())):
            if n == '/lib/libc.so.3':
                files['runtime/libc.so.3'] = data
        config, = Path(region).glob(platform+'_config_*.tar.gz')
        for package in [config,*(Path(region,n) for n in names)]:
            with tarfile.open(package) as tf:
                for item in tf:
                    if item.name in ('tsd/bin/system/startup','tsd/etc/networking/pf.conf',
                                     'tsd/etc/networking/pf_wlan.conf','tsd/bin/wirelessadapter/tsd.mibstd2.system.wirelessadapter.main'):
                        name = Path(item.name).name
                        dest = ('firmware/wirelessadapter/' if name.endswith('.main') else 'config/')+name
                        build.require(item.isfile() and dest not in files, item.name)
                        files[dest] = tf.extractfile(item).read()
        for name, sha in hashes.items():
            out = src/key/'inputs'/name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(verified(files[name], sha, name))
        pkg = Path('wb-replay')/key/'fixture'
        pkg.mkdir(parents=True)
        delta = here/'delta'/key
        for n in ('LAB-ONLY.json','pq.owner','run.sh','select.sh'):
            shutil.copyfile(delta/n,pkg/n)
        for name,(original,sha) in deltas.items():
            profile, filename = name.split('/')
            if key == profile:
                patch = verified((delta/(filename+'.bz2')).read_bytes(),sha,name)
                (pkg/filename).write_bytes(plus.apply_delta(files[original],patch))
        with zipfile.ZipFile('preview.zip') as base:
            prefix = 'PQRegions/'+key+'/custom/mst2-cluster-nav/'
            for dest,name in [('pq.gal','libext.google.gal.receiver.so'),('pq.sal','libmcn_sal.so')]:
                (pkg/dest).write_bytes(base.read(prefix+name))


if __name__ == '__main__':
    if len(sys.argv) != 2 or any(Path.cwd().iterdir()):
        sys.exit('Run from an empty working directory with the path to your firmware archives.')
    archives = Path(sys.argv[1]).resolve()
    sys.path.insert(0,str(Path.home()/'Applications/MIBLab PQ.app/Contents/Resources/Backend'))
    subprocess.run([sys.executable,'-B',regions/'prepare.py',archives],check=True)
    prepare_wireless(archives)
    build.build()
