"""Exercise the camera-specific registration changes on stock files in a QNX6 scratch directory."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from build import JAR, MENU, PAYLOAD, RC, trailer
from regional import PROFILES, candidate, read_rc6
from regional_bench import ARCHIVES
import transaction

TEST = r'''set -e
cd /mnt/persist
for key in @PROFILES@; do
 (
  mkdir "$key"
  cd "$key"
  src=/profiles/$key
  . "$src/common"
  MCN_TMP=.
  HMI_SH=./hmi
  BUNDLES=./bundles
  SRC=$src/payload
  profile_key=$key
  PQ_BLOCK=$(cat "$src/pin")
  mcn_verify_card "$SRC"
  cp "$src/hmi" hmi
  cp "$src/bundles" bundles
  mcn_rewrite "$HMI_SH" mcn_strip_block mcn_hmi_with_block "$SRC/runHMI.block"
  mcn_dots_ready
  mcn_rewrite "$BUNDLES" mcn_bundles_remove mcn_bundles_with_block "$SRC/bundles.block"
  grep -q '^Bundle.Activator.58 = mst2.clusternav.CameraActivator$' bundles
  . "$src/restore"
  mkdir backup lock
  BACK=./backup
  lock=./lock
  cp "$src/hmi" backup/runHMI.sh
  cp "$src/bundles" backup/bundles.properties
  cp hmi patched
  phase=inspect
  echo '# later edit' >> hmi
  if original hmi runHMI.sh mcn_strip_block; then exit 20; fi
  cp patched hmi
  original hmi runHMI.sh mcn_strip_block
  original bundles bundles.properties mcn_bundles_remove
  phase=restore
  original hmi runHMI.sh mcn_strip_block
  original bundles bundles.properties mcn_bundles_remove
  cmp hmi "$src/hmi"
  cmp bundles "$src/bundles"
  MCN=.
  touch enabled
  cp "$SRC/mst2-cluster-nav.jar" .
  MCN_UNLOAD=
  . "$src/guard"
  [ -z "$MCN_UNLOAD" ]
  echo damaged >> mst2-cluster-nav.jar
  . "$src/guard"
  [ -n "$MCN_UNLOAD" ]
  echo TEST-ROUNDTRIP-$key
 )
done
sync
'''

class Profiles:
    def __init__(self, resources, combined, downloads):
        self.resources, self.combined, self.downloads = resources, combined, downloads

    def fixtures(self):
        from miblab import members
        base = read_rc6(self.combined)
        pins = json.loads((RC.parent/'inputs.json').read_text())
        for key,(prefix,train) in PROFILES.items():
            files = candidate(base,key)
            name = 'profiles/'+key+'/'
            main = files[MENU+'scripts/pq_main.sh']
            yield name+'restore',main[main.index(b'original() {'):main.index(b'originals() {')],''
            yield name+'common',files[MENU+'scripts/mcn_common.sh'],''
            block = files[prefix+PAYLOAD+'runHMI.block']
            start = block.index(b'if [ -z "$MCN_UNLOAD" ] && [ -e "$MCN/enabled" ]; then\n  camera_pin')
            yield name+'guard',block[start:block.index(b'if [ -n "$MCN_UNLOAD" ]; then',start)],''
            yield name+'pin',trailer(block)+b'\n',''
            for n,b in files.items():
                if n.startswith(prefix+PAYLOAD):
                    yield name+'payload/'+n[len(prefix+PAYLOAD):],b,''
            region,variant = key.split('-')
            platform = 'cpuplus' if variant=='plus' else 'cpu'
            if region=='US':
                archive = next((self.resources/'Firmware').glob(train+'*.7z'))
                stem = archive.stem+'/'
                from technisat import HASHES
                expected = HASHES[variant][-1]
            else:
                archive_name,_,stem = ARCHIVES[region]
                archive=self.downloads/archive_name
                expected, = [v for n,v in pins.items() if n.startswith(region+'/'+platform+'_hmipq')]
            cmd=['7zz','x','-so',archive,stem+platform+'/hmipq*/20/default/*.tar.gz']
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                hmi=Path(tmp)/'hmi.tar.gz'
                data=subprocess.check_output(cmd)
                if hashlib.sha256(data).hexdigest()!=expected: raise ValueError(key)
                hmi.write_bytes(data)
                for n,b,_ in members(hmi):
                    if n=='/tsd/tmp/hmi/runHMI.sh': yield name+'hmi',b,''
                    if n=='/tsd/tmp/hmi/HMI/config/bundles.properties': yield name+'bundles',b,''

    def test(self, _):
        return TEST.replace('@PROFILES@', ' '.join(PROFILES)).encode()

    def verify(self, log):
        for marker in ['TEST-EXIT-0','LABFS-CLOSED',*('TEST-ROUNDTRIP-'+k for k in PROFILES)]:
            if marker not in log: raise RuntimeError('Missing '+marker)
        print('PASS four camera registration and restore checks')

if __name__=='__main__':
    source,resources,combined,toolbox,downloads = [Path(n).resolve() for n in sys.argv[1:]]
    transaction.main(source,resources,combined,toolbox,Profiles(resources,combined,downloads))
