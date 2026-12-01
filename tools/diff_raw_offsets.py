#!/usr/bin/env python3
"""Find the offset of a stove setting that the register map does not list (for example the season).

Download the Home Assistant diagnostics of the integration three times, changing only that setting on the display:

    A: setting in state 1 (for example summer)
    B: setting in state 2 (for example winter)   -> wait 1-2 minutes after the change, then download
    C: setting back in state 1                   -> wait 1-2 minutes, then download

Usage:  python3 tools/diff_raw_offsets.py [--device NAME] A.json B.json C.json

With more than one device in the downloads, --device is required and the same device is used in all three files.

It prints the offsets that changed from A to B and came back in C (candidates), the ones that changed A to B and also
differ in C (changing anyway: temperatures, counters, clock), the offsets missing from some downloads, and which
register of the map, if any, uses each offset.
"""

import argparse
import json
import sys


def load(path, device):
    with open(path) as f:
        data = json.load(f)
    # Home Assistant wraps the integration diagnostics in a "data" key
    data = data.get("data", data)
    raw = data.get("raw_offsets")
    if not raw:
        sys.exit(
            f"{path}: no 'raw_offsets' in the diagnostics (it needs an integration version that exports them)"
        )
    if device is None:
        if len(raw) > 1:
            sys.exit(
                f"{path}: more than one device ({', '.join(raw)}): choose one with --device"
            )
        device = next(iter(raw))
    elif device not in raw:
        sys.exit(f"{path}: no device '{device}' (devices: {', '.join(raw)})")
    offsets = {int(k): v for k, v in raw[device].items()}
    registers = data.get("devices", {}).get(device, {})
    owners = {}
    for key, reg in registers.items():
        if isinstance(reg, dict) and "offset" in reg:
            owners.setdefault(int(reg["offset"]), []).append(key)
    return device, offsets, owners


def fmt(value):
    return "-" if value is None else str(value)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--device",
        help="device name, as in the diagnostics (required with more devices)",
    )
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("c")
    args = parser.parse_args(argv)

    device, a, owners = load(args.a, args.device)
    _, b, _ = load(args.b, device)
    _, c, _ = load(args.c, device)

    candidates, noisy, missing = [], [], []
    for k in sorted(set(a) | set(b) | set(c)):
        va, vb, vc = a.get(k), b.get(k), c.get(k)
        row = (k, va, vb, vc)
        if None in (va, vb, vc):
            missing.append(row)
        elif va != vb and va == vc:
            candidates.append(row)
        elif va != vb or va != vc:
            noisy.append(row)

    def line(row):
        k, va, vb, vc = row
        mapped = ", ".join(owners.get(k, [])) or "-"
        return f"  offset {k:>6}  A={fmt(va):<6} B={fmt(vb):<6} C={fmt(vc):<6}  mapped: {mapped}"

    print(f"device: {device}")
    print(f"offsets read: A {len(a)}, B {len(b)}, C {len(c)}")
    print("\nCANDIDATES (A != B, C == A): the setting is probably one of these")
    for row in candidates:
        print(line(row))
    if not candidates:
        print(
            "  none: the setting is not in the values read, or it changed together with other values"
        )
    print(f"\nCHANGING ANYWAY ({len(noisy)}): ignore unless the candidates are empty")
    for row in noisy[:60]:
        print(line(row))
    if len(noisy) > 60:
        print(f"  ... and {len(noisy) - 60} more")
    if missing:
        print(f"\nNOT IN EVERY DOWNLOAD ({len(missing)}): read failed or not returned")
        for row in missing[:20]:
            print(line(row))
        if len(missing) > 20:
            print(f"  ... and {len(missing) - 20} more")


if __name__ == "__main__":
    main()
