"""Disposable US Nav MIBLab probe. Requires prior execution authorization."""
import argparse
import contextlib
import os
import re
from pathlib import Path
import shutil
import sys
import tempfile

from inspect_nav import isolated

# Model IF1/IF2 and a bounded synthetic RX FIFO stimulus.
TRANSFER = r"""
    if (uc == cores[0] && addr >= 0x481cc000 && addr < 0x481cc180) {
        dcan_complete(uc);
        unsigned off=addr-0x481cc000;
        if (type==UC_MEM_READ && off==0x10) {
            static unsigned last;
            unsigned irq=dcan_irq(dcan_obj);
            if (irq!=last) dcan_reads=0;
            last=irq;
            if (irq && ++dcan_reads>100) _exit(98);
            wr(uc,addr,irq);
        }
        if (type==UC_MEM_READ && off>=0x80 && off<0x100 && (off&31)<8)
            wr(uc,addr&~3u,dcan_bank(dcan_obj,off&~3u));
        if (type==UC_MEM_READ && ((off&~3u)==0x100 || (off&~3u)==0x120))
            wr(uc,addr&~3u,rd(uc,addr&~3u)&~0x8000u);
        if (type == UC_MEM_WRITE && (addr == 0x481cc100 || addr == 0x481cc120)) {
            static unsigned n;
            unsigned slot = value & 255, buf[5];
            unsigned char cmd;
            check_uc(uc_mem_read(uc,addr+2,&cmd,1));
            if(size==4) cmd=(value>>16)&255;
            check_uc(uc_mem_read(uc,addr+4,buf,20));
            if (slot && slot <= 64) {
                const unsigned mask[5] = {64,32,16,2,1};
                for (unsigned j=0;j<5;j++) if(cmd & mask[j]) {
                    if(cmd&128) dcan_obj[slot][j]=buf[j]; else buf[j]=dcan_obj[slot][j];
                }
                if (addr==0x481cc120 && !(cmd&128) && slot==1 && dcan_pending) {
                    fprintf(stderr,"CAN read cmd=%x arb=%x ctrl=%x data=%x\n",cmd,buf[1],buf[2],buf[3]);
                    if (cmd == 0x3f) mfd_read(buf[1],buf[2],buf+3);
                }
                dcan_flags(cmd,dcan_obj[slot]);
                if(cmd&8) {
                    if(slot==1) dcan_pending=0;
                    dcan_reads=0;
                }
                if (!(cmd&128)) check_uc(uc_mem_write(uc,addr+4,buf,20));
                int tx_id=dcan_tx_request(cmd,dcan_obj[slot]);
                if (tx_id>=0) {
                    fprintf(stderr,"DCAN guest request id=%x slot=%u dlc=%u\n",
                            tx_id,slot,dcan_obj[slot][2]&15);

                }
                if ((cmd&128) && ++n<1200)
                    fprintf(stderr,"DCAN %u slot=%u cmd=%x mask=%x arb=%x ctrl=%x\n",n,slot,cmd,buf[0],buf[1],buf[2]);
            }
        }
    }
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--late', action='store_true', help='Offer frames from round 10001 and run 32000 ticks')
    parser.add_argument('--hmi', action='store_true', help='Run isolated desktop Nav tuner test using bundled Resources/Firmware')
    parser.add_argument('--bap', action='store_true', help='Restore native J5 BAP proxy in disposable desktop')
    parser.add_argument('--cluster', choices=['bap','ddp2'], help='Enable Audio and Navigation pages on a disposable profile')
    parser.add_argument('--trace-bap', action='store_true')
    parser.add_argument('--peer', action='store_true', help='Run simulated GET requests on the ASL thread')
    parser.add_argument('--peer-ready', action='store_true', help='Simulate BAP stack readiness for Audio and Nav')
    parser.add_argument('--peer-service', action='store_true', help='Isolated simulated BAP service, never counts as native TX')
    parser.add_argument('--m30-bridge', action='store_true', help='Install runtime M30 CAN bridge hook and verify live DCAN 0x680/0x682 + dimmer + MFL')
    args = parser.parse_args()
    if args.peer_service and (not args.peer or args.peer_ready):
        parser.error('--peer-service requires --peer without --peer-ready')
    if args.peer_ready and not args.peer:
        parser.error('--peer-ready requires --peer')
    if args.peer and not args.trace_bap:
        parser.error('--peer requires --trace-bap')
    if args.trace_bap and not args.cluster:
        parser.error('--trace-bap requires --cluster')
    if args.cluster and not args.bap:
        parser.error('--cluster requires --bap')
    if args.bap and not args.hmi:
        parser.error('--bap requires --hmi')
    if args.m30_bridge and args.hmi and not args.peer_service:
        parser.error('--m30-bridge with --hmi requires --peer-service')
    isolated()
    os.umask(0o077)
    src = args.source.resolve(strict=True)
    firmware = args.firmware.resolve(strict=True)
    sys.path.insert(0, str(src))
    import j5
    j5.check_network()
    d = Path(tempfile.mkdtemp(prefix='can-j5-'))
    print(d, flush=True)
    (d/'firmware').symlink_to(firmware)
    shutil.copytree(src/'shims', d/'shims')
    shutil.copyfile(Path(__file__).with_name('dcan_tx.h'),d/'shims/dcan_tx.h')
    p = d/'shims/j5_m3.h'
    s = p.read_text()
    anchor = '    if (type == UC_MEM_WRITE && (addr == 0x481a415c'
    if s.count(anchor) != 1:
        raise ValueError('Unexpected M3 plugin source')
    s = s.replace(anchor, TRANSFER + anchor)
    if args.m30_bridge:
        s = s.replace(
            'static void check_uc(uc_err);',
            'static void check_uc(uc_err);\nextern void bridge_set_physical(void *);\n'
            'static uc_engine *bridge_uc0;\n'
            'void bridge_patch_m30(unsigned addr, const void *data, unsigned len) {\n'
            '    if (bridge_uc0) {\n'
            '        check_uc(uc_mem_write(bridge_uc0, addr, data, len));\n'
            '        uc_ctl_remove_cache(bridge_uc0, addr & ~3u, (addr & ~3u) + 8);\n'
            '    }\n'
            '}')
        s = s.replace(
            '    check_uc(uc_mem_map_ptr(uc, 0, 65536, UC_PROT_ALL, physical + 0x55020000));',
            '    check_uc(uc_mem_map_ptr(uc, 0, 65536, UC_PROT_ALL, physical + 0x55020000));\n'
            '    if (uc == cores[0]) bridge_uc0 = uc;\n'
            '    bridge_set_physical(physical);')
    p.write_text(s)
    p = d/'shims/j5_nvic.h'
    s = p.read_text()
    anchor = '    if (!vec)'
    if s.count(anchor) != 1 or s.count('static void dispatch(') != 1:
        raise ValueError('Unexpected NVIC plugin source')
    model = Path(__file__).with_name('dcan_rx.h').read_text()
    model = '#define DCAN_FIRST_ROUND ' + ('10001' if args.late else '4500') + '\n' + model
    s = s.replace('static void dispatch(', model + '\nstatic void dispatch(')
    p.write_text(s.replace(anchor, r"""    if (!i) {
        dcan_complete(uc);
        offer_rx(uc,rounds);
        if (dcan_injected && rounds && !(rounds%1000))
            fprintf(stderr,"DCAN tick=%u enable=%u returns=%u dcan_pending=%u ctl=%x\n",
                    rounds,(enabled[0][1]>>4)&1,completed[0][52],dcan_pending,rd(uc,0x481cc000));
        unsigned pri_rx=rd(uc,0xe000e424)&255;
        if (dcan_irq(dcan_obj) && (rd(uc,0x481cc000)&3)==2 && (enabled[0][1]&16) && pri_rx < (base ? base : 256) &&
            pri_rx<pend && pri_rx<tick && pri_rx<bell && pri_rx<=mail)
            vec=52;
    }
