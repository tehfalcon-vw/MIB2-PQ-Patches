# Regional build inputs

**For rc.5, use the [combined installer](combined/README.md) and [installation instructions](../README.md).** This directory contains the pinned intermediate wired build. The following instructions describe that intermediate build only. Do not install it in place of rc.5 or use it to remove rc.5.

## Intermediate wired build

Experimental wired projection for the exact Volkswagen PQ trains below. The rc.4 release remains US-only. Keep the preview and its inputs local. No new profile has been verified on physical hardware.

| Train | Profile | HMI | Touchscreen treatment |
|---|---|---|---|
| `MST2_EU_VW_PQ_P0478T` · 3G0919360JL | NAV | H29.319.93 | EU NAV dots and animation assets |
| `MST2_EU_VW_PQ_P0478T` · 3G0919360JL | PLUS | H29.319.93 | EU PLUS dots and animation assets |
| `MST2_CN_VW_PQ_P0478T` · 3G0919360JM | NAV | H29.319.93 | Factory resources checked and left in place |
| `MST2_RoA_VW_PQ_P0475T` | PLUS | H29.319.76 | RoA dots and animations. Stock background setting already enabled |
| `MST2_US_VW_PQ_P0478T` | NAV and PLUS | H29.319.93 | Original rc.4 payloads, including both US NAV configurations |

The supplied CN archive has no PLUS firmware and the supplied RoA archive has no NAV firmware. Both combinations remain blocked. Cluster guidance requires a compatible NavSD display. See the [feature descriptions](../README.md#features) for the intended cluster behavior.

## Identification and recovery

Diagnostics reads six native file fingerprints for the common libraries, SAL, CarPlay and Android Auto. Only a complete match selects a package. If the radio supplies a train, it must also agree. An unreadable train does not override a mismatch. The installer separately checks the HMI version, firmware list, service startup paths, SD manifest and resources. The offline build uses SHA-256. The radio uses the rc.4 CRC32 and length checks to detect mismatches and accidental damage.

Use a separate, fully prepared Toolbox card and the [existing precautions](../README.md#before-installing). Keep your recovery card and existing backups. Restore previous phone or cluster modifications using their own restore procedure first. Never combine the emergency markers with the installer.

For a controlled bench test, merge the preview ZIP into the Toolbox SD root. Keep `custom`, `toolbox`, `PQDots`, `PQPlus` and `PQRegions` together. Follow the [menu copy procedure](../README.md#install). Confirm the **PQ Patches preview** heading and run **Diagnostics v2** first. Check the saved report for the appropriate profile with `6/6`, the matching HMI and `END diagnose exit=0`. Stop on any discrepancy. Keep the logs under `PQ-Patches-Logs` local.

Install is permanent. Only a clean verified installation requests a restart. Use the same card and menu for Restore. EU NAV and CN NAV place bundle 58 before the stock data because their last line has no newline. The emergency guard checks the same layout. The existing two-file rc.4 emergency card remains the recovery trigger. CN omits the dots payload, state and dots recovery routine.

## WirelessBridge compatibility

The [combined installer](combined/README.md) adds joint installation and Bluetooth-aware removal for EU NAV, EU PLUS and CN NAV using the [compatibility prototype](wireless_lab/README.md). The original wired preview below remains a separate package. Live wireless projection remains unverified.

The [WirelessBridge revision tested](https://github.com/kkrvch/mib-std2-wirelessbridge/tree/8fd6e41cac36e3b1757bd70cc677c391169a5399) provides wireless Android Auto. Its firmware resolver produced the following results on the local files.

| Profile | Stock | With the PQ Android Auto receiver |
|---|---|---|
| EU NAV | Accepted | Unverified GAL implementation |
| EU PLUS | Unknown WirelessAdapter and SAL pair | Same rejection |
| CN NAV | Unverified GAL implementation | Same rejection |

WirelessBridge selects an alternate service configuration at startup. The two installers cannot assume ownership of each other's startup and recovery changes. The wired preview excludes WirelessBridge and blocks installation if its state directory, startup marker or firewall markers are present. Restore remains available for an owned PQ installation. Do not stack the packages. US and RoA have no wireless payload.

## Rebuild offline

Place the original rc.4 combined ZIP beside the repository directory. Use the three original archives, Python 3, 7zz and the local MIBLab PQ backend on macOS. Run in a network-denied sandbox from an empty scratch directory. Point `REGIONS` at this directory.

```sh
python3 -B "$REGIONS/prepare.py" "$HOME/Downloads"
python3 "$REGIONS/test.py"
python3 "$REGIONS/recovery_test.py"
python3 "$REGIONS/recovery_test.py" --gzip
```

The build checks 24 input packages, the original and patched files for 19 binary deltas and all 121 ZIP entries. The overlay contains the actual GreenMenu scripts and per-profile recovery blocks. Build output is `preview.zip`. The host tests exercise 235 selector cases, bundle removal, corrupt backups and both fingerprint methods. The separate `wireless_test.py` uses a local checkout and extracted WirelessBridge inputs in the test workspace.

## Emulator scope

The MIBLab harness uses the existing NAV and PLUS QNX guests seeded with regional files. It copies the menu through Toolbox, checks a busy lock, runs diagnostics, installs, verifies one restart request, runs diagnostics again and restores. It compares CPU configuration, HMI startup, bundle registration, configuration and four skin files against their original bytes. CN also checks the five resource files immediately after installation.

The guest uses writable QNX4 storage, simulated QNX6 remounts and a restart recorder. This tests the installer. Physical reboot, power interruption, emergency boot, visual rendering, phone pairing and instrument-cluster behavior require separate validation. Do not treat a passing installer run as clearance for production use.

To repeat the QNX tests, set B to the local fixture directory containing the prepared Toolbox tree under `r4test/sd`. From a new subdirectory of the completed build directory run the following with the existing offline MIBLab host setup.

```sh
for profile in EU-nav EU-plus CN-nav RoA-plus
do
  bash "$REGIONS/miblab/go" "$profile" > "$profile.log" 2>&1 || exit 1
  python3 "$REGIONS/miblab/validate.py" "$profile" || exit 1
done
```

The guest sees the selected regional payload and common installer files to fit the emulated disk. The separate selector tests use all six profiles. Keep all test evidence local.
