"""Host-only smoke tests. Run with macOS sandbox-exec and networking disabled."""
import socket
import subprocess
import tempfile
from pathlib import Path

with socket.socket() as check:
    if check.connect_ex(("127.0.0.1", 9)) != 1:
        raise SystemExit("Run in a network-denied sandbox (see VALIDATION.md).")

import sys
scripts = Path(__file__).resolve().parents[1] / ("Regions/combined/scripts" if "--joint" in sys.argv else "SD/custom/greenmenu/scripts")
with tempfile.TemporaryDirectory() as temp:
    here = Path(temp)
    (here / "mcn_common.sh").write_text("mcn_card() { echo .; }\nsync() { :; }\n")
    (here / "pq_main.sh").write_text('echo "worker $1"\nexit 7\n')
    wrapper = (scripts / "pq_record.sh").read_text().replace(
        "/tsd/etc/persistence/esd/scripts", ".").replace("/bin/date -t", "echo 12345")
    (here / "wrapper").write_text(wrapper)

    def run(action, expected):
        result = subprocess.run(["/bin/ksh", "wrapper", action], cwd=here,
                                text=True, capture_output=True)
        assert result.returncode == expected, result
        return result.stdout

    for i in (1, 2):
        run("install", 7)
        text = (here / f"PQ-Patches-Logs/12345-install-{i}/install.txt").read_text()
        assert "worker install" in text and "END install exit=7" in text
    (here / "PQ-Patches-Logs").rename(here / "saved")
    (here / "PQ-Patches-Logs").write_text("unusable")
    assert "worker" not in run("install", 1)
    assert "worker restore" in run("restore", 7)

    (here / "PQ-Patches-Logs").unlink()
    helper = here / "util_reboot.sh"
    calls = here / "requests"
    helper.write_text("echo request >> requests\n")
    success = "echo PQ Patches installed permanently. Verified NAV\n"
    for bad in ("echo generic", "echo WARNING\n" + success, "echo unknown >&2\n" + success,
                success + "exit 1", "echo rolled back\n" + success, success + "echo more"):
        (here / "pq_main.sh").write_text(bad)
        run("install", 1)
        assert not calls.exists()
    (here / "pq_main.sh").write_text(success)
    for action in ("restore", "diagnose"):
        run(action, 0)
        assert not calls.exists()
    if '--joint' in sys.argv:
        (here / "pq_main.sh").write_text('echo "Recovery scheduled" >&3\nexit 2\n')
        output = run("restore", 2)
        assert "Recovery scheduled" in output and "Uninstall again" in output and not calls.exists()
        (here / "pq_main.sh").write_text(success)
    common = here / "mcn_common.sh"
    stub = common.read_text()
    for fail_at in (2, 3):
        common.write_text(stub + "n=0\nsync() { n=$((n+1)); [ $n != " + str(fail_at) + " ]; }\n")
        run("install", 1)
        assert not calls.exists()
    common.write_text(stub)
    helper.rename(here / "disabled")
    run("install", 1)
    assert not calls.exists()
    (here / "disabled").rename(helper)
    for n, variant in enumerate(("NAV", "PLUS"), 1):
        (here / "pq_main.sh").write_text(success.replace("NAV", variant))
        run("install", 0)
        assert calls.read_text().splitlines() == ["request"] * n

    if '--joint' in sys.argv:
        prefix = ('awk:1:SignalAction:libsigsevfix.so.1@sigaction+0x44(0x000037e8):'
                  'SignalAction_2(pid=0, sigstub=1019c34, signo=')
        pair = (prefix + '11, act=ffb80, oact=ffb80) denied\n' +
                prefix + '10, act=ffb80, oact=ffb80) allowed\n')
        trace = (pair + pair.replace('ffb80', 'ffb90')) * 66
        def replay(data, code=1, profile='US-nav', worker=success):
            (here / 'trace').write_bytes(data.encode())
            (here / 'pq_main.sh').write_text(
                f'echo Selected {profile}\ncat trace >&2\n' + worker)
            run('install', code)
            assert calls.read_text().splitlines() == ['request'] * (2 if code else 3)
        for bad in (pair[:-1], pair.splitlines(True)[0], pair + 'unknown\n',
                    pair.replace('allowed', 'denied'), pair.replace('awk:', 'cp:'),
                    pair + '\x00', pair + '\n', pair.replace('ffb80', 'abcd0')):
            replay(bad)
        replay(pair, profile='EU-nav')
        replay(pair, worker=success.replace('NAV', 'PLUS'))
        replay(pair, worker='echo WARNING\n' + success)
        replay(pair, code=7, worker=success + 'exit 7')
        replay(trace, code=0)
        saved = list((here / 'PQ-Patches-Logs').glob('*/install.stderr'))
        assert sorted(p.read_text() for p in saved) == [pair, trace]

    (here / "history").write_text(
        "123 sal: off after repeated crashes, strikes 3\n"
        "124 dots: restored originals\n125 unrelated: private\n")
    (here / "history.old").write_text("120 hmi: boot 1 in a row\n")
    (here / "boot-loops").write_text("2\n")
    code = (scripts / "pq_report.sh").read_text()
    (here / "history-test").write_text(code + "\nMCN=.\naction=diagnose\npq_history\n")
    out = subprocess.check_output(["/bin/ksh", "history-test"], cwd=here, text=True)
    assert "boot-loops=2" in out and "strikes 3" in out and "private" not in out
    assert out.index("120 hmi") < out.index("124 dots")
print("PASS: unique logs, exit status, unwritable log directory, history, counters and install-only reboot gate")

if "--joint" in sys.argv:
    main = (scripts / "pq_main.sh").read_text()
    functions = main[main.index("progress() {"):main.index("pq_abort() {")]
    functions += main[main.index("pq_step=0"):main.index('echo "PQ Patches rc.6')]
    for action, count in (("install", 6), ("restore", 3)):
        script = 'exec 3>&2; PQ_SCREEN=yes; sync() { :; }\n' + functions
        script += 'stage "Check"\n' * count
        result = subprocess.run(["/bin/ksh", "-c", script, action], text=True,
                                capture_output=True, check=True)
        expected = "".join(f"Step {i}  Check\n" for i in range(1, count+1))
        assert result.stdout == result.stderr == expected, result
    assert "/bin/date" not in functions
    failed = subprocess.run(["/bin/ksh", "-c", 'exec 3>&2; PQ_SCREEN=yes; '
                             'sync() { return 1; }; pq_abort() { exit 17; }\n'
                             + functions + 'stage "Check"\nstage "Next"'],
                            capture_output=True, text=True)
    assert failed.returncode == 17 and failed.stdout == failed.stderr == "Step 1  Check\n"
    print("PASS consecutive screen and log steps and abort on sync failure")
