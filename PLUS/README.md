# Build the combined installer offline

Use Python 3.9 or later from the repository root. Provide a local copy of the full US Volkswagen PQ 0478T update. Reading a .7z archive requires 7zz or 7z on PATH. Alternatively, pass a directory containing the extracted update with both inner archives intact, `cpuplus_hmipq_NAR_stdPQ_stdPlus_vw_20_default.tar.gz` and `cpuplus_sal_20_default.tar.gz`.

```sh
python3 verify.py
python3 PLUS/build.py /path/to/MST2_US_VW_PQ_P0478T_3G0919360JP.7z ../PQ-Patches-Combined.zip
python3 tests/plus.py ../PQ-Patches-Combined.zip
```

Choose a new output filename for each build. The builder reads firmware members as data, checks source and delta SHA-256 values, applies seven binary deltas and verifies each output against the manifests. It includes the NAV base and the PLUS files in one ZIP. Keep the update, generated ZIP and radio backups local. Follow [card preparation and recovery](../README.md#prepare-the-sd-cards). Never copy the overlay alone.

## Experimental PLUS port

Both variants report H29.319.93. Six matching native files select the payload. PLUS has its own Java image check, receiver override, cluster JAR, skin1 resources, configuration and startup guard. The shared phone and audio libraries are reused. The two Java sources here document the PLUS changes in the prebuilt JAR delta. Editing them alone does not rebuild that delta.

The NAR non-navigation binding retains the factory compass and operation state and exposes five phone guidance functions. These cover guidance status, distance to the next maneuver, maneuver description, turn information and destination estimates. The bridge prefers active Android Auto guidance over CarPlay. It cannot add NavSD capability to a compass-only instrument cluster. Actual cluster negotiation, phone behavior and boot recovery still need bench testing.

The PLUS CN dots port adapts 40 views in the 915-entry view archive, extends the existing image set by 109 and updates the animation and configuration resources. Only the factory PLUS configuration listed in [validation](../VALIDATION.md) is supported.
