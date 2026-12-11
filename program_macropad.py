"""Program a CH57x macro pad (USB 1189:8890, "MINI KeyBoard") so its keys send the mode hotkeys.

Default: key 1 -> Ctrl+Alt+1 (mode 1), key 2 -> Ctrl+Alt+2 (mode 2), key 3 -> Ctrl+Alt+3 (mode 3)

    python program_macropad.py                       # default bindings above
    python program_macropad.py 1=ctrl+alt+1 2=ctrl+alt+2 3=ctrl+alt+3
    python program_macropad.py knob-ccw=volumedown knob-cw=volumeup knob-press=mute

Keys are numbered from 1 (top-left, row by row). The bindings are stored in the pad itself;
the previous bindings of the keys you set are overwritten (others are left alone).

Protocol (8890 variant) as documented by kriomant/ch57x-keyboard-tool (MIT):
64-byte HID output reports, report id 0x03, on the vendor interface (MI_01).
"""
import sys
import time

import hid

VID, PID = 0x1189, 0x8890
MODS = {"ctrl": 0x01, "shift": 0x02, "alt": 0x04, "win": 0x08,
        "rctrl": 0x10, "rshift": 0x20, "ralt": 0x40, "rwin": 0x80}
MEDIA = {"play": 0xCD, "next": 0xB5, "prev": 0xB6, "stop": 0xB7, "mute": 0xE2,
         "volumeup": 0xE9, "volumedown": 0xEA}
KNOB = {"knob-ccw": 13, "knob-press": 14, "knob-cw": 15,
        "knob2-ccw": 16, "knob2-press": 17, "knob2-cw": 18}


def keycode(name):
    name = name.lower()
    if len(name) == 1 and name.isalpha():
        return 0x04 + ord(name) - ord("a")
    if len(name) == 1 and name.isdigit():
        return 0x27 if name == "0" else 0x1E + int(name) - 1
    if name.startswith("f") and name[1:].isdigit() and 1 <= int(name[1:]) <= 24:
        n = int(name[1:])
        return 0x3A + n - 1 if n <= 12 else 0x68 + n - 13
    named = {"enter": 0x28, "esc": 0x29, "backspace": 0x2A, "tab": 0x2B, "space": 0x2C,
             "insert": 0x49, "home": 0x4A, "pageup": 0x4B, "delete": 0x4C, "end": 0x4D,
             "pagedown": 0x4E, "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52}
    if name in named:
        return named[name]
    raise ValueError(f"unknown key '{name}'")


def open_vendor_iface():
    for d in hid.enumerate(VID, PID):
        if d["interface_number"] == 1 and d["usage_page"] == 0xFF00:
            h = hid.device()
            h.open_path(d["path"])
            return h
    raise RuntimeError("Macro pad 1189:8890 not found (is it plugged in?)")


def send(h, payload):
    pkt = bytes(payload).ljust(64, b"\0")  # byte 0 (0x03) is the HID report id
    if h.write(pkt) < 64:
        raise RuntimeError("write to macro pad failed")
    time.sleep(0.03)


def bind(h, key_id, spec, layer=0):
    spec = spec.lower()
    lk = (layer + 1) << 4
    send(h, [0x03, 0xFE, layer + 1, 0x01, 0x01])                      # start
    if spec in MEDIA:
        code = MEDIA[spec]
        send(h, [0x03, key_id, lk | 0x02, code & 0xFF, code >> 8])     # media key
    else:
        parts = spec.split("+")
        mods = 0
        for p in parts[:-1]:
            mods |= MODS[p]
        send(h, [0x03, key_id, lk | 0x01, 1, 0])                       # empty entry (required)
        send(h, [0x03, key_id, lk | 0x01, 1, 1, mods, keycode(parts[-1])])
    send(h, [0x03, 0xAA, 0xAA])                                        # finish


def main(argv):
    bindings = argv or ["1=ctrl+alt+1", "2=ctrl+alt+2", "3=ctrl+alt+3"]
    h = open_vendor_iface()
    try:
        for b in bindings:
            target, spec = b.split("=", 1)
            key_id = KNOB[target] if target in KNOB else int(target)
            if not 1 <= key_id <= 21:
                raise ValueError(f"bad key '{target}'")
            bind(h, key_id, spec)
            print(f"key {target} -> {spec}")
    finally:
        h.close()


if __name__ == "__main__":
    main(sys.argv[1:])
