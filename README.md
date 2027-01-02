# PQ Patches

**1.0.0-rc.9 · Experimental prerelease for Volkswagen MIB2 Standard PQ (Technisat/Preh)**

[Combined installer](https://github.com/tehfalcon-vw/MIB2-PQ-Patches/releases/download/v1.0.0-rc.9/PQ-Patches-1.0.0-rc.9-Combined.zip) · [Emergency card](https://github.com/tehfalcon-vw/MIB2-PQ-Patches/releases/download/v1.0.0-rc.9/PQ-Patches-1.0.0-rc.9-Emergency.zip) · [Checksums](https://github.com/tehfalcon-vw/MIB2-PQ-Patches/releases/download/v1.0.0-rc.9/SHA256SUMS.txt) · [Uninstall and recovery](#uninstall-and-recovery)

**Toolbox prerequisite** — Install [MIB STD2 Toolbox](https://github.com/olli991/mib-std2-pq-zr-toolbox) on the radio first. Start with a FAT32 SD card already prepared with Toolbox, then add PQ Patches to that card. The installer card must have a `toolbox/` folder at its root. PQ Patches includes only a detection file in that folder.

> [!WARNING]
> **Remove existing CarPlay, Android Auto, Bluetooth and skin patches first.** This includes AAtoKombi, standalone WirelessBridge, Bluetooth cover art and custom skins. The checks cannot detect every modification, especially Bluetooth module changes. A pass cannot establish that the module is stock. Before copying the new menu or installing PQ Patches, use the previous patch’s own uninstall or restore procedure to return affected files to stock. Keep the original recovery card and backups. For an earlier PQ Patches release or switching install options, see [existing installations](#existing-installations). If you cannot confirm a clean restore, stop before installing.

## Choose an install option

One **Combined** ZIP contains all four choices. After Diagnostics, select **one** menu entry. Each installs the full patch set for the detected radio and requests a restart on success.

| Menu entry | When to choose it |
|---|---|
| **Install standard - keep factory camera** | All six profiles. Keeps the factory camera behavior and warnings. Choose this for CN, RoA, cars with parking assistance or if unsure. |
| **Install + camera fix (mutes ParkPilot)** | US or EU P0478T NAV and PLUS only. The menu is shared. Unsupported profiles refuse this choice before installation. |
| **Install + LegacyPQ (Mk5 Red MFD, keep camera)** | All six profiles (US/EU/CN P0478T, RoA P0475T). Adds Mk5 Red MFD DDP cluster support (factory + wired CarPlay/Android Auto), dimmer wheel fix, and MFL Up/Down seek on Audio & Nav pages. Hardware-verified on US P0478T NAV; other profiles M30-verified. |
| **Install + camera fix + LegacyPQ (Mk5 Red MFD)** | US or EU P0478T NAV and PLUS only. Installs both the aftermarket camera fix and LegacyPQ together. |

> [!WARNING]
> Only use the camera option with a low rear camera powered in reverse and **no parking sensors or parking assistance**. It requests immediate closure of the native view when leaving reverse. From the first reverse selection it can mute **genuine ParkPilot failures** for the ignition cycle. A lost feed can leave a blank screen. The installer checks firmware, not vehicle equipment. It does not change coding or camera power.

RC9+ supports safe in-place upgrades and option switching without uninstalling first; see [existing installations](#existing-installations) and [camera testing and limitations](Camera/REGIONAL.md).

## Features

PQ Patches adds phone navigation and music information to the display between the gauges, the native Vehicle menu with Sport Monitor & Offroad gauges, new transitions on the radio touchscreen, optional aftermarket rear camera handling, and optional Mk5 Red MFD / legacy PQ CAN integration.

| Feature | What you’ll see |
|---|---|
| **CarPlay navigation** | Turn arrows, the street name and distance to the next turn on a compatible instrument cluster. An approach bar counts down as you near the turn. |
| **Android Auto navigation** | Turn-by-turn arrows and distance to the next maneuver in the cluster’s Navigation view. The map stays on the radio touchscreen. |
| **CarPlay and Android Auto music** | The cluster’s Audio view shows the track title, artist and album when the phone app provides them. |
| **Vehicle menu, Sport Monitor & Offroad (standard)** | Adds the native **Vehicle** icon to both Carousel and Grid Home Screens and unlocks **Sport (Performance Monitor + Lap timer)**, **Offroad information**, and **Driving data** without VCDS coding or SWaP FEC. Includes passive live PQ35/46 Infotainment CAN telemetry for **Coolant Temp** (`0x35B`, °C/°F unit-aware, ≥ 50 °C / 120 °F), **Steering Angle** (`0x3C3`), and **Oil Temp** (`0x555` ECU support dependent). Driving Data & Think Blue requires B&W or Color/3D instrument cluster with 0500+ software version) |
| **CN dots** | Animated dots and screen transitions adapted from Chinese-market MIB2 units appear as you switch between supported radio screens. |
| **Wireless Android Auto** | EU and CN use a modified [WirelessBridge](https://github.com/kkrvch/mib-std2-wirelessbridge/tree/8fd6e41cac36e3b1757bd70cc677c391169a5399) to connect through Bluetooth and the radio’s native Wi-Fi hotspot. CarPlay remains wired. |
| **Aftermarket camera fix (optional)** | Immediately closes the native camera view when leaving reverse on US/EU P0478T units fitted with a reverse-powered aftermarket camera and no ParkPilot. |
| **LegacyPQ — Mk5 Red MFD, dimmer & MFL (optional)** | Eliminates the external CAN bridge on Mk5 / legacy PQ cars with a Red MFD (DDP cluster). Adds screen brightness & dimmer wheel scaling, MFL Up/Down seek on both Audio and Nav pages, and simultaneous switchable Red MFD Audio & Nav pages (factory Radio/Media/Nav plus wired CarPlay & Android Auto track info and 2-line street/distance + turn arrows). RAM-only M30 runtime hook (never modifies M30 flash). |
| **Safe in-place upgrades & option switching** | Upgrade directly from RC5+ to newer releases or switch options (e.g. add/remove camera fix or LegacyPQ) without uninstalling first. Verifies original factory backups before touching anything and keeps an atomic rollback snapshot. |
| **In-place patched `MIBHMI.jxe` compatibility** | Allows same-byte-size in-place `MIBHMI.jxe` patches (such as MIB2 Toolbox VIM/disclaimer patches or minor factory revisions) across all 6 profiles while keeping strict CRC32+size verification on all 9 native firmware binaries. |

![MIB2 main menu with Images selected against the blue CN dots background](docs/images/cn-dots.png)

Cluster features depend on your phone app and instrument cluster. PLUS needs a NavSD-capable cluster for arrows. A compass-only display may never show directions. The installer leaves the factory Android Auto receiver in place and loads an override on startup. It does not install Bluetooth album art. On EU and CN, WirelessBridge changes Bluetooth service advertisements, so uninstall includes a Bluetooth recovery boot.

## Firmware support and test status

Check the **full train** in Service Mode. These are the only supported combinations. The automatic selector compares six native components, checks the reported train when available, and verifies HMI and payload files. Every row requires `skin1`. There is no manual override.

| Exact train | Variant | HMI | CarPlay + wired AA cluster | Vehicle / Sport / Offroad + live CAN | Skin | Wireless AA | Camera fix (optional) | LegacyPQ (optional) |
|---|---|---|---|---|---|---|---|---|
| `MST2_US_VW_PQ_P0478T` | NAV | H29.319.93 | Both | Yes (hardware-verified) | CN dots, two stock configs | No | Yes | Yes (hardware-verified) |
| `MST2_US_VW_PQ_P0478T` | PLUS | H29.319.93 | Both | Yes (M30-verified) | CN dots | No | Yes | Yes (M30-verified) |
| `MST2_EU_VW_PQ_P0478T` | NAV | H29.319.93 | Both | Yes (M30-verified) | EU-specific CN dots | WirelessBridge | Yes | Yes (M30-verified) |
| `MST2_EU_VW_PQ_P0478T` | PLUS | H29.319.93 | Both | Yes (M30-verified) | EU-specific CN dots | WirelessBridge | Yes | Yes (M30-verified) |
| `MST2_CN_VW_PQ_P0478T` | NAV | H29.319.93 | Both | Yes (M30-verified) | Factory dots preserved | WirelessBridge | No | Yes (M30-verified) |
| `MST2_RoA_VW_PQ_P0475T` | PLUS | H29.319.76 | Both | Yes (M30-verified) | RoA-specific CN dots | No | No | Yes (M30-verified) |

All six profiles also support **in-place upgrades (RC5+ → RC9+)** and **same-size in-place patched `MIBHMI.jxe`** builds (e.g. MIB2 Toolbox VIM/disclaimer patches). CN PLUS and RoA NAV are unsupported (the supplied firmware packages did not contain those variants). Delphi, Harman, ZR, other regions and other trains are outside this release. **US P0478T NAV** (including CN dots, wired CarPlay cluster patches, Vehicle/Sport/Offroad with live Coolant Temp & Steering Angle, camera fix, and LegacyPQ on a Mk5 Red MFD) is hardware-verified on a real unit; **all other profiles (US PLUS, EU, CN, RoA) and WirelessBridge remain experimental** (emulation- and M30-verified). See [test scope and results](Regions/combined/VALIDATION.md).

## Existing installations

- **Upgrading from an earlier PQ Patches release (RC5+) or switching options** (for example, adding or removing the camera fix or LegacyPQ): RC9+ supports **safe in-place upgrades**. Copy the new menu to the unit, run **Diagnostics v3** to confirm `PASS … ready for In-Place Upgrade`, then select your desired **Install** option directly — your original factory backups on the radio are verified and preserved without needing to uninstall first.
- **Full removal**: use **Customization → PQ_Patches → Uninstall / Restore** with your current matching installer SD card (even after an in-place upgrade, the original factory backups are restored cleanly).
- **Third-party patches** (AAtoKombi, standalone WirelessBridge, Bluetooth cover art, custom skins): restore them to stock using their own uninstallers first.
- If you already have a working installation and do not need the new features or options, you can keep it as-is.

## Prepare two cards

1. **Installer** — Use a clean copy of your prepared FAT32 Toolbox SD, one per radio. Extract the **Combined** ZIP at the root. Merge matching folders, preserving the Toolbox files. On macOS avoid Replace. GitHub source archives and the legacy `SD/` tree are incomplete installers.
2. **Check the layout** — `toolbox/`, `custom/`, `PQPlus/`, `PQDots/`, `PQCamera/`, `PQLegacyPQ/`, `PQVehicleSport/` and `PQRegions/` must be side by side. Check for `custom/greenmenu/mst2-cluster-nav.esd`. Keep all regions together. Do not copy another radio’s backups.
3. **Emergency** — Extract only the **Emergency** ZIP onto a separate blank FAT32 card. Confirm both empty files are at the root, `mst2-cluster-nav-disable` and `pq0478-dots-restore`. Keep it out during normal use.
4. Verify the two ZIPs against the release checksums. Keep the installer, its logs and its backups together for the lifetime of the patch.

## Install

1. While parked with stable power, disconnect other Toolbox media. Insert the installer in SD1. In Green Engineering Menu open **MIB STD2 Toolbox → Customization → GreenMenu → Copy custom Green Engineering Menu screens and scripts to unit**. Wait for completion and reopen the menu.
2. Open **Customization → PQ_Patches**. Confirm **PQ Patches rc.9**. Choose **Diagnostics v3**. Check the region, variant and full train. Proceed only if the expected profile shows `PASS … ready for Install` (or `PASS … ready for In-Place Upgrade` on an existing PQ Patches unit) and the report ends with `END diagnose exit=0`. Confirm any previous third-party Bluetooth or skin changes have been removed.
3. Choose one of the four **Install** options once. [Check eligibility first](#choose-an-install-option). Numbering starts at Step 1 for each install or restore run. The screen shows profile checks, backups, service registration, skin checks and activation. Keep power and SD connected throughout. A clean, verified installation requests one restart. Diagnostics and Uninstall never restart automatically.
4. If the radio stays on, read the final lines and inspect `install.txt`. Do not force a restart, remove power or retry a write to clear a warning. If installation succeeds, test radio audio, factory navigation where available, both wired phone modes, navigation guidance, music and a second startup without the installer card.
5. **EU and CN** — Enable the radio’s native Wi-Fi hotspot in access point only mode. Pair the phone via Bluetooth with USB disconnected. Check wireless Android Auto and then USB fallback. The installer adds a TCP 5288 rule for clients on the radio’s WLAN access point subnet. Use a private hotspot password. The scripts leave hotspot credentials alone.

## Uninstall and recovery

Open **Customization → PQ_Patches → Uninstall / Restore** using the original matching installer SD. Keep stable power and the SD connected while it works. Restore identifies the installed option automatically. This removes PQ Patches and keeps Toolbox available.

| Radio | What to do |
|---|---|
| US and RoA | Select Uninstall once. Wait for **Uninstall complete**, then restart manually. |
| EU and CN with wireless activated | Select Uninstall. **Recovery scheduled** and `END restore exit=2` mean removal is pending. Restart manually, wait for Bluetooth initialization, then select Uninstall again. After the matching Bluetooth receipt is verified and **Uninstall complete** appears, restart manually. |
| Wireless recovery pending | Run Diagnostics. If recovery is confirmed, select Uninstall again. If still waiting, allow Bluetooth to initialize. If the receipt remains absent after a clean startup, preserve the files and get help. Never create a receipt or delete the wireless folder manually. |
| Installation stopped before activation | Read the first failed step. If rollback completed, run Diagnostics before considering a retry. If interrupted, locked or incomplete, keep power on and preserve all backups. Never clear a lock or overwrite later edits to force removal. |

**If normal startup fails** and no write is in progress, insert the emergency card before a full startup. Leave it in for two full boots. The guard attempts to disable projection and restore the original skin where applicable. CN retains its factory skin. If startup stabilizes, power down, remove the emergency card and use the original installer for Diagnostics and Uninstall. The emergency card cannot clear Bluetooth advertisements, undo firewall changes or fix a radio that never reaches its startup guard. If the unit keeps restarting, stop and seek independent bench recovery.

The installer saves originals in `PQ-Patches-backup/` and, where applicable, `PQDots-backup/`. Toolbox may create `backup/`. A retired patch directory stays on the radio for recovery. Never mix backups between radios. Avoid using standalone WirelessBridge removal or a different PQ version on a combined installation.

## Troubleshooting

| Report or screen | Next step |
|---|---|
| Closest profile or different files | The named components differ or are missing. Compare the full train and undo existing modifications with their original tools. A partial match never authorizes installation. |
| SD and menu differ, missing asset or wrong manifest | Keep the backups. Verify the matching ZIP, folder layout (`PQLegacyPQ/` and `PQVehicleSport/` included) and copied menu version. |
| Unexpected skin or configuration | Restore original `skin1` and configuration with the earlier patch’s matching backup. Never substitute files from another radio. |
| Disabled, guard flag or missing dots | Preserve the history and use the matching Uninstall option if removal is safe. |
| Busy, interrupted, missing backup or later edit | Stop. Keep the SD and power connected. Save the log and request help before rebooting or writing again. |
| PASS but no guidance or wireless connection | Check NavSD capability, the phone app, pairing and hotspot mode. Diagnostics checks installed files and startup state. It cannot verify a live phone session. |
| Camera option refused or reverse-view issue | The camera fix requires US or EU P0478T and is only for reverse-powered aftermarket cameras without ParkPilot. Restore and choose a non-camera option if you have ParkPilot or another region. |
| LegacyPQ: Red MFD shows only "Apple CarPlay" or no CarPlay nav | Most wireless CarPlay adapters do not emit MIB2 BAP metadata. Test with a **wired USB** connection and confirm PQ Patches (Bundle 58) is enabled in Diagnostics. |
| LegacyPQ: J5 M30 check failed or crash-guard disabled | LegacyPQ auto-disables after 3 failed boots within 5 minutes and never writes flash. A J5 M30 check failure means the M30 firmware does not match a verified profile; stop and send `diagnose.txt` / `install.txt`. |
| Vehicle / Sport / Offroad: Coolant Temp shows `--.-` | The OEM VW coolant gauge range starts at **50 °C (120 °F)** — `--.-` is normal until the engine warms up. |

## What to send us

1. If the radio is stable and no write is in progress, insert the same installer card and open **Customization → PQ_Patches → Diagnostics v3**. Run it after the problem and before restoring if possible. Wait for the saved path. If you see an older menu, keep the matching recovery card and report its version.
2. Open `PQ-Patches-Logs/` on the SD card. Each action gets its own folder named `<radio-epoch>-<action>-<sequence>`. The number is the radio clock in seconds, which can be wrong. A missing clock produces `undated`. The sequence prevents overwriting earlier runs. Match the path shown on screen.
3. Review the text files, zip only the relevant run folders and send them privately to the maintainer. Include the full software train, NAV or PLUS, **which install option you selected** (standard, camera fix, LegacyPQ, or both), what happened and whether a reboot was involved. For cluster or projection issues, include your cluster type (White/Color BAP vs Mk5 Red MFD), phone model, OS version, and whether you connected **wired USB or wireless**.

| Problem | Files to include |
|---|---|
| Compatibility question, PLUS identification, or component mismatch | Latest `diagnose.txt` (if an unrecognized `MIBHMI.jxe` is reported and the maintainer requests it, dump via **Toolbox → Dump → Dump HMI**) |
| Failed install, missing arrows, unexpected reboot or missing dots | Matching `install.txt` and a fresh `diagnose.txt` after the issue. Include the pre-install report if available. |
| LegacyPQ / Mk5 Red MFD, dimmer, or MFL issue | Matching `install.txt`, fresh `diagnose.txt`, cluster type, wired vs wireless connection, and a cropped photo of the MFD or status output if helpful. |
| Restore or rollback trouble | Relevant `restore.txt`, original `install.txt` and the latest available `diagnose.txt`. Automatic rollback appears in the install log. |
| No log or incomplete run | Send any partial file (including `install.stderr` if present) and a photo of the final screen with personal information cropped out. Avoid repeating a failed write to generate logs. |

Diagnostics reads the unit and writes only to the SD card. Reports include train when available, firmware and skin fingerprints, component status, startup counters, disable reason and recent patch guard history. Install and Restore record their steps, output, previous guard history and exit status. Only previously recorded events are available. A reset can interrupt logging. Reports cannot prove live phone behavior.

**Privacy** — No automatic uploads. Review logs for identifying information. Never send your entire card, radio dumps, serial numbers, VIN, phone data, firmware, or recovery backups. Archive needed logs locally and delete older run folders when space runs low.

The final `END` line records the worker result. Exit 0 means the action completed. Restore exit 2 with the scheduling message requires the next recovery boot. A missing end marker leaves completion uncertain. The restart request occurs after logging, so a report cannot confirm a reboot.

## Optional LegacyPQ (Mk5 / Red MFD — all 6 PQ profiles)

For Volkswagen Mk5 vehicles with a Red MFD (DDP cluster), **LegacyPQ** ([LegacyCAN/](LegacyCAN/README.md)) eliminates the external CAN bridge across all six supported PQ profiles (**US/EU/CN P0478T** and **RoA P0475T**):
- **Screen brightness & dimmer wheel** (`0x635` day + lights-on scaling)
- **MFL Up/Down seek** (`0x5C1`) on both the MFD Audio page and MFD Nav page
- **Simultaneous switchable Red MFD Audio & Nav** (`0x680`–`0x683`) supporting factory Radio/Media/Nav as well as PQ Patches wired CarPlay & Android Auto track info and 2-line street/distance + turn arrows
- **Zero M30 flash writes** (RAM-only M30 hook via J5 A8 daemon with automatic M30 profile detection + independent OSGi Bundle 59 registered in `runHMI.sh`/`bundles.properties`, fail-closed 3-boot/5-min crash-guard, Emergency SD disable)

In the combined installer (**Customization → PQ_Patches**), choose **Install + LegacyPQ** (all 6 profiles; hardware-verified on US P0478T NAV, M30-verified on the other 5 profiles) or **Install + camera fix + LegacyPQ** (US or EU P0478T NAV and PLUS only). **Uninstall / Restore** automatically removes LegacyPQ before restoring PQ Patches. Build the combined ZIP with `python3 -B LegacyCAN/combine.py <Combined.zip> <Combined-LegacyPQ.zip>`.

## Maintainers and credits

See [the combined installer source and checks](Regions/combined/README.md). The repository’s legacy US files and wired regional overlay are inputs to the combined build. The release includes firmware-derived material. Preserve the [notices](SD/custom/mst2-cluster-nav/NOTICE), accompanying licenses, [Mw1Mx CN dots credits](https://github.com/Mw1Mx/mib2std-cn-dots) and [WirelessBridge attribution](https://github.com/kkrvch/mib-std2-wirelessbridge). No upstream endorsement.
