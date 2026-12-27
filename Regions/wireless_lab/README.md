# WirelessBridge and PQ Patches compatibility lab

**Emulator only.** This is a local compatibility prototype for wired preview build `308fe8b321ba2718457406f6866c213e094cef530cfe56cddf2bbafeae168d06` and [WirelessBridge 8fd6e41](https://github.com/kkrvch/mib-std2-wirelessbridge/tree/8fd6e41cac36e3b1757bd70cc677c391169a5399). Keep the existing installer and WirelessBridge separate on real radios. The stock WirelessBridge installer does not understand this fixture's boot selection, recovery configuration or ownership records.

| Firmware | Hardware profile | MIBLab compatibility probe |
|---|---|---|
| MST2_EU_VW_PQ_P0478T | NAV | Passed |
| MST2_EU_VW_PQ_P0478T | PLUS | Passed, experimental profile |
| MST2_CN_VW_PQ_P0478T | NAV | Passed |

CN PLUS was absent from the supplied archive. US and RoA are excluded.

## What changed

- The upstream firmware resolver rejected the entire modified GAL receiver. The lab makes a separate set of exact-hash profiles for the supplied stock files and for the PQ receiver. The original resolver runs against each set. Each regional receiver retains the entire 1,024-byte reader function and its address, copy relocation and resolved reader layout. Upstream ABI, call-target and service-image checks still run. This is a local extension of the supported inputs, without upstream approval.
- The EU PLUS profile maps the NAV interfaces by ELF section. The lab compares all 186 exported WirelessAdapter functions and 432 SAL functions by name, section-relative position and size, checks the first 64 bytes of internal function entries and verifies the upstream hook targets. These checks cannot prove every internal object layout matches.
- The alternate service configuration starts from the output of the actual PQ configuration generator. This preserves the GAL search order and SAL preload. Normal wireless selection requires the expected PQ ownership, configuration and library bytes. Recovery uses a separate configuration built from stock. The fixture has no device installer or deployable release manifest.

## What the tests cover

Network-denied ARM QNX guests ran the selection code from the generated startup files and the one-use SAL wrapper. Each guest loaded the real PQ GAL library, checked its protocol instruction, resolved the preloaded PQ symbol, installed the WirelessBridge reader guard twice and exercised ordinary copy and simulated allocation failure. Transport tests used in-memory endpoints and checked USB ownership, bidirectional data and EOF. Each guest refused normal wireless startup when PQ was disabled or installing, SAL was disabled, an emergency marker was present, or ownership, CPU configuration, receiver or preload differed. The recovery simulation verified a WA-only permit and a configuration independent of PQ.

The wrapper ran an ARM probe in place of the SAL application. The full WA, SAL and recovery images were built and statically checked. No phone, live Bluetooth UUIDs, real Wi-Fi access point, live TCP session or cluster output was tested. The fixture alone has no installer. The [combined build](../combined/README.md) adds coordinated installation and removal. Production use requires a coordinated installer and rollback with real-unit testing of pairing, USB fallback, navigation, repeated boots and Bluetooth restoration.

## Local replay

Use a fresh child of the prepared regions workspace. Copy this directory there, enter the copy and run `bash replay` from the existing offline work environment. The runner uses the local `wb/env`, pinned input tree, upstream checkout, regional stock directories, preview ZIP, LLVM toolchain, MIBLab PQ and Toolbox fixtures. It refuses changed inputs. Keep the inputs, build products and guest logs local. Check the three ordered results from `python3 verify.py evidence`.
