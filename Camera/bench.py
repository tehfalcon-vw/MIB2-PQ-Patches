"""Run one P0478T Nav case in a disposable copy of a camera-enabled MIBLab."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from build import build, PAYLOAD, JAR, replace


def stage(root, source, resources, combined, aftermarket=False):
    res = root/'Resources'
    firmware = 'MST2_US_VW_PQ_P0478T_3G0919360JP.7z'
    def exclude(directory, names):
        return set(names) - {firmware, 'MST2_US_VW_P0867D_MU0867.7z'} if Path(directory) == resources/'Firmware' else set()
    for name in ['Runtime/monitor', 'Firmware/'+firmware]:
        if not (resources/name).is_file():
            raise ValueError('Missing MIBLab resource ' + name)
    for name in ['shims/gl/input.h', 'shims/guest/manual.sh']:
        if (source/name).read_bytes() != (resources/'Backend'/name).read_bytes():
            raise ValueError('Use a matching camera-loss bench build for ' + name)
    shutil.copytree(resources, res, ignore=exclude)
    backend = res/'Backend'
    from shims import prebuilt
    if 'MIBLAB_PREBUILT' in os.environ:
        raise RuntimeError('Run outside packaged backend')
    data = prebuilt.java('TechnisatDsi')['TechnisatDsi']
    name = 'java/TechnisatDsi.class'
    (res/'Prebuilt'/name).write_bytes(data)
    index = res/'Prebuilt/guest.json'
    hashes = json.loads(index.read_text())
    hashes[name] = hashlib.sha256(data).hexdigest()
    index.write_text(json.dumps(hashes))
    if combined:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            package = Path(tmp)/'lab.zip'
            build(combined, package, aftermarket=aftermarket)
            with zipfile.ZipFile(package) as archive:
                for member, dest in [(JAR, 'payload.jar'), ('bundles.block', 'bundles.block')]:
                    (root/dest).write_bytes(archive.read(PAYLOAD+member))
        script = (source/'technisat.py').read_text()
        anchor = '    for path in [j9,hmi]:'
        script = replace(script, anchor, """    if hmi_mode:
        yield 'j9/payload.jar',(Path(__file__).resolve().parents[2]/'payload.jar').read_bytes(),''
""" + anchor)
        anchor = "                if n=='tsd/hmi/runHMI.sh': b=dsi_launcher(b)"
        script = replace(script, anchor, anchor + r"""
                testroot=Path(__file__).resolve().parents[2]
                if n=='tsd/hmi/runHMI.sh':
                    (testroot/'runHMI.sh').write_bytes(b)
                    if b.count(b'-classpath /j9') != 1: raise ValueError('Unexpected classpath')
                    b=b.replace(b'-classpath /j9', b'-Xbootclasspath/p:/j9/payload.jar -classpath /j9')
                if n=='tsd/hmi/HMI/config/bundles.properties':
                    (testroot/'bundles.properties').write_bytes(b)
                    lines=b.split(b'\n')
                    keys=[i for i,line in enumerate(lines) if line.startswith(b'Bundle.Startup.Lateload =')]
                    if len(keys)!=1 or b'Bundle.Activator.58' in b: raise ValueError('Unexpected bundles')
                    lines[keys[0]]+=b',58'
                    b=b'\n'.join(lines)+b'\n'+(testroot/'bundles.block').read_bytes()
