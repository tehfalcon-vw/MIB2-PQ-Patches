"""Verify the single-menu release and exercise its exact ksh selection code."""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
from optional import ESD, MAIN, MENU, PAYLOAD, PROFILES, assemble, read_rc6, trailer
from build import JAR

def check(source, release):
    base = read_rc6(source)
    expected = assemble(base)
    with zipfile.ZipFile(release) as z:
        assert sorted(z.namelist()) == sorted(expected)
        for n,b in expected.items():
            assert z.read(n)==b,n
    assert {n for n in base if expected[n]!=base[n]} == {MAIN, ESD, MENU+'scripts/pq_record.sh', MENU+'scripts/pq_dots.sh'}
    assert {n.split('/')[1] for n in expected if n.startswith('PQCamera/')} == set(PROFILES)
    assert expected[ESD].count(b'pq_camera.sh')==expected[ESD].count(b'pq_install.sh')==1
    assert b'install camera' in expected[MENU+'scripts/pq_camera.sh']
    assert b'install camera' not in expected[MENU+'scripts/pq_install.sh']
    main=expected[MAIN].decode()
    subprocess.run(['/bin/ksh','-n'], input=main,text=True,check=True)
    select=main[main.index('# Select the camera payload'):main.index('if [ "$action" != restore ] && { [ -z "$wid" ]')]
    dots=expected[MENU+'scripts/pq_dots.sh'].decode()
    subprocess.run(['/bin/ksh','-n'], input=dots,text=True,check=True)
    guard=dots[dots.index('case "$profile_key" in'):dots.index('pack=$payload/PQDots')]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for profile in [*PROFILES,'CN-nav','RoA-plus','unknown']:
            path='PQCamera/'+profile+'/'
            target=root/path/'cluster'
            target.mkdir(parents=True)
            owner=root/'pq-owner'
            code='''pq_abort() { exit 15; }
progress() { :; }
action=$1
CARD=$3
MCN=$3
profile_key=$4
train=$5
expected_train=$6
wid=$7
PQ_MANIFEST=stock
''' + select + '''
echo "$camera $PQ_MANIFEST $PQ_BLOCK $ws $wpins"
'''
            train=PROFILES.get(profile,('','other'))[1]
            def run(action, option='', reported=train, refusal=False):
                result=subprocess.run(['/bin/ksh','-c',code,'test',action,option,tmp,profile,reported,train,
                                       'wireless' if profile.startswith('EU') else ''],capture_output=True,text=True)
                assert result.returncode==(15 if refusal else 0),(profile,action,result)
                return result.stdout.strip()
            def dots_pin():
                snippet='MCN=$1; profile_key=$2; PQ_BLOCK=standard\n'+guard+'echo "$PQ_BLOCK"'
                return subprocess.check_output(['/bin/ksh','-c',snippet,'test',tmp,profile],text=True).strip()
            owner.write_text('stock\n')
            assert dots_pin()=='standard'

            assert run('install')==run('diagnose')==run('restore')=='no stock'
            run('install','incorrect',refusal=True)
            run('install','camera','unknown',True)
            if profile not in PROFILES:
                run('install','camera',refusal=True)
                continue
            src=path+'cluster/'
            pin=trailer(expected[src+'MANIFEST']).decode()
            block=trailer(expected[src+'runHMI.block']).decode()
            value=run('install','camera')
            assert value.startswith('yes '+pin+' '+block)
            if profile.startswith('EU'):
                assert 'pq.owner:'+trailer(expected[path+'WirelessBridge/pq.owner']).decode() in value
            owner.write_text(pin+'\n')
            assert dots_pin()==block
            assert run('diagnose')==run('restore',reported='unknown')==value
            assert run('install')=='no stock'
            target.rmdir()
            run('install','camera',refusal=True)
            target.symlink_to(root)
            run('restore',refusal=True)
    print('PASS menu, camera gates, automatic recovery selection, missing and linked payload refusal')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    check(*map(Path,sys.argv[1:]))
