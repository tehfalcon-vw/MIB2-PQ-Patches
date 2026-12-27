"""Check the built ZIP, then exercise the joint transaction in local directories."""
import os, subprocess, tempfile, zipfile
from pathlib import Path as P
import build

main='custom/greenmenu/scripts/pq_main.sh'
with zipfile.ZipFile('joint.zip') as z, zipfile.ZipFile('preview.zip') as base:
    extras,profiles=build.inputs()
    extras.update(build.scripts())
    assert sorted(z.namelist())==sorted(set(base.namelist())|set(extras))
    for n in z.namelist():
        if n==build.MENU:assert z.read(n)==build.menu(base.read(n))
        elif n==main:assert z.read(n)==build.worker(base.read(n).decode(),profiles)
        else:assert z.read(n)==(extras[n] if n in extras else base.read(n))
    print('Verified',len(z.namelist()),'ZIP entries')
    script=z.read(main).decode().split('# WirelessBridge joint transaction.')[1].split('if [ "$action" != restore ]')[0]
    script=script[script.index('wb=/'):]
    common=z.read('custom/greenmenu/scripts/mcn_common.sh').decode()
    digest=common[common.index('mcn_sum()'):].split('\n}')[0]+'\n}\n'
    for key in ['CN-nav','EU-plus','EU-nav']:
        with tempfile.TemporaryDirectory(dir='.') as tmp:
            root=P(tmp).resolve()
            fw=P('wb')/key/'inputs'
            for n in extras:
                if n.startswith('PQRegions/'+key+'/'):z.extract(n,tmp)
            seed=root/'PQRegions'/key/'WirelessBridge'
            for n,src in [('bin/system/startup','config/startup'),('etc/networking/pf.conf','config/pf.conf'),
                          ('etc/networking/pf_wlan.conf','config/pf_wlan.conf'),('etc/system/cpu.conf','config/cpu.conf'),
                          ('bin/wirelessadapter/tsd.mibstd2.system.wirelessadapter.main','firmware/wirelessadapter/tsd.mibstd2.system.wirelessadapter.main')]:
                dst=root/'tsd'/n
                dst.parent.mkdir(exist_ok=True,parents=True)
                dst.write_bytes((fw/src).read_bytes())
            (root/'lib').mkdir()
            (root/'lib/libc.so.3').write_bytes((fw/'runtime/libc.so.3').read_bytes())
            for n in ['libext.google.gal.receiver.so','libmcn_sal.so']:
                (root/n).write_bytes(z.read(f'PQRegions/{key}/custom/mst2-cluster-nav/{n}'))
            test='''set -e
profile_key=$1
payload=$PWD/PQRegions/$1
MCN=$PWD/tsd/var/mst2-cluster-nav
CPU_CONF=$PWD/tsd/etc/system/cpu.conf
BACK=$MCN/backup
SRC=$PWD
GAL=libext.google.gal.receiver.so
PQ_MANIFEST=$(cat "$payload/WirelessBridge/pq.owner")
mkdir -p "$BACK"
backup() { cp "$1" "$PWD/$2"; }
sync() { :; }
pq_abort() { echo "$@"; exit 1; }
'''+digest+script.replace('/tsd/','$PWD/tsd/').replace(' /lib/libc',' $PWD/lib/libc').replace('/dev/shmem/','$PWD/')+'''
wb_inputs
wb_fresh
echo bad >> "$ws/sal.waa"
if wb_inputs; then exit 21; fi
exit 0
'''
            def run(s):
                subprocess.run(['/bin/ksh','-c',s,'test',key],cwd=root,env=dict(os.environ,PWD=str(root)),check=True)
            run(test)
            (seed/'sal.waa').write_bytes(z.read(f'PQRegions/{key}/WirelessBridge/sal.waa'))
            run(test.split('echo bad')[0]+'''
wb_stage
# A partial two-file publication must leave a later edit alone.
wb_paths pf.conf
wb_replace "$ws/pf.conf" "$BACK/pf.conf"
wb_paths pf_wlan.conf
echo later >> "$wp"
if wb_unpublish; then exit 28; fi
grep -q later "$wp"
cp "$BACK/pf_wlan.conf" "$wp"
wb_unpublish
wb_configs original
mv "$MCN/wireless-retired" "$wb"
cp "$ws/pq.expected" "$CPU_CONF"
wb_publish
wb_recover
wb_unpublish
wb_configs original
mv "$MCN/wireless-retired" "$wb"
wb_publish
wb_enable
wb_status
case "$wifi_hint" in *"access point only"*) ;; *) exit 32 ;; esac
expect_status() {
  if wb_status > state-report; then exit 33; fi
  grep -q "$1" state-report || exit 34
  if grep -qE '[a-f0-9]{32}' state-report; then exit 35; fi
}
mv "$wd/wirelessadapter.restore" "$wd/backup"
ln -s "$wd/backup" "$wd/wirelessadapter.restore"
if (wb_recover); then exit 29; fi
[ "$(cat "$wb/mode")" = normal ]
rm "$wd/wirelessadapter.restore"
mv "$wd/backup" "$wd/wirelessadapter.restore"
if (wb_recover); then exit 23; else [ $? = 2 ]; fi
expect_status "Recovery scheduled"
if (wb_recover); then exit 24; fi
echo "restoring:$(cat "$wb/run/restore-token")" > "$wb/mode"
touch "$PWD/wireless-aa.boot"
echo bad > "$wb/run/restore-result"
expect_status "Waiting for Bluetooth"
if (wb_recover); then exit 25; fi
cp "$wb/run/restore-token" "$wb/run/restore-result"
touch "$wb/run/wa.permit"
if (wb_recover); then exit 26; fi
expect_status "Waiting for Bluetooth"
rm "$wb/run/wa.permit"
expect_status "Bluetooth recovery confirmed"
echo useredit >> "$PWD/tsd/etc/networking/pf.conf"
expect_status "Unexpected edit"
if (wb_recover); then exit 27; fi
cp "$ws/pf.conf" "$PWD/tsd/etc/networking/pf.conf"
wb_recover
wb_unpublish
wb_configs original
wb_recover
echo "$profile_key host transaction PASS"
''')
