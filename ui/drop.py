"""给 Tk 顶层窗口挂 Windows 原生拖拽（WM_DROPFILES）。

纯 ctypes，不引第三方库；任何一步失败都返回 False，界面退回「浏览…」按钮。
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

WM_DROPFILES = 0x0233
GA_ROOT = 2
GWLP_WNDPROC = -4
_MAX_WALK = 6

_LRESULT = ctypes.c_ssize_t
_WNDPROC = ctypes.WINFUNCTYPE(
    _LRESULT, wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM
)

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)

_user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
_user32.GetAncestor.restype = wintypes.HWND
_user32.GetParent.argtypes = [wintypes.HWND]
_user32.GetParent.restype = wintypes.HWND
_user32.CallWindowProcW.argtypes = [
    ctypes.c_void_p, wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM
]
_user32.CallWindowProcW.restype = _LRESULT
_user32.DefWindowProcW.argtypes = [
    wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM
]
_user32.DefWindowProcW.restype = _LRESULT

if hasattr(_user32, "SetWindowLongPtrW"):
    _set_wndproc = _user32.SetWindowLongPtrW
else:  # 32 位 Python
    _set_wndproc = _user32.SetWindowLongW
_set_wndproc.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
_set_wndproc.restype = ctypes.c_void_p

_shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
_shell32.DragAcceptFiles.restype = None
_shell32.DragQueryFileW.argtypes = [
    wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT
]
_shell32.DragQueryFileW.restype = wintypes.UINT
_shell32.DragFinish.argtypes = [wintypes.HANDLE]
_shell32.DragFinish.restype = None

_ALIVE: list = []          # 回调对象必须保住引用，否则被回收就会崩


def _paths(hdrop) -> list:
    total = _shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
    out = []
    for i in range(total):
        need = _shell32.DragQueryFileW(hdrop, i, None, 0) + 1
        buf = ctypes.create_unicode_buffer(need)
        _shell32.DragQueryFileW(hdrop, i, buf, need)
        out.append(buf.value)
    return out


class _Hook:
    def __init__(self, hwnd, on_files):
        self.hwnd = hwnd
        self.on_files = on_files
        self._proc = _WNDPROC(self._dispatch)
        self._old = _set_wndproc(hwnd, GWLP_WNDPROC, ctypes.cast(self._proc, ctypes.c_void_p))

    def _dispatch(self, hwnd, msg, wparam, lparam):
        if msg == WM_DROPFILES:
            drop = wintypes.HANDLE(wparam)
            try:
                found = _paths(drop)
            finally:
                _shell32.DragFinish(drop)
            try:
                self.on_files(found)
            except Exception:
                pass
            return 0
        if self._old:
            return _user32.CallWindowProcW(self._old, hwnd, msg, wparam, lparam)
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def enable_drop(win, on_files) -> bool:
    """给窗口挂拖拽；成功返回 True。on_files 收一个路径列表。"""
    try:
        win.update_idletasks()
        first = wintypes.HWND(int(win.winfo_id()))
        root = _user32.GetAncestor(first, GA_ROOT) or first
        chain = [root]
        node = first
        for _ in range(_MAX_WALK):
            if not node:
                break
            if node not in chain:
                chain.append(node)
            node = _user32.GetParent(node)
        for hwnd in chain:
            _shell32.DragAcceptFiles(hwnd, True)
            _ALIVE.append(_Hook(hwnd, on_files))
        return True
    except Exception:
        return False
