"""Build the isolated US Nav camera experiment from the exact rc.6 release."""
import io
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
RC = HERE.parent / 'Regions/combined'
PAYLOAD = 'custom/mst2-cluster-nav/'
MENU = 'custom/greenmenu/'
JAR = 'mst2-cluster-nav.jar'


def trailer(data):
    return struct.pack('<II', zlib.crc32(data), len(data)).hex().encode()


def replace(data, before, after):
    if data.count(before) != 1:
        raise ValueError('Unexpected rc.6 layout for ' + repr(before))
    return data.replace(before, after)


def compile_camera(stock, aftermarket=False):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        (path / JAR).write_bytes(stock)
        source = (HERE/'CameraActivator.java').read_bytes()
        if aftermarket:
            source = replace(source, b'boolean AFTERMARKET = false;', b'boolean AFTERMARKET = true;')
        (path/'CameraActivator.java').write_bytes(source)
        for name, body in [('BundleContext', ''), ('BundleActivator',
                'void start(BundleContext c) throws Exception; void stop(BundleContext c) throws Exception;')]:
            (path / (name+'.java')).write_text('package org.osgi.framework; public interface '
                                              + name + ' {' + body + '}')
        subprocess.run(['javac', '--release', '8', '-g:none', '-Xlint:-options',
                        '-cp', JAR, '-d', '.', 'BundleContext.java', 'BundleActivator.java',
                        'CameraActivator.java'], cwd=d, check=True)
        files = list((path/'mst2').rglob('*.class'))
        if len(files) != 1 or files[0].name != 'CameraActivator.class':
            raise ValueError('Unexpected classes')
        data = files[0].read_bytes()
        if data[:8] != bytes.fromhex('cafebabe00000034') or b'StringBuilder' in data:
            raise ValueError('Unsupported J9 bytecode')
        return data[:6] + b'\x00\x30' + data[8:]


def augment(stock, aftermarket=False):
    code = compile_camera(stock, aftermarket)
    out = io.BytesIO(stock)
    name = 'mst2/clusternav/CameraActivator.class'
    with zipfile.ZipFile(out, 'a') as jar:
        if name in jar.namelist():
            raise ValueError('Already patched')
        jar.writestr(zipfile.ZipInfo(name), code)
    return out.getvalue()


def update_payload(files, payload, aftermarket):
    manifest = files[payload+'MANIFEST']
    common = MENU+'scripts/mcn_common.sh'
    jar = augment(files[payload+JAR], aftermarket)
    guard = b"""if [ -z "$MCN_UNLOAD" ] && [ -e "$MCN/enabled" ]; then
  camera_pin=$(PATH=/bin:/usr/bin:/proc/boot; export PATH
    f="$MCN/mst2-cluster-nav.jar"
    [ -f "$f" ] && [ ! -L "$f" ] && gzip -1 -c "$f" | tail -c 8 | od -A n -t x1 | awk '{for(i=1;i<=NF;i++)s=s $i} END{print s}')
  [ "$camera_pin" = "%s" ] || MCN_UNLOAD="camera build integrity check failed"
fi
""" % trailer(jar)
    block = files[payload+'runHMI.block']
    anchor = b'if [ -n "$MCN_UNLOAD" ]; then'
    updated = replace(block, anchor, guard+anchor)
    for separator in (b'.', br'\.'):
        original = separator.join([b'mst2', b'clusternav', b'Activator'])
        updated = replace(updated, original, original.replace(b'Activator', b'CameraActivator'))
    for name, data in [(JAR, jar), ('runHMI.block', updated),
                       ('bundles.block', replace(files[payload+'bundles.block'],
                        b'mst2.clusternav.Activator', b'mst2.clusternav.CameraActivator'))]:
        key = payload+name
        manifest = replace(manifest, trailer(files[key]), trailer(data))
        files[key] = data
    files[common] = replace(files[common], b'PQ_BLOCK='+trailer(block), b'PQ_BLOCK='+trailer(updated))
    files[common] = replace(files[common], b'PQ_MANIFEST='+trailer(files[payload+'MANIFEST']),
                            b'PQ_MANIFEST='+trailer(manifest))
    files[payload+'MANIFEST'] = manifest


def build(combined, output, *, aftermarket=False, installer=False):
    if installer and not aftermarket:
        raise ValueError('The installer variant requires explicit aftermarket mode')
    pins = json.loads((HERE/'base-pins.json').read_text())
    runpy.run_path(str(RC/'verify.py'))['verify'](combined, pins)
    with zipfile.ZipFile(combined) as archive:
        files = {name: archive.read(name) for name in pins}
    update_payload(files, PAYLOAD, aftermarket)
    main = MENU+'scripts/pq_main.sh'
    # Bench builds remain non-installable. The separate candidate requires
    # explicit selection and retains the combined installer's restore path.
    if not installer:
        files[main] = replace(files[main], b'scripts=/tsd/etc/persistence/esd/scripts', b'''if [ "$1" = install ]; then
  echo "STOP Camera experiment is for MIBLab only. Installation disabled."
  exit 1
fi
scripts=/tsd/etc/persistence/esd/scripts''')
    anchor = b'progress "Selected $profile_key"'
    files[main] = replace(files[main], anchor, anchor+b"""
[ "$profile_key" = US-nav ] || pq_abort "Camera test requires US P0478T NAV."
if [ "$action" != restore ]; then
  [ "$train" = MST2_US_VW_PQ_P0478T ] || pq_abort "Cannot confirm US P0478T train."
fi
progress "Camera exit | Restore with this card only"
""")
    menu = MENU+'mst2-cluster-nav.esd'
    for old, new in [(b'PQ Patches rc.6 | US EU CN 0478T / RoA 0475T', b'PQ + camera exit | US 0478T NAV LAB ONLY'),
                     (b'EU/CN Wireless AA beta. NavSD cluster required.', b'NavSD required. Keep this card for restore.'),
                     (b'Install permanently - restarts on success', b'Installation disabled (MIBLab only)'),
                     (b'Uninstall / Restore (EU/CN needs recovery boot)', b'Restore stock (removes all PQ patches)')]:
        files[menu] = replace(files[menu], old, new)
    if installer:
        files[menu] = replace(files[menu], b'PQ + camera exit | US 0478T NAV LAB ONLY',
                              b'US 0478T NAV | Aftermarket camera beta')
        files[menu] = replace(files[menu], b'NavSD required. Keep this card for restore.',
                              b'No parking sensors! ParkPilot alerts muted.')
        files[menu] = replace(files[menu], b'Installation disabled (MIBLab only)',
                              b'Install PQ + camera mute (restarts)')
    with zipfile.ZipFile(output, 'x') as archive:
        for name, data in files.items():
            archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('combined', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--aftermarket-no-sensors', action='store_true', required=True,
                        help='Experimental US Nav installer. Mutes genuine ParkPilot alerts too.')
    args = parser.parse_args()
    build(args.combined, args.output, aftermarket=True, installer=True)
