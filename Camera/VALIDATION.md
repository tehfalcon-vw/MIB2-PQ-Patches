# Camera exit experiment on US P0478T Nav

**Lab only. Do not install on a radio.** The default camera observer closes
the native view and retains the ParkPilot warning. The optional aftermarket
mode also mutes that warning. These historical experiments predate the [RC6 regional builds](REGIONAL.md).

## Aftermarket mode

For an aftermarket camera with no parking sensors on US P0478T Nav only.
The mode sets the parking target's shared notification flag on entry into
reverse when low camera coding is present. This can mute genuine camera
and parking sensor warnings for the rest of the ignition cycle. The setting
does not test for sensors automatically. Never use it with parking assist.
It does not alter camera power or write coding. The patch does not write
the active failure flags, erase fault codes or call diagnostic services.
An HMI active flag cannot verify diagnostic trouble code storage.

For each case below, from the PQ Patches root with the paths described in
Repeating the experiment, run in a fresh disposable profile. Replace
`held` with `reverse` or `preclosed` for the other cases.

```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 -B Camera/bench.py "$SOURCE" "$RESOURCES" held --combined "$COMBINED" --video-input LVDS --aftermarket
```

Omit `--aftermarket` to build the close-only control. Omit both
`--aftermarket` and `--combined "$COMBINED"` to boot without the observer.
These two HMI bench builds disable installation. The separate opt-in installer is documented in [Camera](README.md).

The LVDS held test closed on gear exit before the later P0 command.
The reverse test kept 336,000 transparent pixels during the injected fault
until exit, then zero. Neither run showed the ParkPilot warning in OCR or
the Picpf opening event. In both runs the guest reported the VPS failure
as active after injection and inactive after clearing.

Two additional fresh LVDS boots used the same preclosed sequence. With
aftermarket mode enabled, no Picpf opening or warning text appeared.
With it disabled, the guest opened Picpf (dynamic state 235, popup info
336) and OCR saw the warning at fault and clear. The active VPS failure
flag changed from true to false in both runs. This checks the build option
on clean boots, not an in-place uninstall.

Both builds passed the host package checks using MIBLab startup fixtures.
The packaged restore helper refused a changed original, missing backup and
existing staging file, and restored both files byte for byte, including a
retry after only one was restored. See the separate QNX6 transaction test below. A physical decoder remains unverified.

The HMI bench build labels installation as disabled and stops the install
worker before it reads unit paths. The bench loads the JAR and registration
block directly. Both matched the already-dismissed test boot byte for byte
after adding the guard. Host checks exercised the guard with install, restore
and diagnose arguments. They did not perform a real restore.

## Earlier controls without aftermarket mode

Tests used disposable MIBLab Nav profiles, verified network denial and local captures. The bench required the supplied 25-byte coding to appear in the guest application log. It delivered reverse changes to both the original listener and the camera observer. Each fault case started from a fresh boot because the guest latches the notification.

The test loaded the packaged JAR on the guest boot class path and registered bundle 58 in the late startup list. It did not call the camera activator directly. The emulator supplied parking popup and power callbacks. It did not emulate an analog decoder, measure camera power or run the complete SD installation transaction.

| Case | Result |
| --- | --- |
| Gear exit alone, then reverse again | Native camera viewport changed from 336,000 transparent pixels to zero and back to 336,000. The second open started from StatePopupOff. |
| Stock configuration without the bundle | With gear and camera power state off and a direct VPS failure, the viewport stayed open until explicit dismissal. OCR found the warning on dismissal. |
| Patched, same inputs | One close request. StatePopupOff acknowledged closure roughly 13 ms before the failure event in this run. OCR found the warning before the bench sent its later dismissal. |
| Patched, direct VPS fault while still in reverse | Failure event sent. Viewport remained open until gear exit. OCR detected the warning on exit and after clearing the injected fault. |

Two other runs hit a null state during the shim's opening request in OpsVpsHsmTarget. Their frozen camera views give no evidence about fault handling. The repeat tests ran separately and allowed startup to settle.

## Package checks

Host tests verified the 176 pinned input entries, inspected the seven changed entries and checked that existing JAR members were unchanged. They rejected a damaged payload, rejected a missing or truncated JAR in the isolated startup guard, and restored the supplied MIBLab startup script and bundle configuration byte for byte after adding the blocks. These checks do not prove recovery after a failed write on a unit.

The original close-only control leaves all notifications unchanged. The later opt-in mode intentionally changes the shared notification flag. Release still requires physical signal-loss validation, startup and interrupted-write recovery tests, and equipment compatibility checks.

## Repeating the experiment

Use a matching MIBLab camera-loss test build with its compiled labkey, monitor, P0478T archive and P0867D skin assets. A regular desktop build may lack the independent gear and fault controls. The runner checks for matching input sources and compiles the guest DSI shim in a disposable copy. It boots only US P0478T Nav. Keep the local test directory private.

On the development Mac, set SOURCE to MIBLab's source directory, RESOURCES to the test build's Contents/Resources directory and COMBINED to the pinned intermediate joint.zip before optional menu assembly. Run from the PQ Patches root with JDK 21 and Tesseract on PATH. Each invocation creates a new profile. Run one at a time.

```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 -B Camera/bench.py "$SOURCE" "$RESOURCES" gear --combined "$COMBINED"
```

The gear case opens and exits twice with R1 and G0. It requires the native camera viewport on both openings, one observer request and a native close acknowledgement per exit, and no transparent pixels in either final frame. It sends no video failure. The three-second observation window checks the resulting state and does not measure physical latency.

