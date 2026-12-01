"""FileSame 主窗口：只负责界面，判定全部交给 core.compare。"""

from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, ttk

from core.compare import compare, human_size
from ui.drop import enable_drop

_BG = "#f6f7f9"
_CARD = "#ffffff"
_LINE = "#e4e6ea"
_INK = "#111827"
_MUTED = "#6b7280"
_FAINT = "#9aa1ac"
_ACCENT = "#2563eb"
_ACCENT_D = "#1d4ed8"
_ACCENT_OFF = "#a8bdf0"
_OK = "#15803d"
_OK_BG = "#e9f6ee"
_BAD = "#b91c1c"
_BAD_BG = "#fcecec"
_WARN = "#a16207"
_WARN_BG = "#fdf4e3"

_VERSION = "1.0.0"

_ICON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "filesame.ico")
if not os.path.isfile(_ICON) and getattr(sys, "_MEIPASS", None):  # 打包后图标在 _MEIPASS 根
    _ICON = os.path.join(sys._MEIPASS, "filesame.ico")

_F = "Microsoft YaHei UI"
_MONO = "Consolas"

_Z = 1.0  # 界面整体缩放：1.0 时正文字号与资源管理器一致（9pt）


def _clean(path: str) -> str:
    """去掉首尾空白和引号（从地址栏复制来的路径常带引号）。"""
    return (path or "").strip().strip('"').strip("'").strip()


def _hex_rows(tag: str, data: bytes, per_line: int = 12) -> list:
    """把一侧的差异字节按每行 16 字节排好，窄窗口下也不会横向溢出。"""
    rows = []
    for i in range(0, len(data), per_line):
        head = f"{tag}  " if i == 0 else "   "
        rows.append(head + data[i : i + per_line].hex(" "))
    return rows


def _work_area() -> int:
    """任务栏之外的可用屏幕高度；拿不到就返回 0，由调用方退回整屏。"""
    try:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            return int(rect.bottom - rect.top)
    except Exception:
        pass
    return 0


def _dpi() -> None:
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


class _Pill(tk.Canvas):
    """圆角小块：既当结论徽标，也当主按钮（Tk 原生没有圆角）。"""

    def __init__(
        self, parent, text, font, fill, fg, command=None, padx=10, pady=2, radius=7, hover=None,
        stretch=False, outline=None,
    ):
        super().__init__(
            parent,
            bg=parent["bg"],
            highlightthickness=0,
            bd=0,
            cursor="hand2" if command else "arrow",
        )
        self._font = tkfont.Font(family=font[0], size=font[1], weight=font[2] if len(font) > 2 else "normal")
        self._text = text
        self._fill = fill
        self._fg = fg
        self._hover = hover
        self._outline = outline
        self._stretch = stretch
        self._command = command
        self._enabled = True
        self._text_id = None
        self._padx, self._pady, self._radius = padx, pady, radius
        self._draw()
        if stretch:
            self.bind("<Configure>", self._resize)
        if command:
            self.bind("<Button-1>", self._press)
            self.bind("<Enter>", lambda _e: self._enabled and self._paint(self._hover or self._fill))
            self.bind("<Leave>", lambda _e: self._paint(self._idle_fill()))

    def set(self, text=None, fill=None, fg=None) -> None:
        if text is not None:
            self._text = text
        if fill is not None:
            self._fill = fill
        if fg is not None:
            self._fg = fg
        self._size = None
        self._draw()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.config(cursor="hand2" if enabled else "arrow")
        self._paint(self._idle_fill())
        if self._text_id is not None:
            self.itemconfig(self._text_id, fill=self._fg if enabled else _FAINT)

    def _idle_fill(self) -> str:
        if self._enabled:
            return self._fill
        return _ACCENT_OFF if self._fill == _ACCENT else "#e5e8ee"

    def _resize(self, event) -> None:
        if event.width > 1:
            self._draw(event.width)

    def _alive(self) -> bool:
        """控件或它的 Tcl 命令已经销毁时返回 False（关闭弹窗后回调仍可能被派发）。"""
        try:
            return bool(self.winfo_exists())
        except tk.TclError:
            return False

    def _paint(self, fill: str) -> None:
        if self._shape is None or not self._alive():
            return
        try:
            self.itemconfig(self._shape, fill=fill)
        except tk.TclError:
            pass

    def _press(self, _event) -> None:
        if not self._enabled:
            return
        self._paint(_ACCENT_D)
        self._command()
        self._paint(self._hover or self._fill)  # 命令可能已销毁本控件（如关闭弹窗）

    def _draw(self, width: float = 0) -> None:
        if not self._alive():
            return
        natural = self._font.measure(self._text) + 2 * self._padx
        h = self._font.metrics("linespace") + 2 * self._pady
        if self._stretch:
            w = max(int(width or self.winfo_width()), natural)
            if int(self.cget("height")) != h:
                self.configure(height=h)
        else:
            w = natural
            self.configure(width=w, height=h)
        if getattr(self, "_size", None) == (w, h):
            return
        self._size = (w, h)
        self.delete("all")
        r = min(self._radius, h / 2.0)
        pts = [
            r, 0, w - r, 0, w, 0, w, r, w, h - r, w, h, w - r, h,
            r, h, 0, h, 0, h - r, 0, r, 0, 0,
        ]
        self._shape = self.create_polygon(
            pts, smooth=True, fill=self._idle_fill(), outline=self._outline or "", width=1 if self._outline else 0
        )
        self._text_id = self.create_text(w / 2, h / 2, text=self._text, font=self._font, fill=self._fg)


