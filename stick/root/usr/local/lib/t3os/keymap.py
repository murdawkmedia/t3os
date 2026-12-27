"""The two xmodmap operations used by desktop_mcp on systems with only Xlib."""

import ctypes as c
import sys

x = c.CDLL("libX11.so.6")
x.XOpenDisplay.restype = c.c_void_p
x.XGetKeyboardMapping.restype = c.POINTER(c.c_ulong)
x.XKeysymToString.restype = c.c_char_p
x.XStringToKeysym.restype = c.c_ulong
screen = c.c_void_p(x.XOpenDisplay(None))
if not screen:
    sys.exit("cannot open the screen to read its keyboard")

if sys.argv[1:] == ["-pke"]:
    low, high, width = c.c_int(), c.c_int(), c.c_int()
    x.XDisplayKeycodes(screen, c.byref(low), c.byref(high))
    keys = x.XGetKeyboardMapping(screen, low.value, high.value - low.value + 1, c.byref(width))
    for code in range(low.value, high.value + 1):
        start = (code - low.value) * width.value
        row = keys[start:start + width.value]
        # Only a completely empty row is spare. Function keys use the first symbol.
        name = (x.XKeysymToString(row[0]) or b"NoSymbol").decode() if any(row) else ""
        print(f"keycode {code} = {name}")
else:
    for expr in sys.argv[2::2]:
        _, code, _, name = expr.split(" ")
        symbol = c.c_ulong(x.XStringToKeysym(name.encode()) if name else 0)
        x.XChangeKeyboardMapping(screen, int(code), 1, c.byref(symbol), 1)
x.XCloseDisplay(screen)
