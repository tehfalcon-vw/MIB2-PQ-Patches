"""Run a regional HMI on a matching US bench board. Does not validate native services."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from regional import PROFILES, PAYLOAD, read_rc6, candidate, replace
from build import trailer

ARCHIVES = {
 'EU': ('MST2_EU_VW_PQ_P0478T_3G0919360JL.7z','729904adeb0fd449a2bbf3398c708f65ab9df120f1a3961207cc8828741aebe4',''),
}
def prepare(root, res, profile, folder, files):
    from miblab import members
    region, variant = profile.split('-')
    prefix, train = PROFILES[profile]
    for name, dest in [('mst2-cluster-nav.jar','payload.jar'),('bundles.block','bundles.block')]:
        (root/dest).write_bytes(files[prefix+PAYLOAD+name])
    if region == 'US':
        return
    name, pin, path = ARCHIVES[region]
    archive = folder/name
    with archive.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=pin:
            raise ValueError('Unexpected firmware archive')
    path += 'cpuplus/' if variant=='plus' else 'cpu/'
    for name, pattern in [('regional-j9.tar.gz','j9'),('regional-hmi.tar.gz','hmipq*')]:
        data = subprocess.check_output(['7zz','x','-so',archive,path+pattern+'/20/default/*.tar.gz'])
        if not data: raise ValueError(pattern)
        (root/name).write_bytes(data)
    pins = {k:v.encode() for k,v in (line.split() for line in
        files[prefix+PAYLOAD+'firmware.list'].decode().splitlines()[1:]) if k.startswith('/tsd/hmi/')}
    from formats import ifs
    def records():
        for n,b,l in members(root/'regional-hmi.tar.gz'):
            if n.endswith('.ifs'):
                yield from ifs(b)
            else:
                yield n,b,l
    actual = {n.replace('/tsd/tmp/','/tsd/',1):trailer(b) for n,b,_ in records()
              if n.replace('/tsd/tmp/','/tsd/',1) in pins}
    if not pins or actual != pins:
        raise ValueError('Regional HMI mismatch')
    backend=res/'Backend/technisat.py'
    anchor='    packed,j9,hmi=packages(v,cache)'
    backend.write_text(replace(backend.read_text(),anchor,anchor+"""
    regional=Path(__file__).resolve().parents[2]
    j9,hmi=regional/'regional-j9.tar.gz',regional/'regional-hmi.tar.gz'"""))

def main(combined, resources, profile, folder):
    if profile not in PROFILES:
        raise ValueError('Unsupported camera profile '+profile)
    coding = os.environ.get('PQ_CAMERA_CODING', '')
    if len(coding) != 50 or len(bytes.fromhex(coding)) != 25:
        raise ValueError('Set PQ_CAMERA_CODING to the local 25-byte long coding in hex')
    source = Path(__file__).resolve().parents[2]/'source'
    sys.path.insert(0,str(source))
    from miblab import check_network
    check_network()
    from bench import stage
    root=Path(tempfile.mkdtemp(prefix='regional-rvc-'))
    print(profile,root,flush=True)
    if 'j9/payload.jar' in (resources/'Backend/technisat.py').read_text():
        res=root/'Resources'
        subprocess.run(['cp','-cR',resources,res],check=True)
    else:
        res=stage(root,source,resources,combined,aftermarket=True)
    prepare(root,res,profile,folder,candidate(read_rc6(combined),profile))
    variant=profile.split('-')[1]
    env=dict(HOME=str(root),PATH='/usr/bin:/bin:/usr/sbin:/sbin',MIBLAB_DESKTOP_WORK=str(root/'work'),MIBLAB_PREBUILT=str(res/'Prebuilt'),MIBLAB_ANGLE=str(res/'Angle'))
    log=root/'run.log'
    check_network()
    p=subprocess.Popen([res/'Runtime/bin/python3','-B','-E','-S','-u','desktop.py','ts-'+variant,'--coding',coding,'--adaptation','0100C00000000100020202008003000101800002800000000001000000000000000000000000000000000000000000000000'],cwd=res/'Backend',env=env,stdout=log.open('w'),stderr=subprocess.STDOUT)
    folder = None

    def send(key):
        tmp = root/'key'
        tmp.write_text(key+'\n')
        os.replace(tmp, folder/'key.txt')

    def console():
        text = (folder/'console.txt').read_text(errors='replace')
        if 'Watchdog triggered' in text or 'CAM-SKIP' in text or 'CAM-INACTIVE' in text:
            raise RuntimeError('Unhealthy guest. See local console.')
        return text

    try:
        for _ in range(600):
            if p.poll() is not None:
                raise RuntimeError(log.read_text()[-600:])
            for line in log.read_text().splitlines():
                if line.startswith('Evidence '):
                    evidence = Path(line[9:]).resolve()
                    if not evidence.is_relative_to(root.resolve()):
                        raise ValueError('Evidence outside disposable profile')
                    folder = evidence
            if folder and (folder/'console.txt').exists():
                text = console()
                ready = 'TS-KEY-READY'
                if ready in text and (folder/'live.ready').exists():
                    break
            time.sleep(1)
        else:
            raise TimeoutError('Guest input not ready')
        time.sleep(12 if os.getenv('PQ_EARLY_EXIT_TEST')=='1' else 30)
        # Exercise repeated reverse with power held. G0 alone
        # leaves the simulated power and provider state active.
        sequence = ['R1','G0','R1','X0','P0','F0']
        for step,key in enumerate(sequence):
            send(key)
            time.sleep(9)
            print(key,flush=True)
            (root/(key+str(step)+'.png')).write_bytes((folder/'live.png').read_bytes())
    finally:
        if p.poll() is None:
            if folder:
                send('quit')
            try:
                p.wait(timeout=70)
            except subprocess.TimeoutExpired:
                p.terminate()
                p.wait(timeout=15)
    text = console()
    print(p.returncode)
    check_logged(text, p.returncode)


def check_logged(text, status):
    events=text.split('TS-KEY-READY')[-1]
    if (status or 'CAM-AFTERMARKET' not in events or events.count('TS-REVERSE-ON')!=2
            or events.count('CAM-REQUEST')!=2 or 'TS-VPS-ACTIVE true' not in events
            or 'TS-VPS-ACTIVE false' not in events or 'CAM-SKIP' in events
            or 'sendPDCFailureEvent: opsvps: event sent' in events
            or events.count('CLOSE_PARKING_POPUP_ACKNOWLEDGED in state StatePopupOff')!=2):
        raise RuntimeError('Inspect regional camera sequence')
    print('PASS HMI')

if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),sys.argv[3],Path(sys.argv[4]))
