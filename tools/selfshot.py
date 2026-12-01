import ctypes
import os
import struct
import sys
import time
import zlib
from ctypes import wintypes as wt

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ui.gui as gui  # noqa: E402

A = sys.argv[1] if len(sys.argv) > 1 else ""
B = sys.argv[2] if len(sys.argv) > 2 else ""
NAME = sys.argv[3] if len(sys.argv) > 3 else "preview.png"

u = ctypes.windll.user32
g32 = ctypes.windll.gdi32


class BMIH(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


def write_png(path, w, h, rows):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + r for r in rows)
    blob = b"\x89PNG\r\n\x1a\n"
    blob += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    blob += chunk(b"IDAT", zlib.compress(raw, 6))
    blob += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(blob)


MODE = sys.argv[4] if len(sys.argv) > 4 else "150"

if MODE == "100":
    # 真实屏幕是 150%：在 App 建窗口之前把 tk scaling 压回 96dpi，字体与 px() 一起按 100% 重排
    import tkinter as tk

    _orig_init = tk.Tk.__init__

    def _patched(self, *a, **kw):
        _orig_init(self, *a, **kw)
        self.tk.call("tk", "scaling", 1.3333333)

    tk.Tk.__init__ = _patched

gui._dpi()
app = gui.App(A, B)
end = time.time() + 6
while time.time() < end and app._result is None:
    app.update()
    time.sleep(0.03)
app.update()
time.sleep(0.5)
app.update_idletasks()
HELP = len(sys.argv) > 5 and sys.argv[5] == "help"
if HELP:
    app._help()
    app.update()
    time.sleep(0.6)
    app.update()
app.geometry("+80+30")
app.update()
time.sleep(0.3)
app.update()

for _n, _w in (("badge", app._badge), ("detail", app._detail), ("hex", app._hex), ("status", app._status)):
    if _w.winfo_manager():
        print("diag", _n, "req", _w.winfo_reqwidth(), "actual", _w.winfo_width(), "x", _w.winfo_rootx() - app.winfo_rootx())
print("diag client", app.winfo_width(), app.winfo_height(), app.geometry())
px = app.px
if app._hex.winfo_manager():
    import tkinter.font as tkfont

    fnt = tkfont.Font(font=app._hex.cget("font"))
    rows = app._hex.get("1.0", "end-1c").splitlines()
    wide = max((fnt.measure(r) for r in rows), default=0)
    print("diag hex rows", len(rows), "maxline", wide, "avail", app._hex.winfo_width() - 2 * px(10))

hwnd = u.FindWindowW(None, "FileSame 帮助" if HELP else "FileSame")
rect = wt.RECT()
u.GetWindowRect(hwnd, ctypes.byref(rect))
w, h = rect.right - rect.left, rect.bottom - rect.top

hdc_win = u.GetWindowDC(hwnd)
hdc_mem = g32.CreateCompatibleDC(hdc_win)
hbm = g32.CreateCompatibleBitmap(hdc_win, w, h)
g32.SelectObject(hdc_mem, hbm)
ok = u.PrintWindow(hwnd, hdc_mem, 2) or u.PrintWindow(hwnd, hdc_mem, 0)

bmi = BMIH()
bmi.biSize = ctypes.sizeof(BMIH)
bmi.biWidth = w
bmi.biHeight = -h
bmi.biPlanes = 1
bmi.biBitCount = 32
bmi.biCompression = 0
buf = ctypes.create_string_buffer(w * h * 4)
g32.GetDIBits(hdc_mem, hbm, 0, h, buf, ctypes.byref(bmi), 0)

rows = []
data = buf.raw
for y in range(h):
    off = y * w * 4
    src = data[off : off + w * 4]
    row = bytearray(w * 4)
    row[0::4] = src[2::4]
    row[1::4] = src[1::4]
    row[2::4] = src[0::4]
    row[3::4] = b"\xff" * w
    rows.append(bytes(row))

out = NAME if os.path.isabs(NAME) else os.path.join(os.getcwd(), NAME)
write_png(out, w, h, rows)
app.destroy()
print("saved", out, w, h, "printwindow", ok)
