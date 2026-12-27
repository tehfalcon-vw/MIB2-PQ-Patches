"""Check complete, ordered guest evidence. Refuse partial test runs."""
import sys,json,hashlib
from pathlib import Path
def check(value,message):
    if not value: raise ValueError(message)
run=Path(sys.argv[1])
for key in ('EU-nav','EU-plus','CN-nav'):
    folder=Path(key)/'fixture'
    manifest=json.loads((folder/'LAB-ONLY.json').read_text())
    for filename,digest in manifest['files'].items():
        check(hashlib.sha256((folder/filename).read_bytes()).hexdigest()==digest,filename)
    check('Denied both network probes' in (run/(key+'.log')).read_text(),key+' isolation')
    lines=(run/key/'console.txt').read_text(errors='replace').splitlines()
    steps=['WB-BLOCKED-'+n for n in 'disabled installing off-sal emergency owner config gal sal'.split()]
    steps+=['SELECTED-/tsd/var/wireless-aa/releases/'+manifest['release']+'/cpu.conf','WB-SELECT-OK']
    for config in ['LOADER','PRELOAD']:
        steps+=['WB-'+config+'-TEST','WB-ARM-PROBE','WB-LOADED-GAL','WB-PQ-RECEIVER']
        if config=='PRELOAD':steps+=['WB-MCN-ACTIVE']
        steps+=['WB-GUARD-COPY-OK','WB-BUFFERED-TRANSPORT-OK','WB-GUARD-ERROR-PATH-OK']
    steps+=['WB-WRAPPER-OK','WB-RECOVERY-OK','WB-DONE','TEST-EXIT-0','LABFS-CLOSED','HMI-END']
    observed=[s for s in lines if s.startswith(('WB-','SELECTED-','TEST-EXIT-','LABFS-CLOSED','HMI-END'))]
    check(steps==observed,(key,observed))
    print(key,'PASS 8 stops, config, GAL, guard, simulated transport, SAL wrapper and recovery selection')
