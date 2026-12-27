"""Replay wireless ARM probes against files extracted from the joint installer."""
from pathlib import Path
import hashlib, json, shutil, subprocess, zipfile
here=Path(__file__).resolve().parent
out=Path('joint-runtime')
out.mkdir()
for name in ['batch','go','verify.py','seed','probe.py']:
    script=(here.parent/'wireless_lab'/name).read_text()
    (out/name).write_text(script.replace("'preview.zip'","'joint.zip'"))
with zipfile.ZipFile('joint.zip') as card:
    for key,pin in json.loads((here/'fixtures.json').read_text()).items():
        src=Path('wb-replay')/key
        target=out/key/'fixture'
        target.mkdir(parents=True)
        raw=(src/'fixture/LAB-ONLY.json').read_bytes()
        assert hashlib.sha256(raw).hexdigest()==pin
        (target/'LAB-ONLY.json').write_bytes(raw)
        for name,expected in json.loads(raw)['files'].items():
            b=card.read('PQRegions/'+key+'/WirelessBridge/'+name)
            assert hashlib.sha256(b).hexdigest()==expected
            (target/name).write_bytes(b)
        assert (src/'selection').read_bytes() in (target/'startup').read_bytes()
        for n in ['selection','probe']:shutil.copy2(src/n,target.parent/n)
subprocess.run(['bash','batch','evidence'],cwd=out,check=True)
