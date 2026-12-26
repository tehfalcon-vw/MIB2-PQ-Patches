# Validation for 1.0.0-rc.4

The only hardware reference is one Volkswagen US PQ Technisat/Preh NAV unit running `MST2_US_VW_PQ_P0478T`, HMI `H29.319.93`, `skin1`. The earlier R4 boot and profile 2 dots installation were reported successful on that radio. Profile 1 has no physical test result. The complete 1.0.0-rc.4 workflow has no physical radio test result yet.

| CN dots profile | Original configurationmanager.res | Installed | Simulated dots recovery |
|---|---|---|---|
| NAV 1 | 5aa97b9ec8250100 | 3be02ff736260100 | POSIX cksum |
| NAV 2 | 0640658fc8250100 | 670931e636260100 | gzip trailer |
| PLUS 1 (experimental) | 66e94490ca020100 | 138e632a38030100 | POSIX cksum and gzip trailer |

These are the unit's little-endian CRC32 and byte-length pairs. The package uses SHA-256 separately for offline integrity checks. No firmware version is selected by file size alone.

## MIBLab PQ 1.3

Toolbox copied the rc.4 scripts in three isolated QNX sessions using the combined release ZIP. They covered NAV profile 1, NAV with the alternate profile 2 configuration fixture, and PLUS profile 1. Each run compared the installer worker to the packaged script before Install. Each refused an occupied lock without deleting it or requesting a restart. After the test removed its lock, Diagnostics passed, installation released its own lock, the test helper recorded one restart request and post-install Diagnostics verified registration and installed files. Restore released its lock and returned three startup files and five resource files to their original bytes in all three sessions.

MIBLab used a writable QNX4 test disk. The test simulated the QNX6 remount operations in the shared helper and recorded restart requests in place of physical resets. The tests invoked menu scripts through the guest shell. They did not exercise real phone links, animation playback, physical restarts or the emergency boot path.

## Passed on NAV and PLUS host fixtures

- Read-only preflight, permanent installation, installed-file diagnostics, AA override and enabled flag.
- Unknown configuration and corrupted receiver rejected. Second installation refused.
- Later cpu.conf edit preserved and restore refused. Normal restore returned the startup, skin and configuration files to their exact original bytes.
- Simulated dots emergency routine followed by normal cleanup. The second fixture also exercised an existing runHMI.sh.bak.
- Forced failure at the second dots file swap rolled back to the original resources and startup files.

Tests used host ksh with redirected paths, simulated remounts and sync, and local firmware fixtures in a network-denied sandbox. Neither target libraries nor the HMI were launched. The complete radio boot sequence, QNX timing and storage behavior, power interruption, USB phone behavior and in-car emergency recovery remain unverified.

Before tagging a stable version, test all three profiles on compatible hardware. Record the diagnostic result before install, after two cold boots without the SD, and after restore. Check phone handoff, route cancellation, media metadata, factory navigation, radio fallback and dots transitions. Validate emergency recovery on a recoverable bench unit. Keep device-specific data out of the repo.

## Conflict detection and automatic restart

Synthetic NAV and PLUS checks cover changed Android Auto and CarPlay libraries, modified SAL service startup, known patch names in active and backup scripts, and comments. The host tests replace the Toolbox reboot helper with a counter. A clean verified install should request exactly one restart. Nonzero exits, missing confirmation, warnings, stderr, failed sync, missing reboot helper, Diagnostics and Restore must never request one. The physical restart and Green Menu rendering remain untested.

## Diagnostics v2

The combined installer tests used both firmware trees from the same update. PLUS checks the actual MIBHMI.jxe fingerprint `9e2bce8ea0fd7c02`. The six distinguishing runtime files select the variant before the HMI and resource checks. Known conflicting trains stop selection. If the train is unreadable, fingerprint checks still apply. Verify the train manually in Service Mode.

The logging tests use a stub worker. They cover repeated timestamps, read-only collection, startup history, failed installation, rollback and restore. The SD logs use only the radio clock and a collision counter. Simulated host tests do not establish how quickly a physical SD card flushes data during a power interruption.

Run the host-only logging tests on macOS with the following command from the repo root. They stub the worker, card and clock, and do not load radio binaries.

```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 tests/diagnostics.py
sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 tests/selection.py
sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 tests/conflicts.py
sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 tests/locking.py
```