""")
        (backend/'technisat.py').write_text(script)
    else:
        shutil.copyfile(source/'technisat.py', backend/'technisat.py')
    return res


def camera_record(source, video_input):
    schema = json.loads((source/'desktop/ts.json').read_text())
    field, = [f for f in schema['adaptation'] if f.get('oem') == 'RVC_VIDEO_INPUT']
    if field['width'] != 1 or field['values'] != {'0':'FBAS', '1':'LVDS'}:
        raise ValueError('Unexpected RVC schema')
    record = bytearray.fromhex(schema['defaults']['adaptation'])
    mask = 1 << field['bit']
    index = field['byte']
    record[index] = (record[index] & ~mask) | (mask if video_input == 'LVDS' else 0)
    return record.hex().upper()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('resources', type=Path)
    parser.add_argument('case', choices=['gear','held','reverse','immediate','viewport','preclosed'])
    parser.add_argument('--combined', type=Path, help='Pinned rc.6 ZIP. Omit for stock control.')
    parser.add_argument('--video-input', choices=['LVDS','FBAS'],
                        help='Apply this input to the default 50-byte adaptation record.')
    parser.add_argument('--aftermarket', action='store_true', help='Mute shared ParkPilot warning. No parking sensors.')
    args = parser.parse_args()
    if args.aftermarket and (not args.combined or args.case not in ('held','reverse','gear','preclosed')):
        parser.error('--aftermarket requires --combined and held, reverse, preclosed or gear')
    if args.case == 'gear' and not args.combined:
        parser.error('gear requires the camera observer')
    source = args.source.resolve()
    sys.path.insert(0, str(source))
    from miblab import check_network
    check_network()
    tests = runpy.run_path(str(source/'scripts/test-pq-camera-loss.py'))
    adaptation = camera_record(source, args.video_input) if args.video_input else None
    extra = ['--adaptation', adaptation] if adaptation else []
    home = Path(tempfile.mkdtemp(prefix='pq-camera-'))
    print('Local test directory', home, flush=True)
    res = stage(home, source, args.resources, args.combined, args.aftermarket)
    env = dict(HOME=str(home), PATH='/usr/bin:/bin:/usr/sbin:/sbin',
               MIBLAB_DESKTOP_WORK=str(home/'work'), MIBLAB_PREBUILT=str(res/'Prebuilt'),
               MIBLAB_ANGLE=str(res/'Angle'))
    log = home/'run.log'
    folder = None
    with log.open('w') as out:
        check_network()
        proc = subprocess.Popen([res/'Runtime/bin/python3','-B','-E','-S','-u','desktop.py',
                                 'ts-nav','--coding',tests['CODING'], *extra], cwd=res/'Backend',
                                env=env, stdout=out, stderr=out, start_new_session=True)
        try:
            for _ in range(360):
                if proc.poll() is not None:
                    raise RuntimeError('Boot failed, see local run.log')
                if folder is None:
                    folder = next((Path(line[9:]) for line in log.read_text().splitlines()
                                   if line.startswith('Evidence ')), None)
                    if folder and not folder.resolve().is_relative_to(home.resolve()):
                        folder = None
                        raise RuntimeError('Unexpected session directory')
                if folder and (folder/'live.ready').exists():
                    console = folder/'console.txt'
                    if 'TS-KEY-READY' in console.read_text(errors='replace'):
                        break
                time.sleep(1)
            else:
                raise TimeoutError('Guest not ready')
            time.sleep(12)
            if adaptation and 'LAB-ADAPTATION-APPLIED ' + adaptation not in console.read_text(errors='replace'):
                raise RuntimeError('Guest did not confirm the requested adaptation')
            if ('CAM-READY' in console.read_text(errors='replace')) != bool(args.combined):
                raise RuntimeError('Observer registration mismatch')
            tests['bench'](folder, home/'cases', args.case, aftermarket=args.aftermarket)
        finally:
            if proc.poll() is None:
                if folder and folder.is_dir():
                    pending = home/'quit'
                    pending.write_text('quit\n')
                    os.replace(pending, folder/'key.txt')
                try:
                    proc.wait(timeout=70)
                except subprocess.TimeoutExpired:
                    import signal
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(timeout=15)
                    raise
    if proc.returncode:
        raise RuntimeError('Guest did not shut down cleanly')
    warnings = tests['recognize'](home/'cases')
    if args.aftermarket:
        events = ''.join(p.read_text() for p in (home/'cases').glob('*.txt'))
        preclosed = args.case == 'preclosed'
        loss = 'pre-fault' if preclosed else args.case+'-loss'
        clear = 'pre-clear' if preclosed else args.case+'-clear'
        if (warnings or 'CAM-AFTERMARKET' not in events or ('CAM-REQUEST' in events) == preclosed
                or 'sendPDCFailureEvent: opsvps: event sent' in events
                or 'popupViewId: Picpf, command: 0' in events
                or 'CLOSE_PARKING_POPUP_ACKNOWLEDGED in state StatePopupOff' not in events
                or (args.case != 'gear' and ('pdcFailureNotificationDone=true' not in events
                    or 'TS-VPS-ACTIVE true' not in (home/'cases'/(loss+'.txt')).read_text()
                    or 'TS-VPS-ACTIVE false' not in (home/'cases'/(clear+'.txt')).read_text()))):
            raise RuntimeError('Check aftermarket warning, delivery and closure')
    elif args.case == 'preclosed':
        if 'pre-fault' not in warnings or warnings - {'pre-fault', 'pre-clear'}:
            raise RuntimeError('Check warning timing against the preclosed control')
    if args.case == 'viewport':
        exit_log = (home/'cases/view-exit.txt').read_text()
        expected = 'control-' if args.combined else 'view-'
        if (not warnings or any(not w.startswith(expected) for w in warnings)
                or exit_log.count('CAM-REQUEST') != int(bool(args.combined))
                or 'sendPDCFailureEvent: opsvps: event sent' not in
                    (home/'cases'/(expected+'loss.txt')).read_text()):
            raise RuntimeError('Unexpected viewport or genuine-fault result')


if __name__ == '__main__':
    main()
