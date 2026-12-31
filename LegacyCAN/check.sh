#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
clang++ -Wall -Wextra -Werror -std=c++17 -fsanitize=address,undefined -fno-sanitize-recover=all test.cpp -o "$tmp/test"
"$tmp/test"
clang++ -Wall -Wextra -Werror -std=c++17 -fsanitize=address,undefined -fno-sanitize-recover=all virtual_mfd.cpp test_mfd.cpp -o "$tmp/mfd"
"$tmp/mfd" 2>"$tmp/log" || { cat "$tmp/log"; exit 1; }
grep 'MFD model both ready' "$tmp/log"
clang++ -Wall -Wextra -Werror -std=c++17 -fsanitize=address,undefined -fno-sanitize-recover=all cluster_sim_test.cpp -o "$tmp/cluster"
"$tmp/cluster"
if command -v arm-none-eabi-gcc >/dev/null 2>&1; then
  sh build_j5.sh "$tmp/j5" >/dev/null
  test -x "$tmp/j5/m30_bridge_j5"
fi
if [ -x /opt/homebrew/opt/openjdk@21/bin/javac ]; then
  python3 -B build_package.py "$tmp/pkg" >/dev/null
  test -f "$tmp/pkg/SHA256SUMS"
  test -f "$tmp/pkg/PQ-LegacyCAN-US-P0478T-Test.zip"
  test -x "$tmp/pkg/SD/custom/legacy-can/m30_bridge_j5"
  test -f "$tmp/pkg/SD/custom/legacy-can/mst2-legacy-can.jar"
  test -f "$tmp/pkg/SD/custom/greenmenu/legacy-can.esd"
  python3 -B -c "
import zipfile, pathlib, sys
sys.path.insert(0, '.')
import combine
base = pathlib.Path('$tmp/base.zip')
out = pathlib.Path('$tmp/combined.zip')
with zipfile.ZipFile(base, 'w') as z:
    z.writestr(combine.ESD, combine.ESD_ANCHOR)
    z.writestr(combine.MAIN, b'#!/bin/ksh\n' + combine.WORKER_OLD + b'; do :; done\n' + combine.SELECT_OLD + b'\n' + combine.PREFLIGHT_ANCHOR + b'; }; then :; fi\n' + combine.RESTORE_ANCHOR + b'\nfi\n' + combine.INSTALL_ANCHOR + b'\n')
combine.combine(base, out)
with zipfile.ZipFile(out, 'r') as z:
    names = set(z.namelist())
    assert 'PQLegacyPQ/m30_bridge_j5' in names
    assert 'PQLegacyPQ/mst2-legacy-can.jar' in names
    assert 'custom/greenmenu/scripts/pq_legacypq.sh' in names
    assert 'custom/greenmenu/scripts/pq_camera_legacypq.sh' in names
    assert b'Install + LegacyPQ' in z.read(combine.ESD)
" >/dev/null
fi
