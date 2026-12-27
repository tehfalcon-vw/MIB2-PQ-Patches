# Regional preview validation · 27 December 2026

Installer SHA-256 `308fe8b321ba2718457406f6866c213e094cef530cfe56cddf2bbafeae168d06`

| MIBLab guest | Busy lock refused | Diagnostics before and after | Install | Restart requests | Restore compared to stock |
|---|---|---|---|---|---|
| EU NAV 0478T | Yes | Pass | Pass | 1 | 8/8 exact |
| EU PLUS 0478T | Yes | Pass | Pass | 1 | 8/8 exact |
| CN NAV 0478T | Yes | Pass | Pass | 1 | 8/8 exact |
| RoA PLUS 0475T | Yes | Pass | Pass | 1 | 8/8 exact |

Each guest ran the Toolbox menu copy, installer, diagnostics and restore scripts under network isolation. Only the selected regional payload and shared scripts were staged per guest. The PLUS runs used the same PLUS payloads and worker as the final ZIP. The final NAV emergency block correction changed two NAV manifest and guard constants in the common selector. The final ZIP passed all 235 host selector cases and the six-profile phone conflict tests. A clean rebuild from the supplied archives matched byte for byte.

The first EU and CN NAV test detected an unterminated stock bundle file and rolled back. The revised registration and recovery routines preserve the last stock line. After CN installation, configuration and all four skin files remained unchanged. Separate host shell tests verified emergency bundle removal, rejected damaged dots backups and restored the five resource files with both fingerprint methods.

These are installer tests using MIBLab QNX guests with regional stock files, simulated remounts and recorded restart requests. The existing US profiles were regression-tested on the host. The preview has no hardware validation. No test established live phone projection, rendered dots, instrument-cluster output, a physical restart, recovery after power loss or wireless operation.

WirelessBridge was excluded. Upstream revision 8fd6e41 rejected every combined receiver or service pair. Do not install it alongside this preview.
