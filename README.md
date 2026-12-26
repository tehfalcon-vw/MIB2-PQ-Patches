# PQ Patches

**1.0.0-rc.1 · Personal use only · MST2_US_VW_PQ_P0478T NAV · H29.319.93 · skin1**

**Toolbox prerequisite** — Install [MIB STD2 Toolbox](https://github.com/olli991/mib-std2-pq-zr-toolbox) on the radio first. Start with a FAT32 SD card already prepared with Toolbox, then add PQ Patches to that card. The installer card must have a `toolbox/` folder at its root. PQ Patches includes only a detection file in that folder.

One Toolbox action installs CarPlay and Android Auto cluster integration, the Android Auto receiver override, and CN dots. Navigation uses the arrows mode. The receiver override stays active across normal restarts and the factory receiver stays in place. No trial, separate enable step, or Bluetooth firmware operation is included.

## Firmware support and test status

**Only supported firmware train** — `MST2_US_VW_PQ_P0478T` (Volkswagen US PQ, Technisat/Preh MIB2 Standard **NAV**, HMI `H29.319.93`, `skin1`). Check the entire train in Service Mode. The number 0478 alone is insufficient. Other regions, software trains, non-navigation variants and skins are unsupported.

| What was tested | Result |
|---|---|
| Earlier R4 setup on one physical radio running `MST2_US_VW_PQ_P0478T` | The owner reported a successful trial boot, permanent enablement and a successful CN dots install with profile 2. |
| PQ Patches 1.0.0-rc.1 on local fixtures for this train | Both configuration profiles passed simulated installation, rollback and restore. |
| PQ Patches 1.0.0-rc.1 on a physical radio | Pending. The new one-step installation and emergency recovery still need hardware verification. |

See [validation and both configuration fingerprints](VALIDATION.md) and the [required stock firmware files](SD/custom/mst2-cluster-nav/firmware.list).

## Existing R4 installations

Keep a working R4 setup in place. **Do not copy this menu over an existing R4 installation.** It would replace scripts needed for R4 recovery. If moving from R4, use the original matching card to restore dots first, remove the earlier cluster package and reboot before copying this menu. Resolve any other modifications separately. Keep the original recovery media.

## Before installing

- Confirm the exact software train in Service Mode and the navigation hardware. Requires MIB STD2 Toolbox already installed on Technisat/Preh. Other builds, Delphi, Harman, modified receivers and alternate HMI images are unsupported.
- Park, maintain stable power and keep a separate backup. Startup changes can prevent boot. Emergency recovery depends on the radio reaching its startup script. Independent recovery may require a technician.
## Prepare the SD cards

1. **Installer card** — Back up your working Toolbox SD card. Use a clean copy with the Toolbox files already at the root and no previous patch files. If starting from a blank FAT32 card, extract MIB STD2 Toolbox to the root first.
2. **Add PQ Patches** — Copy the **contents** of this repo’s `SD/` folder to the Toolbox card’s root. Merge matching folders. On macOS, choose **Merge** and avoid **Replace**, which can delete existing Toolbox files. If Merge is unavailable, copy the contents of each matching folder individually.
3. **Check the layout** — Open the card and confirm that `toolbox/`, `custom/` and `PQDots/` sit side by side. The menu file should be at `custom/greenmenu/mst2-cluster-nav.esd`. If you see an enclosing `SD/` folder, move its contents up one level. Disconnect other Toolbox media before installation.
4. **Emergency card** — Copy only the contents of `Emergency/` to a separate blank FAT32 card. Keep it out of the radio during installation and normal use.

The Toolbox version used for this project detects the card by looking for the root `toolbox/` directory. That check alone cannot confirm that the card contains the full Toolbox package or that Toolbox is installed on the radio.

## Install

1. Insert the installer into SD1. Open Green Engineering Menu → MIB STD2 Toolbox → Customization → GreenMenu → **Copy custom Green Engineering Menu screens and scripts to unit**. Wait for completion, then reopen the menu.
2. Open **Customization → Cluster_Navigation** and check the heading **PQ Patches 1.0.0-rc.1**. Run **Diagnostics** for a compatibility report if desired. Stop on a failed check.
3. Select **Install PQ Patches permanently** once. Leave the card and power alone through checks, backups and installation. Wait for **PQ Patches installed permanently. Reboot now.** A generic Toolbox completion line alone does not confirm installation.
4. After success, hold the radio power knob for about 10 seconds to restart. Check CN dots transitions, radio audio, factory navigation, wired CarPlay and Android Auto. Try route start, cancel, track changes and reconnect while parked. Verify another startup without the installer card. Keep the card and backups.

## Troubleshooting

Use **Diagnostics** with the installer inserted. It reads the unit and writes `PQ-Patches-report.txt` at the card root. It overwrites the previous report. Save it first if needed. The report includes HMI version, resource fingerprints, guard flags and registration checks. It does not collect phone contacts, routes or full logs. Keep reports private. A successful file check cannot confirm phone behavior.

| Result | Next step |
|---|---|
| Damaged SD file | Verify the download and repeat the installer card preparation above. Preserve previous backups. |
| Unknown configuration or firmware | Stop and keep the report. Never substitute another radio's files or relax the checks. |
| Existing install or leftovers | Use its matching recovery tools. Avoid repeated installs. |
| Disabled or incomplete | Keep the report and use Restore on the matching card if the unit is stable. |
| Incomplete restore or rollback | Preserve power, card and backups. Stop and get help before rebooting. |

## Restore

For a working radio select **Restore originals and remove PQ Patches** on the matching installer. Reboot only after the restore succeeds. The action checks for unrelated edits before restoring, restores the skin and configuration, then removes startup integration. A retired patch directory remains under `/tsd/var` for recovery. The Toolbox menu stays available. SD backups live in `PQ-Patches-backup/` and `PQDots-backup/`. Toolbox may also create its own `backup/` directory. Keep all three out of version control.

If normal startup fails and no write is in progress, insert the emergency card before a full startup. Its root must contain both empty marker files, `mst2-cluster-nav-disable` and `pq0478-dots-restore`. Leave it in for two full boots. The startup guard attempts to remove the preload, receiver override and bundle, then restore the matching originals from internal backups. If successful, power down, remove the emergency card and use the installer to diagnose and finish Restore. If the unit keeps restarting or cannot reach the guard, stop and seek independent recovery. The emergency card cannot repair missing backups or a damaged filesystem.

## Maintainers

Run `python3 verify.py` from the repo to check the packaged files without executing any radio binary. See [validation](VALIDATION.md) for the test boundary. The SD payload contains firmware-derived files. Keep this repo private and preserve the [notices](SD/custom/mst2-cluster-nav/NOTICE), accompanying licenses and [Mw1Mx CN dots credits](https://github.com/Mw1Mx/mib2std-cn-dots). No upstream endorsement.
