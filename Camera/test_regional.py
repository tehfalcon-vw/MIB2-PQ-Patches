"""Offline checks against the release archive. No target binaries are launched."""
import io
from pathlib import Path
import subprocess
import sys
import zipfile

from build import JAR, MENU, PAYLOAD, trailer
from regional import PROFILES, candidate, gate, read_rc6, export, fingerprint, TESTED


def run(script, *args):
    return subprocess.run(['/bin/ksh','-c',script,'test',*args],
                          capture_output=True,timeout=5).returncode


def check(source):
    excluded = {'CN-nav': 'MST2_CN_VW_PQ_P0478T', 'RoA-plus': 'MST2_RoA_VW_PQ_P0475T'}
    assert set(PROFILES) == {'US-nav', 'US-plus', 'EU-nav', 'EU-plus'}
    assert TESTED.keys() <= PROFILES.keys()
    for key in excluded:
        for mode in (False, True):
            try:
                export(source, key, None, installer=mode)
            except ValueError as err:
                assert 'Unsupported camera profile' in str(err)
            else:
                raise AssertionError(key)
    base = read_rc6(source)
    for profile, (prefix, train) in PROFILES.items():
        card = candidate(base, profile)
        path = prefix + PAYLOAD
        main = card[MENU+'scripts/pq_main.sh']
        common = card[MENU+'scripts/mcn_common.sh']
        assert set(card) == set(base)
        changes = {n for n in base if base[n] != card[n]}
        owner = prefix+'WirelessBridge/pq.owner'
        if owner in base:
            assert card[owner]==trailer(card[path+'MANIFEST'])+b'\n'
            assert main.count(b'pq.owner:'+trailer(card[owner]))==1
            assert b'pq.owner:'+trailer(base[owner]) not in main
            changes.remove(owner)
        assert changes == {path+n for n in [JAR,'MANIFEST','runHMI.block','bundles.block']} | {
            MENU+n for n in ['scripts/mcn_common.sh','scripts/pq_main.sh','mst2-cluster-nav.esd']}
        manifest = card[path+'MANIFEST']
        block = card[path+'runHMI.block']
        section = common.split(b'    '+profile.encode()+b')\n')[-1].split(b';;')[0]
        assert b'PQ_BLOCK='+trailer(block) in section
        assert b'PQ_MANIFEST='+trailer(manifest) in section
        assert b'expected_train='+train.encode() in section
        assert trailer(card[path+JAR]) in block
        assert b'CameraActivator' in block and b'CameraActivator' in card[path+'bundles.block']
        for n in [JAR,'runHMI.block','bundles.block']:
            assert trailer(card[path+n]) in manifest and trailer(base[path+n]) not in manifest
        with zipfile.ZipFile(io.BytesIO(card[path+JAR])) as jar, zipfile.ZipFile(io.BytesIO(base[path+JAR])) as old:
            assert all(jar.read(n)==old.read(n) for n in old.namelist())
            assert b'CAM-AFTERMARKET' in jar.read('mst2/clusternav/CameraActivator.class')
        for action in ['install','restore']:
            assert run(main.split(b'scripts=/tsd/etc/persistence/esd/scripts')[0],action)==1
        assert main.count(gate(profile))==1
        probe='pq_abort(){ exit 7; }; progress(){ :; }; profile_key=$1; train=$2; action=install\n'+gate(profile).decode()
        for key in [*PROFILES,*excluded,'unknown']:
            for reported in {t for _,t in PROFILES.values()} | set(excluded.values()) | {'unknown'}:
                assert run(probe,key,reported)==(0 if (key,reported)==(profile,train) else 7)
        install = candidate(base, profile, installer=True)
        menu = MENU+'mst2-cluster-nav.esd'
        worker = MENU+'scripts/pq_main.sh'
        assert {n for n in card if card[n]!=install[n]}=={menu,worker}
        assert install[worker].count(gate(profile))==1
        assert b'Install + mute ParkPilot alerts' in install[menu]
        assert b'Restore' in install[menu] and b'No sensors only' in install[menu]
        if owner in base:
            wireless = prefix+'WirelessBridge/'
            assert install[wireless+'pq.expected']==base[wireless+'pq.expected']
            assert b'pq.owner' in install[wireless+'select.sh']
        if profile in TESTED:
            assert fingerprint(install)==TESTED[profile]
            assert fingerprint(card)!=TESTED[profile]
        else:
            try:
                export(source,profile,None,installer=True)
            except ValueError as err:
                assert 'No qualified' in str(err)
            else:
                raise AssertionError(profile)
        print('PASS',profile,flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    check(Path(sys.argv[1]))
