# Combined WirelessBridge validation

## RC6 single installer

The Combined ZIP contains 265 verified entries. Its SHA-256 is
`3aa94fd63f16349c147eb7202a9b3ac8a280374fce8dd1be515e1a06b6f7a509`.
The two-marker Emergency ZIP has SHA-256
`28618fed6ce396420889ca6ab1fc2ae1c46fece0e139acd2b3f47d7385ce0bda`.

Host checks verified the menu choices, automatic selection from the saved
owner on diagnostics and restore, missing or linked camera folder refusal,
and camera refusal for CN, RoA and unknown profiles. The recorder and
progress tests checked both output streams, a counter reset per action and
an immediate stop on sync failure. An early candidate rolled back when the
screen helper expected the standard startup block on a camera installation.
The helper now checks the exact block for the selected profile and recorded
owner. The standard checks remain in effect for every other installation.

[Camera validation](../../Camera/REGIONAL.md) distinguishes HMI testing from
installer testing. No RC6 hardware, live Bluetooth recovery or power-loss
testing has been performed.

## Earlier RC5 coverage

PQ Patches 1.0.0-rc.5 prerelease. This records installer behavior on seeded QNX guests. Real wireless projection and real Bluetooth restoration remain unverified.

## Evidence

The combined archive contains 176 verified entries. Its SHA-256 is `c055ea2812e49200ed0261b6a0e7aa99daa8acc0855be4766cae36bad617f9fa`. A fresh offline rebuild from the firmware archives, rc.4 base and checked-in patch data matched byte for byte. The separate two-marker emergency card has SHA-256 `038e705de4835c3453ec3279e7521babf5a41e98fbe704182459318ff7de9b70`. All guest runs used verified network denial.

Each guest received the relevant subset of the combined card. The US NAV alternate case uses the second configuration in the lab harness. The simulator records restart requests, substitutes QNX4 storage and remount calls, and executes the selected startup block separately. The evidence comes from ordered guest assertions ending with a successful test exit and filesystem close. The general MIBLab desktop health summary does not establish an HMI boot in this harness.

All seven cases checked the occupied lock, initial diagnostics, install, exactly one restart request, installed diagnostics, removal and original file bytes. EU NAV, EU PLUS and CN NAV also checked rollback after an injected remount failure following publication, normal and recovery configuration selection, refusal of a wrong receipt, preservation of a later firewall edit and exact restoration of startup and both firewall files. The harness simulates the Bluetooth callback and consumes its permit. CN verified all five factory resources stayed unchanged.

The separate ARM probes used the packaged receiver, SAL preload and compatibility guard, with simulated transport endpoints and a stand-in for the SAL application. Host tests additionally checked damaged SD files, partial publication, symlink rejection and outstanding recovery permits. Firmware selection used the rc.5 selector with 235 regression cases.

## Additional recovery and diagnostic tests

- The offline emergency guard tests exercised both fingerprint methods on all six profiles and both US NAV configurations. They checked exact bundle removal, refused damaged resource backups and verified restored resource bytes. CN has no dots restore step.
- Synthetic phone conflicts covered modified SAL, Android Auto and CarPlay libraries, third-party startup entries and service-path edits. The selector tests also checked component names reported for missing files.
- Log tests exercised repeated timestamps, unwritable storage, interrupted or noisy success output, failed sync, unavailable restart helper, pending Bluetooth recovery and guard history. Only clean Install completion can request a restart.

## Limits

No physical rc.5 unit was tested. This harness cannot establish safe behavior after a physical power interruption or verify actual QNX6 mounts, the complete startup sequence, emergency SD detection timing, the vehicle cluster, active firewall policy, Bluetooth UUID restoration, Wi-Fi pairing or a real phone session. The US alternate configuration is a constructed fixture. EU PLUS wireless porting assumes compatible internal object layouts. A boot failure before the startup guard runs can require independent recovery.

## Ordered results

```text
EU-nav PASS joint recovery and exact restore
EU-plus PASS joint recovery and exact restore
CN-nav PASS joint recovery and exact restore
RoA-plus PASS wired only and exact restore
US-nav PASS wired only and exact restore
US-nav-alt PASS wired only and exact restore
US-plus PASS wired only and exact restore
EU-nav PASS 8 stops, config, GAL, guard, simulated transport, SAL wrapper and recovery selection
EU-plus PASS 8 stops, config, GAL, guard, simulated transport, SAL wrapper and recovery selection
CN-nav PASS 8 stops, config, GAL, guard, simulated transport, SAL wrapper and recovery selection
```

### Post-rc.5 US Nav reboot check

The original rc.5 recorder blocked a restart after a verified US Nav install
because QNX logged paired awk signal registrations to stderr. Post-install
diagnostics passed. The source recorder now accepts only complete pairs
matching the observed libsigsevfix format and addresses, after a successful
US Nav worker result. The original bytes stay in install.stderr. Any extra
output, partial pair, or other profile retains the stderr veto. The success
marker, warning scan, log sync and reboot helper checks still apply.

Run tests/diagnostics.py --joint under network denial. The 264-line input
is reconstructed from the observed pattern. The archived rc.5 pins and
existing installer cards remain unchanged. Keep the matching card for
Restore. No reinstall is needed for a working unit.
