# Regional aftermarket camera port

This is an opt-in install action for a low rear camera powered only in
reverse, on a car **without parking sensors**. The installer can identify
the radio. It cannot determine what sensors are in the car. The patch
requests closure of the native camera view on a valid transition out of
reverse. From first reverse selection the ParkPilot notification can be
muted for the rest of the ignition cycle, **including genuine failures**.
A missing video signal may leave a blank view. Keep standard PQ Patches
for cars with parking assistance or if equipment is uncertain.

## Choosing the camera option

Use the complete train and Nav or Plus designation. Versions such as
0478 alone are ambiguous. The Combined installer detects the profile. Its standard action keeps the stock camera behavior.

| Profile | Exact train | HMI | Android Auto |
| --- | --- | --- | --- |
| US-nav | MST2_US_VW_PQ_P0478T | H29.319.93 | Wired |
| US-plus | MST2_US_VW_PQ_P0478T | H29.319.93 | Wired |
| EU-nav | MST2_EU_VW_PQ_P0478T | H29.319.93 | Wireless beta |
| EU-plus | MST2_EU_VW_PQ_P0478T | H29.319.93 | Wireless beta |

CN and RoA are excluded from the camera action. Use standard PQ Patches for those regions.

This is the **whole rc.6 feature set** for the selected radio. Never
stack it on an installed copy. Retain the exact card and backups for
restore. Changing back to the standard option requires full removal
with the original matching installer. Preserve existing backups and stop
on any warning or mismatch. Keep the emergency card described in the
[base instructions](../README.md). Plus still requires a NavSD cluster.
Both EU variants retain the two-stage Wireless AA recovery boot. A request to
restart for Bluetooth recovery is only the first step. Wait for restore
completion before changing cards. No physical recovery was tested here.

## Reproducing the checks

Run from the patches directory with JDK 21, 7zz, Python 3.11+ and the
camera-enabled MIBLab build. Keep inputs, scratch profiles and evidence
local in a sandbox denying all networking. Check network denial before
each run. Use a fresh process for each profile. Run HMI boots individually
to avoid watchdog timeouts under load.

Use `combined=joint.zip` for the intermediate base and `release=Combined.zip` for the final installer.

- `python3 -B Camera/test_regional.py "$combined"` checks the original
  rc.6 ZIP digest, manifest and boot pins, owner files, unchanged base
  classes, menu differences, profile and train gates.
- `python3 -B Camera/regional_restore.py ../source "$resources" "$combined" "$toolbox" "$downloads"`
  tests registration, rejection of a changed original, damaged JAR
  detection and byte-exact removal in one QNX6 guest.
- `python3 -B Camera/regional_bench.py "$combined" "$resources" "$profile" "$downloads"`
  runs the selected J9 and HMI on the matching US board variant with
  a local 25-byte PQ_CAMERA_CODING hex value and LVDS adaptation. It injects two reverse
  cycles, one with a simulated failure, then clears the fault.
- `python3 -B Camera/regional_transaction.py ../source "$resources" "$release" "$toolbox" "$downloads" "$profile"`
  tests the camera choice by default. Append `--standard` to test the standard path. It uses the public Toolbox 1.5.1 menu copier and a disposable QNX6 disk.
  It seeds stock files, reports the selected train through a synthetic
  vault and counts reboot requests. The wireless test models the
  Bluetooth recovery receipt. It does not run a physical controller.

The tests cover separate HMI and installer paths. They do not prove
native vehicle timing, power-loss recovery, or compatibility with other
trains. A successful file check alone does not qualify a build.

## Validation results

The final RC6 Combined ZIP passed five disposable QNX6 runs with
Toolbox 1.5.1. US Nav, US Plus, EU Nav and EU Plus used the optional
camera entry. US Plus also ran the standard entry on a separate disk.
All five verified the copied menu, busy-lock refusal, matching JAR,
registration, one restart request, post-install diagnostics and byte-exact
restoration. The US runs exercised emergency unload. Both EU runs rejected
a mismatched recovery receipt and restored startup and firewall files with
the modeled valid receipt. The console harness repeats lines when it tails
progress logs. First occurrences ran from 1 to 6 for install and 1 to 3 for
final restore. The host test checked exact output without the log monitor.

The four camera JARs, manifests and registration blocks matched the
earlier beta payloads byte for byte. See [US Nav testing](VALIDATION.md).

US Plus and both EU variants passed the two-cycle camera check, with
gear-only closure, a second closure with an injected fault, and active
then cleared VPS state. These HMI results are from the earlier beta payloads. No additional
regional radio has been physically tested. Installer tests use the
selected stock resources, not a sweep of every alternate skin.

For the published package use the [combined build](../Regions/combined/README.md#rebuild-the-installer). The separate regional candidates are intermediate test fixtures. No per-profile installer ZIP is needed.
