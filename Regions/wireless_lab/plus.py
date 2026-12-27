"""Derive EU PLUS experimental interface map only from its pinned local firmware."""
from pathlib import Path
from elftools.elf.elffile import ELFFile
from io import BytesIO
from hashlib import sha256
import json

def generate(folder, inputs):
    spec=json.loads((folder/'p0478t-eu-cpu.json').read_text())
    spec.update(id='p0478t-eu-cpuplus',description='MST2_EU_VW_PQ_P0478T/cpuplus lab')
    for role in ('wa','sal'):
        src=spec[role]
        paths=[Path('../wb')/key/'inputs'/inputs[role] for key in ('EU-nav','EU-plus')]
        a,b=[p.read_bytes() for p in paths]
        assert sha256(a).hexdigest()==src['sha256']
        assert sha256(b).hexdigest()==dict(wa='a070fc918ce1bbbee06e2a7f0f7d311a334195b5611cc6492e56583cccb4ae5e',sal='48cbba672ced0dcc7146722f4512c01d2fb7230ad29e72abfda96c1bfdbf7f0a')[role]
        src['sha256']=sha256(b).hexdigest()
        old,new=ELFFile(BytesIO(a)),ELFFile(BytesIO(b))
        def map_addr(at,section,span=0):
            x,y=[e.get_section_by_name(section) for e in (old,new)]
            assert x['sh_size']==y['sh_size']
            offset=int(at,16)-x['sh_addr']
            assert 0<=offset<x['sh_size']-span
            if span:
                assert x.data()[offset:offset+span]==y.data()[offset:offset+span],at
            return hex(y['sh_addr']+offset)
        for n,x in src['functions'].items():
            src['functions'][n]=map_addr(x,'.text',64)
        for n,x in src.get('data',{}).items():
            src['data'][n]=map_addr(x,'.bss' if n=='A_AOA_HANDLE' else '.data.rel.ro')
        for h in src['hooks']:
            h['at']=map_addr(h['at'],'.text' if h['kind']=='bl' else '.data.rel.ro')
        def exported(e):
            sec=e.get_section_by_name('.text')
            return {(s.name,s['st_value']-sec['sh_addr'],s['st_size']) for s in e.get_section_by_name('.dynsym').iter_symbols() if s['st_info']['type']=='STT_FUNC' and sec['sh_addr']<=s['st_value']<sec['sh_addr']+sec['sh_size']}
        assert exported(old)==exported(new) and exported(old)
        print('EU PLUS',role,len(exported(old)),'function interfaces')
    (folder/'p0478t-eu-cpuplus.json').write_text(json.dumps(spec,indent=2))
