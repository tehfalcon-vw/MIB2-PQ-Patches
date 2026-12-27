"""Build lab-only boot fixture. No installation, transfer or radio writes."""
from pathlib import Path as P
import json,hashlib,zipfile,struct,zlib,shutil
from installer import configuration
from installer.paths import json_bytes
z=zipfile.ZipFile('../preview.zip')
for k in ('EU-nav','CN-nav','EU-plus'):
    src=P(k)/'package'
    out=P(k)/'fixture'
    if out.exists():raise FileExistsError(out)
    shutil.copytree(src,out)
    man=json.loads((src/'manifest.json').read_text())
    release=man['release']
    for n,h in man['files'].items():
        if hashlib.sha256((out/n).read_bytes()).hexdigest()!=h:raise ValueError(n)
    pkg='PQRegions/'+k+'/custom/mst2-cluster-nav/'
    manifest=z.read(pkg+'MANIFEST')
    (out/'pq.owner').write_text(struct.pack('<II',zlib.crc32(manifest),len(manifest)).hex()+'\n')
    (out/'pq.expected').write_bytes((P(k)/'pq.conf').read_bytes())
    for n,f in [('pq.gal','libext.google.gal.receiver.so'),('pq.sal','libmcn_sal.so')]:
        (out/n).write_bytes(z.read(pkg+f))
    # Keep the release's stock recovery config independent of the PQ libraries.
    factory=(P('../wb')/k/'inputs/config/cpu.conf').read_bytes()
    (out/'recovery.conf').write_bytes(configuration.cpu(factory,release))
    selector=(src/'select.sh').read_text()
    anchor='case "$mode" in\nnormal) value=normal ;;'
    assert selector.count(anchor)==1 and selector.endswith('echo "$dir/cpu.conf"\n')
    selector=selector.replace(anchor,P('gate.sh').read_text()+anchor)
    selector=selector.replace('echo "$dir/cpu.conf"','if [ "$value" = normal ]; then echo "$dir/cpu.conf"; else echo "$dir/recovery.conf"; fi')
    (out/'select.sh').write_text(selector)
    original=(src/'startup').read_text()
    pattern='/$WAA_REL/cpu.conf) CFG=$WAA_CFG ;;'
    assert original.count(pattern)==1
    result=original.replace(pattern,pattern+'\n          /tsd/var/wireless-aa/releases/$WAA_REL/recovery.conf) CFG=$WAA_CFG ;;')
    block=result[result.index('# BEGIN wireless-aa'):result.index('# END wireless-aa')+len('# END wireless-aa\n')]
    assert result.replace(block,'').encode()==(P('../wb')/k/'inputs/config/startup').read_bytes()
    (P(k)/'selection').write_text(block)
    (out/'startup').write_text(result)
    (out/'manifest.json').unlink()
    (out/'LAB-ONLY.json').write_bytes(json_bytes(dict(release=release,files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir()})))
