# PQ Patches with WirelessBridge

**1.0.0-rc.6 · Experimental prerelease.** No vehicle has verified this combination. Keep the matching Toolbox card, original backups and a separate emergency card. Never use the wired preview, rc.4 or standalone WirelessBridge setup to remove a joint install. Their recovery paths do not know about the joint transaction.

| Exact firmware | Variant | Android Auto | Dots |
|---|---|---|---|
| MST2_EU_VW_PQ_P0478T | NAV, PLUS | Wired and experimental WirelessBridge | EU resources |
| MST2_CN_VW_PQ_P0478T | NAV | Wired and experimental WirelessBridge | Factory resources unchanged |
| MST2_RoA_VW_PQ_P0475T | PLUS | Wired | RoA resources |
| MST2_US_VW_PQ_P0478T | NAV, PLUS | Wired | US resources |

The existing CarPlay and Android Auto cluster changes remain in each profile. WirelessBridge adds wireless Android Auto only. The EU PLUS port uses an experimental mapping of the NAV service interfaces. No CN PLUS or RoA NAV payload exists in the supplied archives.

## Installation and diagnosis

Use a clean SD with the compatible MIB STD2 Toolbox already present. Merge the combined ZIP at the root. Copy the GreenMenu scripts and menu from that card using Toolbox, reopen the menu and select **Customization → PQ_Patches → Diagnostics v3**. Verify the exact train, 6/6 native profile, HMI and success status in the newest report under `PQ-Patches-Logs`. On wireless profiles look for the matching WirelessBridge profile and SD verification. Use **Install standard** by default. [Check camera eligibility](../../README.md#choose-an-install-option) before using **Install + camera fix**. Both use **Uninstall / Restore**. Remove previous projection or wireless patches using their own tools first.

The installer checks for an unmodified WirelessAdapter, libc, SAL, GAL, CPU configuration, startup and both firewall files. It requires a readable `/dev/urandom` for receipt generation. The local build pins SHA-256. Radio checks use the existing CRC32 plus length scheme and byte comparisons. These checks detect accidental changes and cannot authenticate a malicious SD. Keep the card trusted.

The installer stages private copies of the services and recovery helper under the existing PQ lock. It saves startup and firewall originals locally and to the SD, publishes the two firewall changes and then startup with wireless disabled. The added firewall rule permits TCP 5288 to the head unit from its WLAN access point subnet. Normal mode is the last activation step after PQ registration and dots verification. A clean success requests a restart. The wireless selector checks PQ ownership, enabled state, service configuration and libraries. The native hotspot should be in access point only mode. The installer leaves hotspot credentials alone.

## Restore and interruptions

- Before wireless activation, a detected publication failure invokes the joint undo path. A failed rollback, unexpected file, interrupted write, stale lock or power loss may require manual recovery. Preserve the logs and originals. Never delete a lock to force a retry.
- After activation, **Uninstall / Restore** first disarms wireless and schedules a Bluetooth UUID recovery boot. Exit 2 with the scheduling message means removal is pending. Reboot manually, wait for Bluetooth initialization, then select **Uninstall / Restore** again. A separate configuration starts the recovery adapter without PQ preloads. A matching receipt and consumed adapter permit are required before completing removal. An absent or mismatched receipt stops removal. Allow a subsequent stock-service boot before retrying an unconfirmed attempt.
- Final removal checks the live files against the saved versions, restores startup and both firewall configurations, retires the wireless directory, and restores PQ configuration and resources. Reboot manually after completion. The stock services are never overwritten.
- The emergency markers can inhibit normal selection when visible at boot. They cannot clear Bluetooth advertisements or restore firewall files. Preserve the matched installer for full removal. Do not overwrite later edits or bypass a refused restore.

## Verify a download

From this folder, verify both assets without loading any firmware binaries.

```sh
python3 verify.py PQ-Patches-1.0.0-rc.6-Combined.zip PQ-Patches-1.0.0-rc.6-Emergency.zip
```

## Rebuild the installer

Use a network-denied macOS sandbox with Python 3, 7zz and MIBLab PQ installed in ~/Applications. Keep the full EU, CN and RoA archives in a local folder. The regional builder looks for the original rc.4 Combined ZIP one level above the repository and verifies its SHA-256. Archive contents and extracted files are never uploaded by the build.

Set `R` to the repository root and `ARCHIVES` to the absolute firmware directory. In an empty scratch directory run the following.

```sh
python3 -B "$R/Regions/combined/rebuild.py" "$ARCHIVES"
python3 -B "$R/Regions/test.py" --joint
python3 -B "$R/Regions/combined/test.py"
python3 -B "$R/Regions/combined/conflicts.py"
python3 -B "$R/tests/diagnostics.py" --joint
python3 -B "$R/Camera/optional.py" joint.zip Combined.zip
python3 -B "$R/Camera/test_optional.py" joint.zip Combined.zip
```

Use JDK 21 on PATH. The intermediate archive is `joint.zip`. The final `Combined.zip` adds both install actions, the four camera payloads and automatic restore selection. The build reconstructs the wired base and applies checked wireless deltas to exact local service images and configurations. It checks the resulting files against the pinned compatibility fixture. The label `LAB-ONLY.json` identifies the intermediate fixture and remains outside the SD archive. The `scripts` folder holds the changed worker, diagnostics and recovery scripts. The builder inserts the wireless transaction from `bridge.sh` and uses the wired base for unchanged files.

## Emulator development

The input runtime comes from [WirelessBridge 8fd6e41](https://github.com/kkrvch/mib-std2-wirelessbridge/tree/8fd6e41cac36e3b1757bd70cc677c391169a5399), with the changes described in the [compatibility lab](../wireless_lab/README.md). The ZIP includes the upstream MIT notice. Keep all firmware-derived files, logs and VM images local.

The following internal tests also need local MIBLab stock snapshots, both US NAV configurations, US PLUS files, the Toolbox fixture, the compatibility lab’s compiled ARM probes and a fresh evidence folder. Use the prepared network-denied workspace with the pinned wired preview, stock inputs and completed `wb-replay` build. From that workspace, set `C="$R/Regions/combined"` and run the following in the isolated shell. Use fresh output directories for each replay.

```sh
python3 -B "$C/build.py"
python3 -B "$C/test.py"
python3 -B "$C/../recovery_test.py" --joint
python3 -B "$C/../recovery_test.py" --joint --gzip
python3 -B "$C/runtime.py"
mkdir matrix && cd matrix
for key in EU-nav EU-plus CN-nav RoA-plus US-nav US-nav-alt US-plus
do
  bash "$C/go" "$key" > "$key.log" 2>&1 || exit 1
done
python3 -B "$C/validate.py"
```

The MIBLab runner uses the local regional and rc.4 harnesses, stock service files, QNX4 guest storage and an isolated network. It substitutes remount operations and records restart requests. It supplies 16 random bytes as the guest entropy device, simulates the startup selection boundary and Bluetooth receipt, and never connects to a phone. The separate ARM probe uses the packaged GAL and PQ preload with simulated transport. Full WirelessAdapter and SAL operation, real UUID cleanup, active firewall rules, live Wi-Fi, physical power cuts, QNX6 behavior and cluster output remain unverified.
