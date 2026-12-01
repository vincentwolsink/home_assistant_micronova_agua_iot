# Fixture mode (development)

The integration can run against JSON register fixtures in
`custom_components/aguaiot/fixtures` instead of a live Agua IOT account. This
loads every fixture as its own device and never contacts the Agua IOT servers.

Enable it with the `AGUAIOT_FIXTURES` environment variable before starting
Home Assistant:

```bash
# Load every fixture from the default fixtures/ directory
AGUAIOT_FIXTURES=1 hass

# Relative paths are resolved against the current directory, the Home
# Assistant configuration directory and the integration directory
AGUAIOT_FIXTURES=fixtures hass

# Or load a specific directory or single fixture file
AGUAIOT_FIXTURES=/path/to/fixtures hass
AGUAIOT_FIXTURES=/path/to/fixtures/ravelli.json hass
```

Any existing config entry is used for the integration settings, but the
devices and register values come from the fixtures. Writes are simulated in
memory: values change after the next refresh, but nothing is written to the
fixture file or sent to a stove. Set `AGUAIOT_FIXTURES=0` (or unset it) to
return to live data.

## Finding a setting the register map does not list

The diagnostics of the integration export the last raw read of each device as
`raw_offsets` (offset to value), including offsets that no register in the map
uses. To find the offset of a setting that has no register (for example the
summer/winter season on some Nobis stoves):

1. Download the diagnostics (A).
2. Change only that setting on the stove display, wait 1-2 minutes, download
   again (B).
3. Set it back, wait 1-2 minutes, download a third time (C).
4. Run `python3 tools/diff_raw_offsets.py A.json B.json C.json` (add
   `--device NAME` when the account has more than one device).

The offsets that change from A to B and come back in C are the candidates; the
script also lists which register of the map uses each offset, if any. Offsets
from 32768 up are EEPROM: do not write to an offset you have not confirmed.

`raw_offsets` contains every value the device returned, including settings and
telemetry that the mapped registers do not show. Review a download before
sharing it, or share only the offsets the script reports.
