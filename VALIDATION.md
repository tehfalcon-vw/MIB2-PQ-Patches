# Validation for 1.0.0-rc.1

The only hardware reference is one Volkswagen US PQ Technisat/Preh NAV unit running `MST2_US_VW_PQ_P0478T`, HMI `H29.319.93`, `skin1`. The earlier R4 boot and profile 2 dots installation were reported successful on that radio. Profile 1 has host coverage only. The complete 1.0.0-rc.1 workflow has no physical radio test result yet.

| CN dots profile | Original configurationmanager.res | Installed | Simulated dots recovery |
|---|---|---|---|
| 1 | 5aa97b9ec8250100 | 3be02ff736260100 | POSIX cksum |
| 2 | 0640658fc8250100 | 670931e636260100 | gzip trailer |

These are the unit's little-endian CRC32 and byte-length pairs. The package uses SHA-256 separately for offline integrity checks. No firmware version is selected by file size alone.

## Passed on both host fixtures

- Read-only preflight, permanent installation, installed-file diagnostics, AA override and enabled flag.
- Unknown configuration and corrupted receiver rejected. Second installation refused.
- Later cpu.conf edit preserved and restore refused. Normal restore returned the startup, skin and configuration files to their exact original bytes.
- Simulated dots emergency routine followed by normal cleanup. The second fixture also exercised an existing runHMI.sh.bak.
- Forced failure at the second dots file swap rolled back to the original resources and startup files.

Tests used host ksh with redirected paths, simulated remounts and sync, and local firmware fixtures in a network-denied sandbox. Neither target libraries nor the HMI were launched. The complete radio boot sequence, QNX timing and storage behavior, power interruption, USB phone behavior and in-car emergency recovery remain unverified.

Before tagging a stable version, test both profiles on compatible hardware. Record the diagnostic result before install, after two cold boots without the SD, and after restore. Check phone handoff, route cancellation, media metadata, factory navigation, radio fallback and dots transitions. Validate emergency recovery on a recoverable bench unit. Keep device-specific data out of the repo.

## Diagnostics v2

The 0478T package contains separate NAV and PLUS trees. The PLUS host fixture uses the six distinguishing native files from cpuplus, its startup configuration and its skin1 resources. The test uses a placeholder for the PLUS Java image. Detection relies on all six native fingerprints. The image value is reported separately and never authorizes PLUS installation. No PLUS phone integration or skin patch has been verified.

The test exercises repeated timestamps, partial compatibility, read-only collection, startup history, failed installation, rollback, restore and rejection of the PLUS runtime. The SD logs use only the radio clock and a collision counter. Simulated host tests do not establish how quickly a physical SD card flushes data during a power interruption.

Run the host-only logging tests on macOS with the following command from the repo root. They stub the worker, card and clock, and do not load radio binaries.

```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 tests/diagnostics.py
```