class App(tk.Tk):
    def __init__(self, a: str = "", b: str = ""):
        super().__init__()
        self.withdraw()  # 先搭好再显示，避免启动时先弹出小窗再变大
        self.title("FileSame")
        if os.path.isfile(_ICON):
            try:
                self.iconbitmap(_ICON)
            except Exception:
                pass
        self._s = 1.0
        try:
            self._s = max(1.0, float(self.tk.call("tk", "scaling")) / (96.0 / 72.0))
        except Exception:
            pass
        self.geometry(f"{self.px(550)}x{self.px(570)}")
        self.minsize(self.px(480), self.px(460))
        self.configure(bg=_BG)

        self._q: queue.Queue = queue.Queue()
        self._comparing = False
        self._token = 0
        self._last_key = None
        self._result = None
        self._var_a = tk.StringVar(value=a)
        self._var_b = tk.StringVar(value=b)

        self._build()
        self._watch()
        self._poll()
        if not enable_drop(self, self._on_drop):
            self._status.config(text="拖拽不可用，请用「浏览」选择文件")
        self._fit(first=True)
        self.deiconify()

    def px(self, value: float) -> int:
        return int(round(value * self._s * _Z))

    def _font(self, size: int, weight: str = "normal", family: str = _F) -> tuple:
        """字号跟着界面缩放一起放大，字体层级关系保持不变。"""
        return (family, int(round(size * _Z)), weight)

    # ---------- 组件小件 ----------

    def _button(self, parent, text, command):
        """行内小按钮（定位 / 浏览）：保持轻量文字按钮的样子。"""
        return tk.Button(
            parent,
            text=text,
            command=command,
            font=self._font(9),
            bg=parent["bg"],
            fg=_MUTED,
            activebackground="#e9ebf0",
            activeforeground=_INK,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            padx=self.px(8),
            pady=self.px(3),
        )

    # ---------- 布局 ----------

    def _build(self) -> None:
        root = tk.Frame(self, bg=_BG)
        root.pack(fill="both", expand=True, padx=self.px(20), pady=self.px(14))

        rows = tk.Frame(root, bg=_BG)
        rows.pack(fill="x")
        for i, (label, var) in enumerate((("文件 1", self._var_a), ("文件 2", self._var_b))):
            self._file_row(rows, i, label, var)

        foot = tk.Frame(root, bg=_BG)
        foot.pack(side="bottom", fill="x", pady=(self.px(10), 0))
        self._status = tk.Label(foot, text="就绪", anchor="w", font=self._font(8), bg=_BG, fg=_FAINT)
        self._status.pack(side="left")
        self._bar = ttk.Progressbar(foot, mode="determinate", length=self.px(90), maximum=100)

        actions = tk.Frame(root, bg=_BG)
        actions.pack(side="bottom", fill="x", pady=(self.px(14), 0))
        for col in range(4):
            actions.columnconfigure(col, weight=1, uniform="act")
        self._btn_go = _Pill(
            actions, "开始比较", self._font(9, "bold"), _ACCENT, "#ffffff",
            command=lambda: self._compare(True), padx=self.px(18), pady=self.px(8),
            radius=self.px(8), hover=_ACCENT_D, stretch=True,
        )
        self._btn_go.grid(row=0, column=0, sticky="ew", padx=(0, self.px(6)))
        _Pill(
            actions, "清除", self._font(9), _CARD, _INK,
            command=self._clear, padx=self.px(18), pady=self.px(8),
            radius=self.px(8), hover="#eef1f6", stretch=True, outline=_LINE,
        ).grid(row=0, column=1, sticky="ew", padx=(self.px(3), self.px(3)))
        _Pill(
            actions, "复制结论", self._font(9), _CARD, _INK,
            command=self._copy, padx=self.px(18), pady=self.px(8),
            radius=self.px(8), hover="#eef1f6", stretch=True, outline=_LINE,
        ).grid(row=0, column=2, sticky="ew", padx=(self.px(3), self.px(3)))
        _Pill(
            actions, "帮助", self._font(9), _CARD, _INK,
            command=self._help, padx=self.px(18), pady=self.px(8),
            radius=self.px(8), hover="#eef1f6", stretch=True, outline=_LINE,
        ).grid(row=0, column=3, sticky="ew", padx=(self.px(6), 0))

        card = tk.Frame(root, bg=_CARD, highlightbackground=_LINE, highlightthickness=1)
        card.pack(fill="both", expand=True, pady=(self.px(14), 0))

        self._empty = tk.Frame(card, bg=_CARD)
        tk.Label(self._empty, text="把两个文件拖进这个窗口", font=self._font(10), bg=_CARD, fg=_MUTED).pack(
            pady=(0, self.px(3))
        )
        tk.Label(
            self._empty,
            text="也可以点「浏览」选择；任意文件类型，逐字节比对",
            font=self._font(8),
            bg=_CARD,
            fg=_FAINT,
        ).pack()

        self._panel = tk.Frame(card, bg=_CARD)

        top = tk.Frame(self._panel, bg=_CARD)
        top.pack(fill="x", padx=self.px(18), pady=(self.px(16), 0))
        self._badge = _Pill(
            top, "", self._font(13, "bold"), _CARD, _MUTED, padx=self.px(12), pady=self.px(3), radius=self.px(40)
        )
        self._badge.pack(anchor="w")
        self._detail = tk.Label(
            top, text="", font=self._font(9), bg=_CARD, fg=_MUTED, wraplength=self.px(310), justify="left"
        )
        self._detail.pack(anchor="w", pady=(self.px(7), 0))

        meta = tk.Frame(self._panel, bg=_CARD)
        meta.pack(fill="x", padx=self.px(18), pady=(self.px(14), 0))
        meta.columnconfigure(1, weight=1)
        self._meta_caps = []
        meta.bind("<Configure>", self._wrap_meta)
        self._cell_sha_a = self._meta_row(meta, 0, "SHA-256 文件 1")
        self._cell_sha_b = self._meta_row(meta, 1, "SHA-256 文件 2")
        self._cell_diff = self._meta_row(meta, 2, "首个差异")

        self._hex_box = tk.Frame(self._panel, bg=_CARD)
        self._hex_caption = tk.Label(self._hex_box, text="", font=self._font(8), bg=_CARD, fg=_FAINT, anchor="w")
        self._hex_caption.pack(fill="x")
        self._hex = tk.Text(
            self._hex_box,
            height=3,
            font=self._font(9, family=_MONO),
            bg="#fafbfc",
            fg=_INK,
            relief="flat",
            bd=0,
            wrap="none",
            padx=self.px(10),
            pady=self.px(6),
            state="disabled",
        )
        self._hex.pack(fill="x")

        self._show_empty()
        self.after(0, self._fit)

    def _file_row(self, parent, row: int, label: str, var: tk.StringVar) -> None:
        wrap = tk.Frame(parent, bg=_BG)
        wrap.grid(row=row, column=0, sticky="ew", pady=(0, self.px(6)))
        parent.columnconfigure(0, weight=1)
        wrap.columnconfigure(1, weight=1)
        tk.Label(wrap, text=label, width=6, anchor="w", font=self._font(9), bg=_BG, fg=_MUTED).grid(
            row=0, column=0, sticky="w"
        )
        entry = tk.Entry(
            wrap,
            textvariable=var,
            font=self._font(9),
            bg=_CARD,
            fg=_INK,
            relief="flat",
            bd=0,
            insertbackground=_INK,
            highlightthickness=1,
            highlightbackground=_LINE,
            highlightcolor=_ACCENT,
        )
        entry.grid(row=0, column=1, sticky="ew", ipady=self.px(4), padx=(0, self.px(4)))
        self._button(wrap, "定位", lambda v=var: self._reveal(v.get())).grid(row=0, column=2)
        self._button(wrap, "浏览", lambda v=var: self._browse(v)).grid(row=0, column=3)

    def _meta_row(self, parent, row: int, caption: str) -> tk.Label:
        """「标签 + 值」两列；值放完整 SHA-256，宽度不够时自动折行。"""
        cap = tk.Label(parent, text=caption, anchor="nw", font=self._font(8), bg=_CARD, fg=_FAINT)
        cap.grid(row=row, column=0, sticky="w", pady=(0, self.px(4)))
        value = tk.Label(
            parent, text="—", anchor="w", justify="left", font=self._font(9, family=_MONO), bg=_CARD, fg=_INK
        )
        value.grid(row=row, column=1, sticky="ew", padx=(self.px(14), 0), pady=(0, self.px(4)))
        self._meta_caps.append(cap)
        return value

    def _wrap_meta(self, event) -> None:
        """按可用宽度给 SHA 值设置折行宽度，窗口再窄也不会把哈希截断。"""
        try:
            cap = max((lbl.winfo_width() for lbl in self._meta_caps), default=self.px(90))
            avail = max(self.px(140), event.width - cap - self.px(14) - 2)
            for lbl in (self._cell_sha_a, self._cell_sha_b, self._cell_diff):
                if int(lbl.cget("wraplength")) != avail:
                    lbl.config(wraplength=avail)
        except Exception:
            pass

    def _show_empty(self) -> None:
        self._panel.pack_forget()
        self._empty.pack(expand=True)
        self._fit()

    def _show_panel(self) -> None:
        self._empty.pack_forget()
        if not self._panel.winfo_manager():
            self._panel.pack(fill="x", pady=(0, self.px(14)))

    def _fit(self, first: bool = False) -> None:
        """窗口默认给足空间；内容变多时只往下长，不再自动缩小回去。"""
        try:
            self.update_idletasks()
            limit = (_work_area() or self.winfo_screenheight()) - 80
            for _ in range(12):
                if self.winfo_reqheight() <= limit or not self._hex.winfo_manager():
                    break
                rows = int(self._hex.cget("height"))
                if rows <= 2:
                    break
                self._hex.configure(height=rows - 1)
                self.update_idletasks()
            need = min(self.winfo_reqheight(), limit)
            if first:
                h = min(max(self.px(570), need), limit)  # 首次在显示前一次定好尺寸
                self.geometry(f"{self.px(550)}x{h}")
            elif need > self.winfo_height():
                self.geometry(f"{self.winfo_width()}x{need}")
        except Exception:
            pass

    # ---------- 交互 ----------

    def _browse(self, var: tk.StringVar) -> None:
        current = _clean(var.get())
        path = filedialog.askopenfilename(title="选择文件", initialdir=os.path.dirname(current) or None)
        if path:
            var.set(path)

    def _on_drop(self, paths) -> None:
        files = [p for p in paths if os.path.isfile(p)][:2]
        if not files:
            return
        self._var_a.set(files[0])
        if len(files) > 1:
            self._var_b.set(files[1])
        self._last_key = None
        self._compare(True)

    def _compare(self, force: bool = False) -> None:
        a, b = _clean(self._var_a.get()), _clean(self._var_b.get())
        self._var_a.set(a)
        self._var_b.set(b)
        if not a or not b:
            self._status.config(text="两个文件都要选")
            return
        if self._comparing:
            return
        self._comparing = True
        self._token += 1
        token = self._token
        self._last_key = (a, b)
        self._btn_go.set_enabled(False)
        self._show_panel()
        self._badge.set(text="比较中…", fill=_CARD, fg=_FAINT)
        self._detail.config(text="")
        self._cell_sha_a.config(text="…")
        self._cell_sha_b.config(text="…")
        self._cell_diff.config(text="…")
        self._hex_box.pack_forget()
        self._status.config(text="读取中…")
        self._bar.pack(side="right")
        self._bar["value"] = 0

        def work() -> None:
            try:
                res = compare(a, b, progress=lambda done, total: self._q.put(("p", token, done, total)))
                self._q.put(("d", token, res))
            except Exception as exc:  # 界面不能因为一个异常卡死
                self._q.put(("e", token, str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self) -> None:
        try:
            while True:
                item = self._q.get_nowait()
                kind = item[0]
                if item[1] != self._token:
                    continue  # 清除或换了文件后，旧任务的结果直接丢掉
                if kind == "p":
                    done, total = item[2], item[3]
                    if total:
                        self._bar["value"] = done * 100.0 / total
                        self._status.config(text=f"读取中 {human_size(done)} / {human_size(total)}")
                elif kind == "d":
                    self._render(item[2])
                else:
                    self._comparing = False
                    self._btn_go.set_enabled(True)
                    self._badge.set(text="出错", fill=_WARN_BG, fg=_WARN)
                    self._detail.config(text=item[2])
                    self._status.config(text="出错了")
                    self._bar.pack_forget()
        except queue.Empty:
            pass
        self.after(120, self._poll)

    def _watch(self) -> None:
        try:
            if not self._comparing:
                a, b = _clean(self._var_a.get()), _clean(self._var_b.get())
                if a and b and (a, b) != self._last_key and os.path.isfile(a) and os.path.isfile(b):
                    self._compare()
        finally:
            self.after(600, self._watch)

    def _render(self, res) -> None:
        self._result = res
        self._comparing = False
        self._btn_go.set_enabled(True)
        self._bar.pack_forget()
        self._show_panel()

        if res.verdict == "same":
            self._badge.set(text="一致", fill=_OK_BG, fg=_OK)
            if res.note and "同一个文件" in res.note:
                detail = "两个路径指向同一个文件，无需读取"
            else:
                detail = res.note or "逐字节相同，内容完全一致"
        elif res.verdict == "different":
            self._badge.set(text="不一致", fill=_BAD_BG, fg=_BAD)
            if res.size_a != res.size_b:
                detail = f"大小不同：{human_size(res.size_a)} 对 {human_size(res.size_b)}，未读内容即可判定"
            elif res.first_diff is not None:
                detail = f"内容不同，第 {res.first_diff:,} 字节起（0x{res.first_diff:08X}）"
            else:
                detail = res.note or "内容不同"
        else:
            self._badge.set(text="无法比较", fill=_WARN_BG, fg=_WARN)
            detail = res.error or res.note or "未知原因"
        self._detail.config(text=detail)

        self._cell_sha_a.config(text=res.sha_a or "—")
        self._cell_sha_b.config(text=res.sha_b or "—")
        self._cell_diff.config(
            text=f"{res.first_diff:,}  ·  0x{res.first_diff:08X}" if res.first_diff is not None else "—"
        )

        if res.hex_a or res.hex_b:
            hex_a, hex_b = res.hex_a[:32], res.hex_b[:32]
            shown = min(32, max(len(hex_a), len(hex_b)))
            self._hex_caption.config(text=f"差异处起各 {shown} 字节（偏移 {res.first_diff:,}）")
            rows = _hex_rows("1", hex_a) + _hex_rows("2", hex_b)
            self._hex.config(state="normal", height=max(2, len(rows)))
            self._hex.delete("1.0", "end")
            self._hex.insert("end", "\n".join(rows))
            self._hex.config(state="disabled")
            self._hex_box.pack(fill="x", padx=self.px(18), pady=(self.px(14), self.px(4)))
        else:
            self._hex_box.pack_forget()

        size = (
            human_size(res.size_a)
            if res.size_a == res.size_b
            else f"{human_size(res.size_a)} / {human_size(res.size_b)}"
        )
        self._status.config(text=f"{size} · {res.elapsed_ms} ms · 读出 {human_size(res.bytes_read)}")
        self._fit()

    def _clear(self) -> None:
        """清空两个路径和结果，回到刚打开时的样子。"""
        self._token += 1  # 正在跑的比较作废
        self._comparing = False
        self._btn_go.set_enabled(True)
        self._bar.pack_forget()
        self._result = None
        self._last_key = None
        self._var_a.set("")
        self._var_b.set("")
        self._show_empty()
        self._status.config(text="就绪")

    def _help(self) -> None:
        """软件介绍、用法和版本号；模态窗口，Esc 或按钮关闭。"""
        win = tk.Toplevel(self)
        win.withdraw()  # 先隐藏，摆好位置再显示，避免先闪在左上角再跳过去
        win.title("FileSame 帮助")
        win.configure(bg=_BG)
        win.transient(self)
        win.resizable(False, False)
        if os.path.isfile(_ICON):
            try:
                win.iconbitmap(_ICON)
            except Exception:
                pass

        body = tk.Frame(win, bg=_BG)
        body.pack(padx=self.px(24), pady=self.px(20))
        tk.Label(
            body, text=f"FileSame {_VERSION}", font=self._font(12, "bold"), bg=_BG, fg=_INK, anchor="w"
        ).pack(fill="x")
        tk.Label(
            body, text="逐字节比较两个文件是否一致（初始版本）", font=self._font(9), bg=_BG, fg=_MUTED, anchor="w"
        ).pack(fill="x", pady=(self.px(2), self.px(14)))

        tips = (
            "怎么用\n"
            "· 把两个文件拖进窗口，或点「浏览」分别选择\n"
            "· 两边都选好后自动比较，也可以点「开始比较」\n"
            "· 「复制结论」把判定结果和完整 SHA-256 复制到剪贴板\n"
            "· 路径框右边「定位」在资源管理器里选中该文件\n"
            "· 拖拽失效时用「浏览」；比较不限文件类型\n"
            "\n"
            "判定规则\n"
            "· 两个路径指向同一个文件：直接判一致，不读内容\n"
            "· 大小不同：直接判不一致，不读内容\n"
            "· 大小相同：8 MiB 分块流式读，同一趟算两边 SHA-256\n"
            "· 哈希相同即逐字节一致；不同则给出首个差异偏移与十六进制\n"
            "\n"
            "信息\n"
            f"· 版本 {_VERSION}（初始版本）\n"
            "· 纯本地工具，不联网、不上传任何文件\n"
            "· 命令行：filesame.bat --cli 文件1 文件2（一致 0 / 不一致 1 / 出错 2）"
        )
        tk.Label(
            body, text=tips, justify="left", anchor="w", font=self._font(9), bg=_BG, fg=_INK,
            wraplength=self.px(430),
        ).pack(fill="x")

        close = _Pill(
            body, "关闭", self._font(9, "bold"), _ACCENT, "#ffffff", command=win.destroy,
            padx=self.px(20), pady=self.px(6), radius=self.px(8), hover=_ACCENT_D,
        )
        close.pack(anchor="e", pady=(self.px(16), 0))

        win.bind("<Escape>", lambda _e: win.destroy())
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        x = max(0, self.winfo_rootx() + (self.winfo_width() - w) // 2)
        y = max(0, self.winfo_rooty() + (self.winfo_height() - h) // 3)
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.deiconify()
        win.lift()
        win.grab_set()
        close.focus_set()

    def _copy(self) -> None:
        res = self._result
        if res is None:
            self._status.config(text="还没有结果")
            return
        head = {"same": "一致", "different": "不一致"}.get(res.verdict, "无法比较")
        lines = [
            head,
            f"文件 1 {human_size(res.size_a)}  SHA-256 {res.sha_a or '—'}",
            f"文件 2 {human_size(res.size_b)}  SHA-256 {res.sha_b or '—'}",
        ]
        if res.first_diff is not None:
            lines.append(f"首个差异 {res.first_diff:,} (0x{res.first_diff:08X})")
        if res.note:
            lines.append(f"说明 {res.note}")
        if res.error:
            lines.append(f"原因 {res.error}")
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self._status.config(text="结论已复制到剪贴板")

    def _reveal(self, path: str) -> None:
        path = _clean(path)
        if not path or not os.path.exists(path):
            self._status.config(text="路径不存在")
            return
        try:
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        except OSError as exc:
            self._status.config(text=f"打不开：{exc}")


def run(a: str = "", b: str = "") -> int:
    _dpi()
    try:  # 让任务栏用应用自己的图标，而不是 python.exe 的
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FileSame.App")
    except Exception:
        pass
    App(a, b).mainloop()
    return 0
