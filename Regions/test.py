"""Offline ZIP integrity and selector tests. No radio binary loading."""
from pathlib import Path
import hashlib, json, struct, subprocess, tempfile, zipfile, zlib

here = Path(__file__).resolve().parent
import sys
joint='--joint' in sys.argv
z = zipfile.ZipFile('joint.zip' if joint else 'preview.zip')
pins = json.loads((here/('combined/release-pins.json' if joint else 'pins.json')).read_text())
assert sorted(z.namelist()) == sorted(pins)
for n, digest in pins.items():
    assert hashlib.sha256(z.read(n)).hexdigest() == digest, n

def crc(n):
    item = z.getinfo(n)
    return struct.pack('<II', item.CRC, item.file_size).hex()

def script(n):
    return z.read('custom/greenmenu/scripts/'+n+'.sh').decode()

shell = script('mcn_common') + '\n' + script('pq_report').replace(
    '/tsd/var/persistence/.persistence.vault','/dev/null')
ids = {}
for key in ('US-nav','US-plus','EU-nav','EU-plus','CN-nav','RoA-plus'):
    prefix = {'US-nav':'','US-plus':'PQPlus/'}.get(key, f'PQRegions/{key}/')
    root = prefix + 'custom/mst2-cluster-nav/'
    for row in z.read(root+'MANIFEST').decode().splitlines()[1:]:
        name, digest = row.split()
        assert crc(root+name) == digest
    fw = z.read(root+'firmware.list').decode().splitlines()[1:]
    ids[key] = dict(r.split() for r in fw[:6])
    guard = z.read(root+'runHMI.block').decode()
    assert crc(root+'MANIFEST') in shell and crc(root+'runHMI.block') in shell
    if key == 'CN-nav':
        assert len(fw) == 16 and 'pq0478before' not in guard
        assert not any(n.startswith(prefix+'PQDots/') for n in pins)
        continue
    assert len(fw)==10 and fw[-1].split()[1] in guard
    for i in range(1,3 if key=='US-nav' else 2):
        profile = prefix+f'PQDots/profile{i}'
        assert crc(profile) in shell
        for row in z.read(profile).decode().splitlines()[1:]:
            name, original, asset, installed = row.split()
            assert original in guard and installed in guard
            assert installed == crc(prefix+'PQDots/'+asset)

shell += '\nmcn_hmi_version() { echo H29.319.93; }\n'
with tempfile.TemporaryDirectory() as tmp:
    card = Path(tmp)
    (card/'PQPlus').mkdir()
    (card/'PQPlus/PLUS-EXPERIMENTAL').touch()
    count = 0
    def check(values, expected, train='unknown'):
        global count
        cases = ''.join(f'{path}) echo {value} ;;\n' for path,value in values.items())
        code = shell + '\npq_id() { case "$1" in\n'+cases+'esac\n}\n'
        code += 'pq_detect >/dev/null\ntrain='+train+'\n'
        code += 'if pq_select "$1" >/dev/null; then echo "$profile_key"; else echo blocked; fi\n'
        if joint and list(values.values()).count('unavailable')==1:
            index=list(values.values()).index('unavailable')
            component=['common','connectivity','SAL','CarPlay-AirPlay','CarPlay-support','AA-receiver'][index]
            code+='[ "$differences" = " '+component+'" ] && [ "$ties" = 1 ] || exit 11\n'
        result = subprocess.check_output(['/bin/ksh','-c',code,'test',tmp],text=True).strip()
        assert result == expected,(values,expected,result)
        count += 1

    for key, files in ids.items():
        check(files,key)
        region = key.split('-')[0]
        check(files,key,f'MST2_{region}_VW_PQ_P0'+('475T' if region=='RoA' else '478T'))
        check(files,'blocked','MST2_US_VW_PQ_P0477T')
        for path in files:
            check({**files,path:'unavailable'},'blocked')
            for other in ids.values():
                if other != files:
                    check({**files,path:other[path]},'blocked')
    (card/'PQRegions').symlink_to(card/'PQPlus')
    check(ids['EU-nav'],'blocked')
print(f'PASS {count} selector cases and {len(pins)} archive files')