For a direct fault comparison, substitute `held` for `gear`. Repeat without `--combined "$COMBINED"` for a stock control. Use `reverse` on a fresh boot to test a fault while still reversing. Inspect the event logs and OCR results even if the command succeeds. Successful capture alone does not mean the warning is absent.

## Signal-loss boundary

The MIBLab desktop composites video after guest rendering. Its virtual display startup signals readiness without running the original display manager against a physical decoder. The guest test calls the parking listener directly with a failure flag. This bypasses any decision about whether loss of video after gear exit should produce a fault. Static P0478T inspection identified reverse and VPS failure notifications but did not establish the upstream producer or its timeout. A radio adaptation map can narrow the configuration. Fault codes and the order of video loss, gear exit, popup closure and warning on the affected unit are needed to distinguish possible sources.

Two independent patched boots passed the gear regression, including one through bench.py. Each opened twice at 336,000 transparent pixels and exited twice at zero, with one acknowledged closure per exit. OCR found no ParkPilot warning in these gear-only runs. This result excludes injected faults and does not supersede the failing fault comparison above.

## US 0478 Nav input comparison

Append `--video-input LVDS` or `--video-input FBAS` to the bench command to
set RVC_VIDEO_INPUT on the emulator default adaptation record. The runner
requires guest readback of the entire record. Omit the option for the original
test behavior. This models one setting, not a full adaptation map or electrical
input. The affected 5F export reports LVDS, inactive low-camera failsafe and
black-screen options, inactive BAP parking assist and VPS, and no visible
run-on timer. The vehicle has neither module 10 nor 76.

A patched held case with LVDS confirmed guest coding and adaptation readback.
The viewport went from 336000 clear pixels to zero. The guest logged a close
acknowledgement about 9 ms before the injected failure event. OCR detected
ParkPilot during held-loss before the explicit P0 command. This fails the
warning criterion for a forced fault. The owner reported no stored 5F faults.
That leaves transient notifications possible. Do not suppress shared parking alerts.

## Conditional video-loss test

Run `viewport --video-input LVDS` first without and then with the combined
archive on separate boots. The bench sends G0, observes for one second,
sends A0 and observes for two seconds. Only an open camera view at that
sample triggers F1. This models a delayed check, not instantaneous power loss.

* Stock retained 336,000 clear pixels through both steps. After F1, OCR
  detected ParkPilot at explicit dismissal and fault clearing.
* The observer closed the view on G0 (zero clear pixels through A0).
  The bench therefore skipped F1 on that exit. OCR found no warning.
  Reopening restored 336,000 clear pixels. F1 in reverse produced the
  warning on exit and it remained visible at fault clearing.

Both runs passed their model checks. They gave the guest different fault
inputs. The forced-fault comparison above still fails. The owner confirmed
that manually closing the view before leaving reverse still led to a warning.
Do not use the viewport model as a release criterion.

## Already dismissed camera

The patched `preclosed --video-input LVDS` run opened the native view
(336,000 clear pixels), then requested P0 while still reversing. P0 models
a device request, not the actual touchscreen action. The guest acknowledged
StatePopupOff before G0. The view stayed closed (zero clear pixels) through
G0, A0, F1 and F0. There was no second observer close request. OCR detected
ParkPilot only at F1 and F0. The test passes when it reproduces the warning.

This separates popup dismissal from fault delivery. The observer makes no
explicit request to stop video monitoring. A popup acknowledgement tells us
nothing about the decoder state. To evaluate an upstream fix, identify the
source and ordering of the real post-exit notification relative to gear and
camera activity. A lack of stored faults does not identify that source.

No radio runtime trace was available. A local scan of P0478T Nav components
found reverse gear names in SAL, RVC readiness and FBAS identifiers in the
display manager, and VPS failure callbacks in the HMI. The additional HMI
filesystem scan did not establish a decoder-to-failure path. These names
cannot establish event order or justify a timeout that masks failures.

## QNX6 transaction

Camera/transaction.py used Toolbox v1.5.1 (SHA-256 pinned to the upstream
release), a fresh QNX6 disk, the supplied P0478T Nav archive and the stock
profile 1 screen resources. The first shell-only boot without a train
record was rejected despite matching six native files. A later test used a
synthetic matching train record because this boot has no J5 persistence
manager. A run cut off by the default 180-second limit was discarded.
The runner requests a 1,200-second bound for this installer test only.

* The early lab build with the install block lifted inside the guest
  completed normal installation, post-install diagnostics and restore.
* The separate opt-in beta ran its installer workers unchanged. Toolbox
  copied the menu and scripts exactly. The busy-lock test refused install
  without removing the lock. Both diagnostics passed. The guest verified
  the installed JAR and CameraActivator registration. The restart stub
  recorded one request. QNX6 remounts used the guest mount command.
* The guard now recognizes CameraActivator in both detection and removal.
  Running the startup block with the SD disable marker restored cpu.conf
  and bundles.properties exactly and removed the enable marker. Restore
  then returned all three startup files and five screen resources to the
  original bytes. The guest unmounted and saved a QNX6 checkpoint.

The test uses a simulated card, replaces the reboot helper with a counter
and calls the guard from the shell. Toolbox device identification has no
live serial number in this guest. HMI launch, full power cycling, physical
power cuts, a combined two-marker skin recovery and real decoder loss were
not part of this transaction. MIBLab's ordinary HMI checks are inapplicable
to this shell boot. The separate J9 camera runs used the identical JAR.
