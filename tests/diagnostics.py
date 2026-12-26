"""Host-only smoke tests. Run with macOS sandbox-exec and networking disabled."""
import socket
import subprocess
import tempfile
from pathlib import Path

with socket.socket() as check:
    if check.connect_ex(("127.0.0.1", 9)) != 1:
        raise SystemExit("Run in a network-denied sandbox (see VALIDATION.md).")

scripts = Path(__file__).resolve().parents[1] / "SD/custom/greenmenu/scripts"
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
print("PASS: unique logs, exit status, unwritable log directory, history and counters")
