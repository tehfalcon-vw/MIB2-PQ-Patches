"""Test the actual installer lock in a temporary directory without loading radio code."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

scripts = Path(__file__).resolve().parents[1] / "SD/custom/greenmenu/scripts"
worker = (scripts / "pq_main.sh").read_text()
start = worker.index("lock=/tsd/var/pq-patches.lock")
end = worker.index('[ "$variant" != PLUS ]', start)
fragment = worker[start:end].replace("lock=/tsd/var/", "lock=./")
assert "MCN_TMP" not in fragment
prefix = """
pq_abort() { echo "STOP $*"; exit 1; }
sync() { :; }
mcn_mount_ro() { return 0; }
"""
with TemporaryDirectory() as tmp:
    lock = Path(tmp) / "pq-patches.lock"

    def run(code, expected):
        result = subprocess.run(["/bin/ksh", "-c", prefix + fragment + code],
                                cwd=tmp, capture_output=True, text=True)
        assert result.returncode == expected, result
        return result.stdout

    lock.mkdir()
    sentinel = lock / "compare"
    sentinel.write_text("other running task")
    assert "lock exists" in run("exit 99", 1)
    assert sentinel.read_text() == "other running task"
    sentinel.unlink()
    lock.rmdir()
    lock.write_text("unexpected file")
    assert "Cannot create" in run("exit 99", 1)
    assert lock.read_text() == "unexpected file"
    lock.unlink()
    for code, rc in [('exit 7', 7), ('trap - EXIT; finish', 0), ('kill -TERM $$', 1)]:
        run('echo test > "$lock/compare" || exit 9\n' + code, rc)
        assert not lock.exists()
    run('sync() { return 1; }\ntrap - EXIT; finish', 1)
    assert not lock.exists()
print("PASS: occupied lock, storage conflict, normal cleanup, error, signal and sync failure")
