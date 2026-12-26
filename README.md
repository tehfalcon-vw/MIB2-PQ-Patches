# PQ Patches

**1.0.0-rc.4 · MST2_US_VW_PQ_P0478T NAV + experimental PLUS · H29.319.93 · skin1**

**Toolbox prerequisite** — Install [MIB STD2 Toolbox](https://github.com/olli991/mib-std2-pq-zr-toolbox) on the radio first. Start with a FAT32 SD card already prepared with Toolbox, then add PQ Patches to that card. The installer card must have a `toolbox/` folder at its root. PQ Patches includes only a detection file in that folder.

> [!WARNING]
> **PQ Patches is incompatible with existing CarPlay or Android Auto patches**, including AAtoKombi. Before copying the new menu or installing PQ Patches, use the previous patch’s own uninstall or restore procedure to return affected files to stock. Keep the original recovery card and backups. If you have R4, follow the [R4 instructions](#existing-r4-installations) below. If you cannot confirm a clean restore, stop before installing.

## Features

PQ Patches adds phone navigation and music information to the display between the gauges, plus new transitions on the radio touchscreen.

| Feature | What you’ll see |
|---|---|
| **CarPlay navigation** | Turn arrows, the street name and distance to the next turn on a compatible instrument cluster. An approach bar counts down as you near the turn. |
| **Android Auto navigation** | Turn-by-turn arrows and distance to the next maneuver in the cluster’s Navigation view. The map stays on the radio touchscreen. |
| **CarPlay and Android Auto music** | The cluster’s Audio view shows the track title, artist and album when the phone app provides them. |
| **CN dots** | Animated dots and screen transitions adapted from Chinese-market MIB2 units appear as you switch between supported radio screens. |

![MIB2 main menu with Images selected against the blue CN dots background](docs/images/cn-dots.png)

The information shown depends on the phone app and instrument cluster. **PLUS support is experimental.** The package does not add Bluetooth album art or modify Bluetooth firmware.

One Toolbox action installs all four features. They stay enabled across normal restarts without the installer card. The Android Auto receiver override loads automatically and leaves the factory receiver file in place. The [Restore option](#restore) removes the patches and restores the original files.

## Firmware support and test status

Only Volkswagen US PQ Technisat/Preh MIB2 Standard **`MST2_US_VW_PQ_P0478T`**, HMI **`H29.319.93`**, **`skin1`**. Check the full train in Service Mode. Other trains, regions and skins are unsupported.

The combined installer automatically selects **NAV** or **experimental PLUS**. All six runtime files must match one variant. Unknown or mixed sets stop installation. The installer checks the selected HMI, skin, configuration and SD files before installing. There is no manual override. PLUS requires a NavSD-capable instrument cluster for arrows. A compass-only cluster may never display directions.

| Variant | Hardware evidence | Combined installer tests |
|---|---|---|
| NAV (`cpu`) | One owner reported a successful R4 trial, permanent enablement and profile 2 dots on this train. | Both stock configuration profiles passed simulated install, rollback and restore. |
| PLUS (`cpuplus`) | **Experimental. No physical PLUS test yet.** | The stock PLUS configuration passed simulated install, rollback and restore. |

The complete rc.4 workflow, phone guidance and emergency recovery still need hardware verification. See [validation and fingerprints](VALIDATION.md), [NAV requirements](SD/custom/mst2-cluster-nav/firmware.list) and [PLUS requirements](PLUS/overlay/custom/mst2-cluster-nav/firmware.list).

Diagnostics and Install check the receiver, CarPlay libraries, startup configuration and known patch entries. If you see **Restore to stock first**, use the previous patch’s own recovery procedure, reboot and run Diagnostics again. The check cannot identify every third-party modification. Missing files and different firmware can also trigger a mismatch. Never bypass a failed check.

## Existing R4 installations

Keep a working R4 setup in place. **Do not copy this menu over an existing R4 installation.** It would replace scripts needed for R4 recovery. If moving from R4, use the original matching card to restore dots first, remove the earlier cluster package and reboot before copying this menu. Resolve any other modifications separately. Keep the original recovery media.

## Before installing

- Confirm the exact software train in Service Mode and the cluster capabilities. Requires MIB STD2 Toolbox already installed on Technisat/Preh. Other builds, Delphi, Harman, modified receivers and alternate HMI images are unsupported.
- Park, maintain stable power and keep a separate backup. Startup changes can prevent boot. Emergency recovery depends on the radio reaching its startup script. Independent recovery may require a technician.

## Prepare the SD cards

Use one installer card per radio. Keep each card with its own backups.

1. **Installer card** — Back up your working Toolbox SD card. Use a clean copy with the Toolbox files already at the root and no previous patch files. If starting from a blank FAT32 card, extract MIB STD2 Toolbox to the root first.
2. **Add PQ Patches** — Use the [rc.4 combined ZIP](https://github.com/tehfalcon-vw/MIB2-PQ-Patches/releases/download/v1.0.0-rc.4/PQ-Patches-1.0.0-rc.4-Combined.zip) or [build it locally](PLUS/README.md). Extract the combined ZIP to the Toolbox card’s root. The repo’s `SD/` directory alone contains only the NAV payload and shared scripts. Merge matching folders. On macOS, choose **Merge** and avoid **Replace**, which can delete existing Toolbox files. If Merge is unavailable, copy the contents of each matching folder individually.
3. **Check the layout** — Open the card and confirm that `toolbox/`, `custom/` `PQDots/` and `PQPlus/` sit side by side. Confirm `PQPlus/PLUS-EXPERIMENTAL` exists. The menu file should be at `custom/greenmenu/mst2-cluster-nav.esd`. If you see an enclosing `SD/` folder, move its contents up one level. Disconnect other Toolbox media before installation.
4. **Emergency card** — Extract only the [PQ-Patches-1.0.0-rc.4-Emergency.zip](https://github.com/tehfalcon-vw/MIB2-PQ-Patches/releases/download/v1.0.0-rc.4/PQ-Patches-1.0.0-rc.4-Emergency.zip) file (or copy the contents of `Emergency/`) to a separate blank FAT32 card. Keep it out of the radio during installation and normal use.

The Toolbox version used for this project detects the card by looking for the root `toolbox/` directory. That check alone cannot confirm that the card contains the full Toolbox package or that Toolbox is installed on the radio.

## Install

1. Insert the installer into SD1. Open Green Engineering Menu → MIB STD2 Toolbox → Customization → GreenMenu → **Copy custom Green Engineering Menu screens and scripts to unit**. Wait for completion, then reopen the menu.
2. Open **Customization → PQ_Patches** and check the heading **PQ Patches 1.0.0-rc.4**. Run **Diagnostics v2** and wait for the saved report path. Check the report for `NAV=6/6` or `PLUS=6/6` and the matching selected variant. Stop on any failed check, unexpected selection or unknown profile.
3. Select **Install PQ Patches permanently (reboots on success)** once. Keep power and the card connected. A clean install automatically requests a restart through Toolbox after verifying the installed files, backups, activation and saved log.
4. If the unit stays on, read the final message and inspect `install.txt`. Keep the card and power connected if recovery is incomplete. Do not rerun Install or force a restart to clear a warning. Diagnostics and Restore never request an automatic restart.
5. After the radio restarts, check CN dots transitions, radio audio, factory navigation where fitted, wired CarPlay and Android Auto. Try route start, cancel, track changes and reconnect while parked. Verify another startup without the installer card. Keep the card and backups.

## What to send us

1. If the radio is stable and no write is in progress, insert the same installer card and open **Customization → PQ_Patches → Diagnostics v2**. Run it after the problem and before restoring if possible. Wait for the saved path. If your menu still shows the older Diagnostics entry, copy the updated menu and scripts using step 1 above. Follow the R4 warning before replacing any menu.
2. Open `PQ-Patches-Logs/` on the SD card. Each action gets its own folder named `<radio-epoch>-<action>-<sequence>`. The number is the radio clock in seconds, which can be wrong. A missing clock produces `undated`. The sequence prevents overwriting earlier runs. Match the path shown on screen.
3. Review the text files, zip only the relevant run folders and send them privately to the maintainer. Include the full software train, NAV or PLUS, what you selected, what happened and whether a reboot was involved. For projection problems add the phone model, OS version and whether CarPlay or Android Auto was connected.

| Problem | Files to include |
|---|---|
| Compatibility question or PLUS identification | Latest `diagnose.txt` |
| Failed install, missing arrows, unexpected reboot or missing dots | Matching `install.txt` and a fresh `diagnose.txt` after the issue. Include the pre-install report if available. |
| Restore or rollback trouble | Relevant `restore.txt`, original `install.txt` and the latest available `diagnose.txt`. Automatic rollback appears in the install log. |
| No log or incomplete run | Send any partial file (including `install.stderr` if present) and a photo of the final screen with personal information cropped out. Avoid repeating a failed write to generate logs. |

Diagnostics reads the unit and writes only to the SD card. Reports include train when available, firmware and skin fingerprints, component status, startup counters, disable reason and recent patch guard history. Install and Restore record their steps, output, previous guard history and exit status. Only previously recorded events are available. A reset can interrupt logging. Reports cannot prove live phone behavior.

**Privacy** — No automatic uploads. Review logs for identifying information. Never send your entire card, radio dumps, serial numbers, VIN, phone data, firmware, or recovery backups. Archive needed logs locally and delete older run folders when space runs low.

## Troubleshooting

The final `END` line gives the action and exit status. Zero means the worker completed. The restart request happens after the log closes, so the log cannot confirm a reboot. A nonzero value indicates a problem. Look for the selected variant and the first failed check. A missing end line means completion is unconfirmed. Install stops if a new log cannot be created. Restore can continue without logging when the card cannot be written.

| Result | Next step |
|---|---|
| Install or Restore lock exists | Wait for any active operation to finish. A power loss can leave a lock in `/tsd/var`. If the lock persists, keep the card and run Diagnostics. Avoid deleting a lock while a write may be active. |
| Cannot create lock | Check the diagnostic log for a storage or permissions error on `/tsd/var`. Stop before retrying. |
| PLUS files missing | Build the combined ZIP and merge its full contents onto the Toolbox card. |
| Damaged SD file | Verify the download and repeat the installer card preparation above. Preserve previous backups. |
| Unknown configuration or firmware | Stop and keep the report. Never substitute another radio's files or relax the checks. |
| Existing install or leftovers | Use its matching recovery tools. Avoid repeated installs. |
| Disabled or incomplete | Keep the report and use Restore on the matching card if the unit is stable. |
| Incomplete restore or rollback | Preserve power, card and backups. Stop and get help before rebooting. |

## Restore

For a working radio select **Restore originals and remove PQ Patches** on the matching installer. Reboot only after the restore succeeds. The action checks for unrelated edits before restoring, restores the skin and configuration, then removes startup integration. A retired patch directory remains under `/tsd/var` for recovery. The Toolbox menu stays available. SD backups live in `PQ-Patches-backup/` and `PQDots-backup/`. Toolbox may also create its own `backup/` directory. Keep all three out of version control.

If normal startup fails and no write is in progress, insert the emergency card before a full startup. Its root must contain both empty marker files, `mst2-cluster-nav-disable` and `pq0478-dots-restore`. Leave it in for two full boots. The startup guard attempts to remove the preload, receiver override and bundle, then restore the matching originals from internal backups. If successful, power down, remove the emergency card and use the installer to diagnose and finish Restore. If the unit keeps restarting or cannot reach the guard, stop and seek independent recovery. The emergency card cannot repair missing backups or a damaged filesystem.

## Maintainers

Run `python3 verify.py` from the repo to check the packaged files without executing any radio binary. See [validation](VALIDATION.md) for the test boundary. The SD payload contains firmware-derived files. Preserve the [notices](SD/custom/mst2-cluster-nav/NOTICE), accompanying licenses and [Mw1Mx CN dots credits](https://github.com/Mw1Mx/mib2std-cn-dots). No upstream endorsement.