""" + anchor))
    # Link the host-only peer into this temporary board plugin alone.
    import subprocess
    if args.m30_bridge:
        hook_c = Path(__file__).resolve().with_name('m30_hook.c')
        hook_ld = Path(__file__).resolve().with_name('m30_hook.ld')
        hook_elf = d/'m30_hook.elf'
        hook_bin = d/'m30_hook.bin'
        subprocess.run([
            'arm-none-eabi-gcc', '-mcpu=cortex-m3', '-mthumb', '-Os', '-ffreestanding',
            '-nostdlib', '-Wall', '-Wextra', '-Werror', '-T', hook_ld, hook_c, '-o', hook_elf
        ], check=True)
        subprocess.run(['arm-none-eabi-objcopy', '-O', 'binary', hook_elf, hook_bin], check=True)
        os.environ['BRIDGE_HOOK_BIN'] = str(hook_bin)
        if args.hmi:
            os.environ['BRIDGE_CONSOLE_DIR'] = str(d/'nav/technisat')
    class ProbeBuild:
        def run(self, argv, **kw):
            if argv[-2:] == ['-o', 'board.dylib']:
                peer = Path(__file__).resolve().with_name(
                    'm30_bridge_peer.cpp' if args.m30_bridge else 'virtual_mfd.cpp')
                defs = []
                if args.m30_bridge:
                    defs.append(f'-DBRIDGE_HOOK_BIN_DEFAULT="{hook_bin}"')
                    if args.hmi:
                        defs.append(f'-DBRIDGE_CONSOLE_DIR_DEFAULT="{d/"nav/technisat"}"')
                subprocess.run(['clang++','-std=c++17','-O2',*defs,'-c',peer,'-o',d/'peer.o'],check=True)
                argv = [*argv,d/'peer.o','-lc++']
            return subprocess.run(argv, **kw)

        def __getattr__(self, key):
            return getattr(subprocess, key)
    j5.sp = ProbeBuild()
    j5.ROOT = d
    work = d/'probe'
    work.mkdir()
    if args.hmi:
        import runpy
        resources = d/'Resources'
        resources.mkdir()
        for name in ('Backend', 'Runtime', 'Prebuilt'):
            shutil.copytree(firmware.parent/name, resources/name, symlinks=True)
        for name in ('Plugins','Angle','Firmware','ts.json'):
            (resources/name).symlink_to(firmware.parent/name)
        if args.bap:
            with (resources/'Backend/shims/technisat.py').open('a') as shim:
                shim.write('\n' + Path(__file__).with_name('bap_desktop.py').read_text())
        if args.cluster:
            import json
            import hashlib
            from shims import prebuilt
            java = d/'shims/guest/TechnisatDsi.java'
            body = java.read_text()
            marker = 'if (!input.exists()) continue;'
            if body.count(marker)!=1 or 'MIBLAB_PREBUILT' in os.environ:
                raise ValueError('Expected source input loop')
            if args.trace_bap:
                trace = Path(__file__).with_name('bap_trace.java.inc').read_text()
                trace = trace.replace("PEER_ENABLED", "true" if args.peer else "false")
                trace = trace.replace("PEER_READY", "true" if args.peer_ready else "false")
                trace = trace.replace("PEER_SERVICE", "true" if args.peer_service else "false")
                hook = "public Object invoke(Object instance, Method method, Object[] args) throws Throwable {"
                if body.count(hook)!=1:
                    raise ValueError('Unexpected invocation handler')
                body = body.replace(hook, hook + """
        if (instance==bapJob && "run".equals(method.getName())) { runPeer(); return null; }
        if (instance==bapObserver && originalBap!=null) {
            StringBuffer row = new StringBuffer("LAB-BAP call ").append(method.getName());
            if (args!=null) for (int i=0;i<args.length;i++) {
                if (args[i] instanceof Integer) row.append(" ").append(args[i]);
                if (args[i] instanceof byte[]) {
                    byte[] data=(byte[])args[i];
                    row.append(" bytes=").append(data.length);
                    if (args[0] instanceof Integer && args[1] instanceof Integer &&
                            (((Integer)args[0]).intValue()==49 && ((Integer)args[1]).intValue()==21 ||
                            ((Integer)args[0]).intValue()==50) && data.length<=256) {
                        row.append(" hex=");
                        String hex="0123456789abcdef";
                        for (int j=0;j<data.length;j++) row.append(hex.charAt((data[j]>>4)&15)).append(hex.charAt(data[j]&15));
                    }
                }
            }
            System.out.println(row.toString());
            if (EMULATED && emulateRequest(method,args)) return null;
            try { return method.invoke(originalBap,args); }
            catch (java.lang.reflect.InvocationTargetException e) { throw e.getTargetException(); }
        }""".replace("EMULATED","true" if args.peer_service else "false"))
                body = body[:body.rindex('}')] + trace + '}\n'
                body = body.replace(marker, marker + ' traceBap(context);')
                if args.peer:
                    body = body.replace('File input = new File("/tmp/miblab.key");', '''File input = new File("/tmp/miblab.key");
            long peerTime=0;''').replace(marker, '''if (peerStep>0 && peerStep<6 && bapJob==null && System.currentTimeMillis()>=peerTime) {
                    peerTime=System.currentTimeMillis()+2500;
                    traceBap(context);
                }
                '''+marker).replace(marker+' traceBap(context);',marker+' if (peerStep==0) { peerTime=System.currentTimeMillis()+1500; traceBap(context); }')
                backend = resources/'Backend/technisat.py'
                script = backend.read_text()
                anchor = "            if n.startswith('/tsd/tmp/hmi/'):"
                if script.count(anchor)!=1:
                    raise ValueError('Unexpected desktop HMI staging')
                backend.write_text(script.replace(anchor, """            if n.endswith('/HMI/config/logging.properties'):
                for channel in (b'ACTIVATOR', b'DISPATCHER', b'AUDIO_SD', b'NAV_SD', b'DATAPOOL'):
                    key = b'BAP.'+channel+b' = '
                    if b.count(key+b'false')!=1: raise ValueError('Unexpected BAP log channel')
                    b=b.replace(key+b'false',key+b'true')
