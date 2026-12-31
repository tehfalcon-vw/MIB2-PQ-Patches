# P0478T legacy cluster prototype

Host-only C++17 protocol tests. No installer, vehicle connection or CAN transmit
driver. Do not deploy to a radio. The Red MFD exchange is simulated.

Run `sh check.sh` with Clang and its address and undefined-behavior sanitizers.
The fixture covers all 256 wheel values, preservation of existing brightness,
a synthetic DDP display handshake, station and fragmented track text, route
priority, street, distance, graphic transfer and seek gating. It also checks
unrelated standard identifiers. It does not establish display compatibility,
gateway routing, actual arrow rendering, or physical brightness.

Adapted from [the MK5 sketch](https://github.com/tehfalcon-vw/MIB2-Can-Bridge/blob/main/teensy_mk5_mib2_can_bridge_power_safe.ino).
One Session per simulated radio. Supply standard data frames only. Call start
once, then tick and observe with monotonic milliseconds. Copy pending frames
in order with afterMs relative to batch start, then call drained. Discard the
session on overflow. Only simulated DDP output 680/682 is queued. localInput
changes a private radio-side copy of 635 or 5C1 only. Never rebroadcast it.
No clock, power, gateway, EEPROM or sleep handling.

## Integration gap

MIBLab's shims/canbus.py only passes four-byte 5C1 buttons to the key adapter.
The CarCom mailbox counts IPC words, not decoded CAN frames. Reading FIFO
registers twice would consume guest data. The coding table lists DDP2 at
byte 20 bit 7, but service version strings alone cannot establish Red MFD
support. Keep coding unchanged. Verify the loaded J5 services and identify
an input before dimming normalization, audio/navigation BAP output and a
bidirectional display endpoint before considering a radio package.

## US Nav observations

Run `sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 -B inspect_nav.py /path/to/physical` against a stopped, disposable Nav J5 probe only.
The check follows the two receive object type names and IDs, then checks the
sorted table section from 5C1 to 773. Three local boots agreed on 635 and
5C1. The section skips 681 and 683. Other paths remain unproven. Static
object presence does not demonstrate frame delivery. The radio debug sender
name does not establish an arbitrary DDP transport.

The original service probe sampled DSP startup only once. At 6,805,429
issued instructions the DSP had executed 3,485,615 compact instructions.
The updated MIBLab board still samples the early registers and reports the
3,800,000 compact milestone separately if it arrives later. Nav reached
3,802,981 at 7,215,038 issued instructions. A 24,000-tick services run
passed the scheduler, two-way DSP mailbox and watchdog checks. This does
not resolve EEPROM provisioning or prove target audio playback.

## Reproducing the receiver tests

Only for authorized local US P0478T Nav analysis on macOS. Run from LegacyCAN
with MIBLab's toolchain and an absolute path to the bundled Firmware directory.
Keep the printed temporary directory private. The probe retains a sparse
3 GiB memory image and other local test artifacts. Each command checks network
denial inside the sandbox.

```sh
profile='(version 1)(allow default)(deny network*)'
sandbox-exec -p "$profile" python3 -B dcan_probe.py ../../source "$FIRMWARE"
# Repeat with --late for the 32000-tick run, starting offers at round 10001.
# Set RUN to the printed temporary directory after the process has exited.
sandbox-exec -p "$profile" "$HOME/.miblab-desktop/mprofile-env/bin/python" -B replay_nav.py "$RUN/probe/physical"
```

The disposable plugin links virtual_mfd.cpp into its local test board.
The host Session sends Audio (680) and Navigation (682) frames to an
in-memory cluster. The peer checks the transport sequence and reassembles
draw commands containing synthetic FM1 and Main text. It derives replies
from the requests. The C++ session receives each reply only when stock
CarCom reads it through IF2 (command 3f). This is a simulator callback.
Stock CarCom does not run the C++ session. One synthetic millisecond per
M3 round controls the test, without making a real-time timing claim.

The fixture starts at round 4500 or 10001. It waits at least 50 rounds
between offers to the standard-ID receive FIFO in slot 1. Vector 52
respects the guest's NVIC enable, priority and BASEPRI. The test requires
32 ordered IF2 reads, matching interrupt returns and no pending frame.
The private model translates raw dimmer and Audio-page seek inputs
before delivery. The stopped image must contain both decoded results.
Never connect this probe to a vehicle.

The virtual controller treats a standard B7 write as a request even
when the guest writes 0888 or 0882 to the control word. It retires one
eligible slot on the next controller access or thread dispatch, sets
TxOK and raises an object interrupt if TxIE is set. It exposes request,
new-data, interrupt and validity bitmaps and accepts clears via either
interface. The probe compares request and completion counts by ID, slot
and length and checks the combined interrupt return total. This assumes
a successful virtual bus transfer. Arbitration, bus errors and physical
acknowledgements are outside the model. Host draws never count as guest TX.

Host regressions cover late page departure and return, rolling fragment
sequences, missing or oversized fragments, backpressure, keepalive,
disconnect, reconnect and preservation of steering status bytes. Run
`sh check.sh` for both the session and closed-loop fixture.

The replay builds test.cpp with Clang and runs only the two SHA-256 pinned
Thumb decoder prefixes from the stopped capture. The input is a synthetic
ready object containing the host prototype's private frame copy. Execution
stops before the common service call. The dimmer separates the low seven
bits and high bit of byte zero, then copies byte two to the sensor field.
The MFL decoder places the key code in output byte two. All 257 dimmer and
four MFL vectors passed on each of three captures. The Audio page here is
a simulated handshake. These tests do not prove a physical screen change
or a seek event.

The remaining missing link is a radio-side interface that can apply the
translation ahead of decoding and exchange the DDP frames with the cluster.
The M3 routines are outside the HMI process. The prototype neither replaces
CarCom nor modifies its firmware. Keep the external bridge in service.

### US Nav results

The 24,000 and 32,000 tick services probes each completed 15 IF2 reads
for 681, 15 for 683 and one each for 635 and 5C1. Guest TX completions
were 68 and 87 respectively, all interrupt enabled. Total vector 52
returns were 100 and 119. Both observed standard IDs 436, 481, 484,
485, 486, 5A1, 5A3, 604, 661 and 666 (hex). Neither observed 680/682
or the expected Audio/Nav BAP IDs 66C/67D. A services-only boot without
a live cluster cannot rule out other configurations or modes.

### Desktop HMI probe

In the same network-denied sandbox, pass `--hmi` to dcan_probe.py with
the source tree and the bundled Resources/Firmware directory. This copies
the backend and runtime into a disposable directory, builds the board
plugins there and runs the Nav cold tuner test with native audio and EDMA.
A successful exit checks tuning and the virtual exchange only.

US P0478T Nav reached 88.3 FM, 540 AM and 1170 AM on the display and
receiver 0x63, retained 1170 past tick 110000 and returned to Menu.
There were 310 guest TX completions on 11 IDs (services set plus 665)
and 32 IF2 reads. No 66C, 67D, 680 or 682 guest TX appeared. The virtual
peer finished at round 15551, before FM selection at tick 53964.
The desktop local_services configuration substitutes dsi.root for BAP
readiness. Navigation startup timed out and no route was exercised.
File browser timeouts also raised session exceptions. This run cannot
establish stock cluster support or rule it out on hardware.

### Native BAP proxy and coding comparison

Add `--hmi --bap --cluster bap` to the disposable probe. The shim
appends the stock iMX6.bap proxy and dsi.bapkombi dependency, retaining
the desktop root binding. Gating the whole root on BAP caused early
domain timeouts and one missing key panel listener. The private guest
now waits up to 20 seconds for the panel and samples cached ASL coding
again at key events. The cluster option uses a private NAR coding file,
sets long station info, Audio/Nav pages and CAN graphics. The alternative
`--cluster ddp2` selects the DDP2 bit and needs separate qualification.

US Nav BAP run confirmed the ASL bytes 19/20/22 as 16/50/C1 hex,
J5e.Bap.ready, and native 88300, 540 and 1170 kHz requests. The menu
returned at tick 111200. All 315 guest TX completions belonged to the
same 11 IDs as the desktop baseline. The 32 IF2 reads include synthetic
cluster replies. No native 66C/67D or 680/682 TX was observed.
J5 BAP readiness and ASL coding do not prove BAP function registration
or synchronization with an instrument cluster.

### Dispatcher trace and independent guest display

Use `--hmi --bap --cluster bap --trace-bap` only in the isolated bench.
The disposable Java probe looks up BAPEventConstants on key events.
It inspects the dispatcher registry and installs a forwarding proxy
on its DSIBAP field, logging integer parameters and byte counts locally.
This observes calls after the first key, so startup traffic is outside
the observation window. The stock dispatcher at 1190001 reported an
available service and registered PQ AudioSD (49) and NavSD (50).
The generic OSGi listener list was empty even with both units registered.

The startup IF2 fixture still checks synthetic FM1 and Main. A second
peer in guest_display.hpp takes only guest controller writes on 66C/67D,
including after the scripted exchange ends. Its replies go to a separate
host Session. The host test feeds FM2 and Pine to verify the independent
draw path. These are test inputs, never evidence of firmware output.

### Simulated BAP stack and native HMI output

Use --trace-bap --peer in addition to --hmi --bap --cluster bap.
The observer also follows each unit's cached service. The ASL thread
queries state and exercises GET for Audio 21 and Nav 17. Without stack
readiness both reject the request in TopState. A single --peer-ready
notification starts function lists but both units return to not ready.

Use --peer-service instead of --peer-ready to model readiness and
acknowledgements entirely inside the disposable guest for units 49/50.
The native units reported setHMIState 2 and published Audio 21 and
inactive Nav 17. This is spontaneous output, not a successful GET.
GET produced error 65 and array acknowledgements for function 22 were
unhandled. The probe returns 2 for incomplete guest transport.

Compile replay_hmi.cpp with C++17 and pipe that run's local console.txt
to stdin. It consumes the unsegmented Audio 21 status bytes from J9.
The independent simulated cluster drew 88.3, 540 and 1170 in sequence
with no protocol errors in the sanitized run. There were no guest CAN
writes for 66C/67D. The peer model intercepts those service requests,
so the replay tests the HMI payload and DDP display, not physical TX.

### Runtime M30 CAN bridge hook (emulation proof)

Offline inspection of P0478T US Nav M30 RAM confirmed zero DDP (`0x680`–`0x683`)
support and no raw CAN IPC in stock CarCom, while M30 executes out of DDR RAM
(`0x80300000..0x80590000`) shared with J5 A8 (`on -f J5` over Qnet).

`m30_hook.c` (compiled with `arm-none-eabi-gcc` to 488 bytes at `0x80596000`
with shared ring buffer `M30BridgeShm` at `0x80595000`) hooks three verified
4-byte `bl` sites in M30 RAM (zero flash changes, transparent passthrough when
`shm->active == 0`):
- `0x803f64e0` (`bl 0x80439340` → `rx_filter_hook`): accepts `0x681`/`0x683` in DCAN0 ISR.
- `0x803f6514` (`bl 0x80405d04` → `rx_dispatch_hook`): captures `0x681`/`0x683` into `rx_ring`, scales raw `0x635` dimmer ahead of `mDimmung`, and translates raw `0x5C1` MFD Up/Down (`0x22`/`0x23` → `0x02`/`0x03`) ahead of `mMFL_Tasten` when `audio_page_active == 1`.
- `0x80481856` (`bl 0x8044eb78` → `tick_tx_hook`): drains `tx_ring` (`0x680`/`0x682`) through M30's own `getCanDriver()` (`0x80467028`) and `sendCanFrame()` (`0x80488586`).

Run in a network-denied sandbox:
```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' python3 -B dcan_probe.py ../../source "$FIRMWARE" --m30-bridge
```
Verified services-mode result (`exit 0`):
- Real M30 DCAN TX: `0x680` (18 frames), `0x682` (31 frames); IF2 RX `0x681`/`0x683` (`rx_ddp=29`, `tx_ddp=34`).
- `ClusterSim` rendered Audio `"88.3 FM"` (`aud_draws=1, aud_err=0`) and Nav `"Main St"` + 500 ft + Left arrow (`nav_draws=1, nav_err=0`).
- Raw `0x635` (`64 00 00`) decoded by real M30 `mDimmung` as `6400d0`; raw `0x5C1` (`22 00 00 00`) decoded by real M30 `mMFL_Tasten` as `00000200`.
- Full `--hmi --bap --cluster bap --trace-bap --peer --peer-service --m30-bridge` ran 111,000 ticks with 152 real M30 `0x680` DCAN TX frames and live J9 HMI stations (`88.3`, `540`, `1170`) drawn onto `ClusterSim` with `err=0` (note: an intermittent `LIVE-INPUT:78` Menu timing race in `test-pq-audio.py` can occur when `--trace-bap` reflects on the first key).

Remaining work before any radio package:
- Verify clean install/uninstall and cache coherency on real P0478T hardware.

### Native J5 A8 QNX daemon and i.MX6 CarPlay/Android Auto BAP adapter

- `build_j5.sh` compiles `m30_hook.c` (488 bytes, embedded via `m30_hook_bin.h`),
  `qnx_crt1.S`, `qnx_libc_stub.c` (`SONAME=libc.so.3`), and `m30_bridge_j5.cpp`
  into a 36 KB QNX Neutrino 6.5 ARMv7 ELF (`DT_INTERP=/usr/lib/ldqnx.so.2`,
  `DT_NEEDED=libc.so.3` only, zero `libstdc++`).
- `m30_bridge_j5` runs on J5 A8 via `on -f J5 /tmp/m30_bridge_j5` (`--check`,
  `--uninstall`, `--duration-ms=N`, `--bap=PATH`), maps M30 DDR uncached via
  `mmap_device_memory(PROT_NOCACHE)`, verifies the 3 stock P0478T M30 BL sites,
  tails binary BAP records `[0xBA, unit, port, len, data...]` from
  `/tmp/legacy_can.bap`, runs `legacy::Session`, and restores stock M30 on exit.
- `LegacyCanBapBridge.java` (J9 Foundation 1.1 compatible, zero `StringBuilder`)
  hooks `BAPDispatcherTarget` + `AudioSDFunctionControlUnit` (49) and
  `NavSDFunctionControlUnit` (50) on i.MX6, keeps both units in `RunningState`
  without a BAP cluster, and forwards `requestByteSequence` and `request(int)`
  from Factory Radio/Media/Nav as well as PQ Patches CarPlay & Android Auto
  (`mst2-cluster-nav.jar`: AudioSD fct 21, NavSD fct 17 `RouteGuidanceStatus`,
  fct 18 7-byte PQ `DistanceToNextManeuver`, fct 19/20 street names, fct 23
  `ManeuverDescriptor` raw and BAP `StatusArray`) to `/net/J5/tmp/legacy_can.bap`.
- Verified live on real J5 A8 QNX (`on -f J5 /tmp/m30_bridge_j5`) in emulation:
  `CHECK_RC=0`, `RUN_RC=0`, `POST_RC=0`, `rx_ddp=35`, `tx_ddp=49` (`680: 20`,
  `682: 29`), `ClusterSim` Audio `[Queen | Bohemian Rha]` (`err=0`), Nav
  `[500 ft | Oak Ave]` + Left arrow (`309` lit pixels, `err=0`), and `mDimmung = 6400d0`.
