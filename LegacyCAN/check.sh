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
  test -x "$tmp/pkg/m30_bridge_j5"
  test -f "$tmp/pkg/classes/mst2/legacycan/LegacyCanActivator.class"
  test -f "$tmp/pkg/classes/mst2/legacycan/LegacyCanBapBridge.class"
fi
