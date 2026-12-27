"""Verify ordered guest evidence from the regional installer harness."""
from pathlib import Path
import sys

for key in sys.argv[1:]:
    assert key in ('CN-nav','EU-nav','EU-plus','RoA-plus')
    log = Path(key,'console.txt').read_text(errors='replace')
    assert 'Denied both network probes' in Path(key+'.log').read_text()
    order = ['TEST-COPY-EXACT','STOP Install or Restore lock exists','TEST-install-EXIT-1',
             'TEST-BUSY-SAFE','TEST-diagnose-EXIT-0','TEST-WORKER-EXACT',
             'TEST-REBOOT-REQUEST','TEST-install-EXIT-0','TEST-INSTALL-UNLOCKED',
             'TEST-diagnose-EXIT-0','TEST-restore-EXIT-0','TEST-RESTORE-UNLOCKED',
             'TEST-RESTORE-EXACT','TEST-EXIT-0','LABFS-CLOSED']
    offset = 0
    for item in order:
        offset = log.index(item,offset)+len(item)
    assert log.count('TEST-REBOOT-REQUEST') == 1
    assert f'Selected {key}' in log
    assert f'Native profile={key}' in log
    if key == 'CN-nav':
        assert 'TEST-CN-NATIVE' in log and 'CN dots install OK' not in log
    else:
        assert 'CN dots install OK' in log and 'CN dots restore OK' in log
    print(key, 'PASS lock, diagnostics, install, one restart request, diagnostics, exact restore')
