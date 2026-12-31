## PQ Patches 1.0.0-rc.6

**Experimental prerelease. RC6 has no physical radio validation.** Use a bench unit with backups and independent recovery access. The emergency card depends on working startup scripts. It cannot guarantee recovery from a boot failure.

**Read the [installation and recovery guide](https://github.com/tehfalcon-vw/MIB2-PQ-Patches/blob/v1.0.0-rc.6/README.md) before copying the menu.** Install MIB STD2 Toolbox on the radio first and prepare a Toolbox SD. Remove existing CarPlay, Android Auto, Bluetooth and skin patches with their original uninstallers. Keep your old recovery card. Never install over an earlier version.

### Exact Volkswagen PQ profiles

All profiles include the wired CarPlay and Android Auto cluster patches for compatible displays and require skin1.

| Train | Variants | HMI | Screen | Wireless Android Auto |
|---|---|---|---|---|
| MST2_US_VW_PQ_P0478T | NAV and PLUS | H29.319.93 | CN dots, both US NAV configurations supported | No |
| MST2_EU_VW_PQ_P0478T | NAV and PLUS | H29.319.93 | CN dots | Experimental |
| MST2_CN_VW_PQ_P0478T | NAV | H29.319.93 | Factory dots preserved | Experimental |
| MST2_RoA_VW_PQ_P0475T | PLUS | H29.319.76 | CN dots | No |

PLUS is experimental. WirelessBridge adds wireless Android Auto only. Live phone pairing, Bluetooth cleanup, Wi-Fi and physical recovery still need hardware testing.

### Which files to use

- **Combined.zip** — Merge the contents into a prepared Toolbox card. Keep all profiles together. Copy the menu through Toolbox, reopen **Customization → PQ_Patches** and run **Diagnostics v3**. Check the selected radio and read the result before installing.
- **Choose one install action** — Install standard preserves factory camera behavior on all six profiles. Install + camera fix requests immediate camera dismissal on reverse exit. Only use it for US or EU P0478T NAV or PLUS with a reverse-powered aftermarket low camera and no parking assistance. **Mutes genuine ParkPilot alerts too**, potentially for the ignition cycle. No equipment detection. CN and RoA refuse camera mode. Restore automatically detects the installed option.
- **Emergency.zip** — Extract the two marker files to a separate blank FAT32 card and keep it out during installation. This is a startup recovery aid. It cannot perform Bluetooth or firewall cleanup.
- **SHA256SUMS.txt** — Verify your selected installer and emergency card. GitHub’s source archives are for developers.

### Changes and recovery

- Steps now count from 1 on each run. The US NAV recorder recognizes only the verified paired awk startup trace after a successful install. Other unexpected stderr still blocks reboot.
- The standard installer selects the exact region and variant. Progress messages show identification, backups, service changes and activation. Only a clean verified installation requests a restart.
- Diagnostics identifies missing or changed components, checks installation and backup state, and saves a report under `PQ-Patches-Logs/`.
- **Uninstall / Restore** uses the matching installer card. US and RoA normally need one pass. On EU and CN, follow the Bluetooth recovery prompt, restart manually, wait for Bluetooth and select Uninstall again. Wait for completion before the final manual restart.
- [Validation results](https://github.com/tehfalcon-vw/MIB2-PQ-Patches/blob/v1.0.0-rc.6/Regions/combined/VALIDATION.md) cover the RC6 installer and distinguish earlier rc.5 coverage of seven guest setups, forced rollback, mismatched receipts, modified files and restoration checks.

Based on [WirelessBridge](https://github.com/kkrvch/mib-std2-wirelessbridge), [CN dots](https://github.com/Mw1Mx/mib2std-cn-dots) and the projects listed in the [notices](https://github.com/tehfalcon-vw/MIB2-PQ-Patches/blob/v1.0.0-rc.6/SD/custom/mst2-cluster-nav/NOTICE). Firmware-derived material remains subject to its owners’ rights.
