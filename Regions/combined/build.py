"""Add the tested offline packages to the pinned six-profile wired preview."""
import hashlib,json,struct,zlib,zipfile,subprocess,os
from pathlib import Path as P
here=P(__file__).resolve().parent
def digest(data):
    return hashlib.sha256(data).hexdigest()
def pin(data):
    return struct.pack('<II',zlib.crc32(data),len(data)).hex()
def require(ok,why):
    if not ok: raise ValueError(why)
def inputs():
    expected=json.loads((here.parent/'wireless_lab/inputs.json').read_text())
    code=['case "$profile_key" in']
    extra={'WirelessBridge-LICENSE.txt':(here/'WirelessBridge-LICENSE.txt').read_bytes()}
    for key,sha in json.loads((here/'fixtures.json').read_text()).items():
        pkg=P('wb-replay')/key/'fixture'
        raw=(pkg/'LAB-ONLY.json').read_bytes()
        require(digest(raw)==sha,key)
        manifest=json.loads(raw)
        data={}
        for n,h in manifest['files'].items():
            data[n]=(pkg/n).read_bytes()
            require(digest(data[n])==h,n)
        native={}
        for n,h in expected[key].items():
            b=(P('wb')/key/'inputs'/n).read_bytes()
            require(digest(b)==h,n)
            native[P(n).name]=pin(b)
            if n.startswith('config/'):data['original.'+P(n).name]=b
        runtime=sorted(set(manifest['files'])-{'startup','pf.conf','pf_wlan.conf'})
        pins=' '.join(n+':'+pin(b) for n,b in sorted(data.items()))
        code.extend([f'  {key})',f"    wid={manifest['release']}",
                     '    wwa='+native['tsd.mibstd2.system.wirelessadapter.main'],
                     '    wlibc='+native['libc.so.3'],f'    wpins="{pins}"',
                     '    wruntime="'+' '.join(runtime)+'" ;;'])
        for n,b in data.items():extra[f'PQRegions/{key}/WirelessBridge/{n}']=b
    return extra,'\n'.join(code+['esac'])
def worker(s,profiles):
    template=(here/'scripts/pq_main.sh').read_text()
    bridge=(here/'bridge.sh').read_text().replace('# PROFILES',profiles)
    require(template.count('# INCLUDE_BRIDGE')==1 and '# PROFILES' not in bridge,'wireless template')
    result=template.replace('# INCLUDE_BRIDGE',bridge).encode()
    subprocess.run(['bash','-n'],input=result,check=True)
    return result

def scripts():
    files={}
    for path in (here/'scripts').glob('*.sh'):
        if path.name=='pq_main.sh':continue
        subprocess.run(['bash','-n',path],check=True)
        files['custom/greenmenu/scripts/'+path.name]=path.read_bytes()
    return files

MENU='custom/greenmenu/mst2-cluster-nav.esd'
def menu(raw):
    old=b'Experimental. Wired only. NavSD cluster required.'
    require(raw.count(old)==1, 'menu version')
    return raw.replace(old,b'EU/CN Wireless AA beta. NavSD cluster required.').replace(
        b'Restore originals and remove PQ Patches',
        b'Uninstall / Restore (EU/CN needs recovery boot)').replace(
        b'PQ Patches preview',b'PQ Patches rc.5').replace(
        b'Diagnostics v2 - NAV and PLUS report to SD',b'Diagnostics v3 - check radio and SD first').replace(
        b'Install PQ Patches permanently (reboots on success)',b'Install permanently - restarts on success')
def build():
    require(digest(P('preview.zip').read_bytes())=='308fe8b321ba2718457406f6866c213e094cef530cfe56cddf2bbafeae168d06','wired base')
    payload,profiles=inputs()
    payload.update(scripts())
    main='custom/greenmenu/scripts/pq_main.sh'
    with zipfile.ZipFile('preview.zip') as src,zipfile.ZipFile('joint.tmp','w') as out:
        payload[MENU]=menu(src.read(MENU))
        payload[main]=worker(src.read(main).decode(),profiles)
        for n in sorted(set(src.namelist())|set(payload)):
            out.writestr(zipfile.ZipInfo(n),payload[n] if n in payload else src.read(n),compress_type=zipfile.ZIP_DEFLATED)
    os.replace('joint.tmp','joint.zip')
    print(digest(P('joint.zip').read_bytes()))
if __name__=='__main__':build()
