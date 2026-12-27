"""Check guest evidence from a single local matrix directory."""
import sys
from pathlib import Path
profiles=['EU-nav','EU-plus','CN-nav','RoA-plus','US-nav','US-nav-alt','US-plus']
for key in sys.argv[1:] or profiles:
    if key not in profiles:raise ValueError(key)
    log=Path(key,'console.txt').read_text(errors='replace')
    if 'Denied both network probes' not in Path(key+'.log').read_text():raise ValueError('Isolation '+key)
    steps=['TEST-COPY-EXACT','STOP Install or Restore lock exists','TEST-install-EXIT-1',
           'TEST-BUSY-SAFE','TEST-diagnose-EXIT-0','TEST-WORKER-EXACT']
    wireless=key.startswith(('CN-','EU-'))
    if wireless:steps+=['TEST-install-EXIT-1','TEST-JOINT-ROLLBACK']
    steps+=['TEST-REBOOT-REQUEST','TEST-install-EXIT-0','TEST-INSTALL-UNLOCKED','TEST-diagnose-EXIT-0']
    if wireless:
        steps+=['TEST-NORMAL-BOOT','TEST-restore-EXIT-2','TEST-RECOVERY-BOOT',
                'TEST-restore-EXIT-1','TEST-REFUSED-BAD-RECEIPT',
                'TEST-restore-EXIT-1','TEST-PRESERVED-EDIT']
    steps+=['TEST-restore-EXIT-0']
    if wireless:steps+=['TEST-WIRELESS-EXACT']
    steps+=['TEST-RESTORE-UNLOCKED','TEST-RESTORE-EXACT','TEST-EXIT-0','LABFS-CLOSED','HMI-END']
    pos=0
    for step in steps:
        pos=log.find(step,pos)
        if pos<0:raise ValueError(key+' missing '+step)
        pos+=len(step)
    expected=key.removesuffix('-alt')
    for message in ('PASS '+expected+' ready for Install.', 'PASS '+expected+' installed files verified.',
                    'Uninstall complete. Restart the radio manually.', 'Identifying region and NAV or PLUS.'):
        if message not in log:raise ValueError(key+' missing '+message)
    if log.count('TEST-REBOOT-REQUEST')!=1 or 'Selected '+expected not in log:raise ValueError(key)
    if wireless:
        for marker in ('NEXT Restart manually, then select Uninstall again.', 'WirelessBridge mode normal','Bluetooth recovery receipt verified','Remount failed. Check rollback.'):
            if marker not in log:raise ValueError(key+' missing '+marker)
    elif 'WirelessBridge mode' in log:raise ValueError(key+' unexpected wireless')
    if key=='CN-nav':
        if 'TEST-CN-NATIVE' not in log or 'CN dots install OK' in log:raise ValueError(key)
    elif 'CN dots install OK' not in log or 'CN dots restore OK' not in log:raise ValueError(key)
    print(key,'PASS', 'joint recovery' if wireless else 'wired only', 'and exact restore')
