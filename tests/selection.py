"""Exercise the real selector with synthetic file IDs. No firmware is loaded."""
from pathlib import Path
from itertools import product
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
scripts = root / 'SD/custom/greenmenu/scripts'


def ids(folder):
    lines = (root / folder / 'custom/mst2-cluster-nav/firmware.list').read_text().splitlines()
    return dict(line.split() for line in lines if line.startswith('/tsd/') and '.jxe ' not in line)


nav, plus = ids('SD'), ids('PLUS/overlay')
assert len(nav) == 6 and nav.keys() == plus.keys()
with tempfile.TemporaryDirectory() as tmp:
    card = Path(tmp)
    marker = card / 'PQPlus/PLUS-EXPERIMENTAL'
    marker.parent.mkdir()
    marker.touch()
    shell = (scripts / 'mcn_common.sh').read_text() + '\n' + (scripts / 'pq_report.sh').read_text().replace(
        '/tsd/var/persistence/.persistence.vault', '/dev/null')
    shell += '\nmcn_hmi_version() { echo H29.319.93; }\n'

    def check(files, expected, extra=''):
        cases = ''.join(f'{path}) echo {value} ;;\n' for path, value in files.items())
        code = shell + '\npq_id() { case "$1" in\n' + cases + 'esac\n}\n'
        code += 'pq_detect >/dev/null\n' + extra + '\n'
        code += 'if pq_select "$1" >/dev/null; then echo "$variant $payload"; else echo blocked; fi\n'
        result = subprocess.check_output(['/bin/ksh', '-c', code, 'test', tmp], text=True).strip()
        if result != expected:
            raise AssertionError((result, expected, files))

    for bits in product((0, 1), repeat=6):
        files = {path: (nav, plus)[bit][path] for path, bit in zip(nav, bits)}
        check(files, f'NAV {card}' if files == nav else f'PLUS {marker.parent}' if files == plus else 'blocked')
    for files in (nav, plus):
        check(files, 'blocked', 'train=MST2_US_VW_PQ_OTHER')
        for path in files:
            check({**files, path: 'unavailable'}, 'blocked')
    marker.unlink()
    check(plus, 'blocked')
    check(nav, f'NAV {card}')
print('PASS: 64 runtime combinations, missing files, conflicting trains and absent PLUS marker')