""" + anchor))
            panel = 'if (panel == null) throw new IllegalStateException("Missing key panel listener");'
            if body.count(panel)!=1:
                raise ValueError('Unexpected panel check')
            body = body.replace(panel, """
            for (int attempt=0; panel==null && attempt<200; ++attempt) {
                Thread.sleep(100);
                panel = listener(context, panelClass, "allDSIServiceListeners");
            }
            """ + panel)
            java.write_text(body.replace(marker, marker + """
                try { readback(0); }
                catch (Exception e) { System.out.println("BAP-CACHE-MISS"); }"""))
            prebuilt.ROOT = d/'shims'
            data = prebuilt.java('TechnisatDsi')['TechnisatDsi']
            name = 'java/TechnisatDsi.class'
            (resources/'Prebuilt'/name).write_bytes(data)
            index = resources/'Prebuilt/guest.json'
            hashes = json.loads(index.read_text())
            hashes[name] = hashlib.sha256(data).hexdigest()
            index.write_text(json.dumps(hashes))
            config = resources/'ts.json'
            settings = json.loads(config.read_text())
            coding = bytearray.fromhex(settings['defaults']['coding'])
            if len(coding)!=25 or coding[20]!=0x80:
                raise ValueError('Unexpected US Nav cluster defaults')
            coding[19] = (coding[19] & 0xf3) | 4
            coding[20] = 0x50 if args.cluster=='bap' else 0xd0
            coding[22] |= 1
            settings['defaults']['coding'] = coding.hex().upper()
            config.unlink()  # Remove only the private link before writing.
            config.write_text(json.dumps(settings))
        j5.build_plugins(work)
        for name in ('board.dylib','imx.dylib'):
            (work/name).replace(resources/'Runtime/lib'/name)
        test = runpy.run_path(str(src/'scripts/test-pq-audio.py'))
        (d/'patch/system/tsd/etc').mkdir(parents=True)
        (d/'patch/system/tsd/etc/miblab-test').write_text('MIBLAB-QNX6-TEST\n')
        (d/'patch/startup.d').mkdir()
        (d/'patch/startup.d/probe.sh').write_text('cat /tsd/etc/miblab-test || exit 1\n')
        os.environ['HOME'] = str(d)
        isolated()
        folder = test['boot'](resources,d,'nav',False,argparse.Namespace(
            opt_in=True,extended=False,sweeps=1,band_cycle=False,overlap=False,hold_fm=False))
        serial = (folder/'j5.log').read_text(errors='replace')
        from collections import Counter
        ids = Counter(re.findall(r'DCAN done id=(\w+)',serial))
        print('Guest TX',ids,'IF2',serial.count('CAN read cmd=3f'))
        if args.cluster:
            console = (folder/'console.txt').read_text(errors='replace')
            if 'LAB-CODING-APPLIED '+coding.hex().upper() not in console:
                raise ValueError('Cluster coding unverified')
        if args.m30_bridge:
            bridge_lines = [l for l in serial.splitlines() if 'BRIDGE' in l]
            for l in bridge_lines:
                print(l)
            if not ids.get('680') or not any('BRIDGE_SUCCESS mode=hmi' in l for l in bridge_lines):
                raise ValueError('Incomplete live HMI M30 bridge exchange')
            print('PASS live HMI -> BAP -> M30 DCAN 0x680 -> ClusterSim (88.3, 540, 1170) + dimmer + MFL')
            return 0
        if not ids or 'MFD model both ready' not in serial:
            raise ValueError('Missing DCAN exchange')
        if args.peer:
            from bap_result import evaluate
            results = evaluate(console, serial)
            print('Guest BAP evidence', results)
            if ('LAB-PEER failed' in console or 'LAB-PEER GET' not in console
                    or ('LAB-PEER synthetic ready' in console) != args.peer_ready
                    or any(not r['registered'] or not r['queried'] for r in results.values())):
                raise ValueError('Incomplete peer probe')
            if any(r['rejected'] or not r['property_output'] or not r['tx'] or not r['draws']
                   or r['errors'] for r in results.values()):
                print('Guest BAP exchange incomplete')
                return 2
        return 0
    # Retain the stopped physical file for replay, without changing tempfile globally.
    class ProbeTemp:
        def TemporaryDirectory(self, **kw):
            return contextlib.nullcontext(str(work))

        def __getattr__(self, key):
            return getattr(tempfile, key)
    j5.tempfile = ProbeTemp()
    sys.argv = ['j5.py', 'nav', '--services', '--dsp-startup']
    if args.late or args.m30_bridge:
        sys.argv += ['--ticks', '32000']
    with (d/'probe.log').open('w') as log, contextlib.redirect_stdout(log):
        result = j5.main()
    if args.m30_bridge:
        serial = (work/'serial').read_text(errors='replace')
        from collections import Counter
        ids = Counter(re.findall(r'DCAN done id=(\w+)', serial))
        bridge_lines = [l for l in serial.splitlines() if 'BRIDGE' in l]
        for l in bridge_lines:
            print(l)
        print('Guest TX:', dict(ids))
        if not ids.get('680') or not ids.get('682') or not any('BRIDGE_SUCCESS mode=services' in l for l in bridge_lines):
            raise ValueError('Incomplete M30 bridge services exchange')
        with (work/'physical').open('rb') as f:
            for obj, data in [(0x80535ff0, b'\x64\x00\xd0'), (0x80536774, b'\x00\x00\x02\x00')]:
                f.seek(obj+136)
                got = f.read(len(data))
                if got != data:
                    raise ValueError(f'Unexpected decoded CarCom state at {obj:#x}: {got.hex()}')
        print('PASS live M30 runtime CAN bridge: Audio (0x680/0x681), Nav (0x682/0x683), dimmer (6400d0), MFL seek (00000200)')
        return 0
    if result:
        return result
    serial = (work/'serial').read_text(errors='replace')
    rows = re.findall(r'CAN read cmd=3f arb=(\w+) ctrl=(\w+) data=(\w+)', serial)
    ids = [int(a,16)>>18 & 2047 for a,_,_ in rows]
    if (not rows or rows[0] != ('98d40000','b403','d00064')
            or rows.count(('97040000','b404','2')) != 1
            or ids != [int(v,16) for v in re.findall(r'CAN offer id=(\w+)',serial)]
            or ids.count(0x681)<10 or ids.count(0x683)<10 or len(ids)!=32
            or serial.count('MFD model both ready')!=1):
        raise ValueError(f'Incomplete display exchange {ids}')
    requests = re.findall(r'DCAN guest request id=(\w+)', serial)
    if not requests:
        raise ValueError('Missing guest TX requests')
    done = re.findall(r'DCAN done id=(\w+) slot=(\d+) dlc=(\d+) data=\w+/\w+ irq=(\d)', serial)
    from collections import Counter
    if Counter(x[:3] for x in done)!=Counter(re.findall(r'DCAN guest request id=(\w+) slot=(\d+) dlc=(\d+)',serial)):
        raise ValueError(f'Unmatched TX {len(requests)} requests {len(done)} completions')
    irq_count=sum(int(x[3]) for x in done)
    print('Guest TX completions:',len(done),'IRQs:',irq_count,'IDs:',sorted(set(requests)))
    stats = re.findall(r'DCAN tick=(\d+) enable=\d+ returns=(\d+) dcan_pending=(\d+)', serial)
    if not stats or int(stats[-1][0]) < 20000 or stats[-1][1:] != (str(len(rows)+irq_count), '0'):
        raise ValueError(f'Unexpected DCAN interrupt count {stats[-1:]}')
    print('Verified IF2 reads:',len(ids))
    with (work/'physical').open('rb') as f:
        for obj, data in [(0x80535ff0, b'\x64\x00\xd0'), (0x80536774, b'\x00\x00\x02\x00')]:
            f.seek(obj+136)
            if f.read(len(data)) != data:
                raise ValueError('Unexpected decoded CarCom state')
    print('PASS virtual Audio/Nav exchange via IF2 and native dimmer/MFL state')
    return 0


if __name__ == '__main__':
    sys.exit(main())
