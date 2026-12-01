"""FileSame 入口。

python main.py                 打开窗口
python main.py A B             打开窗口并把两个路径填好（拖到 filesame.bat 上就是这条路）
python main.py --cli A B       纯文本输出 + 退出码，不开窗口
"""

from __future__ import annotations

import argparse
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from core.compare import compare, human_size  # noqa: E402

_EXIT = {"same": 0, "different": 1, "error": 2}


def _utf8_console() -> None:
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


def _attach_console() -> None:
    """windowed 打包后 sys.stdout 是 None；--cli 时挂到父控制台，脚本才能真正拿到输出。"""
    if os.name != "nt":
        return
    try:
        import ctypes

        if not ctypes.windll.kernel32.AttachConsole(-1):  # ATTACH_PARENT_PROCESS
            return
        for name in ("stdout", "stderr"):
            if getattr(sys, name) is None:
                setattr(sys, name, open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1))
        _utf8_console()
    except Exception:
        pass


def _text(res) -> str:
    if res.verdict == "error":
        return f"无法比较：{res.error}"
    head = "一致" if res.verdict == "same" else "不一致"
    lines = [head, f"  大小 A {human_size(res.size_a)} / B {human_size(res.size_b)}"]
    if res.note:
        lines.append(f"  说明 {res.note}")
    if res.sha_a:
        lines.append(f"  SHA-256 A {res.sha_a}")
        lines.append(f"  SHA-256 B {res.sha_b}")
    if res.first_diff is not None:
        lines.append(f"  首个差异 偏移 {res.first_diff:,} (0x{res.first_diff:08X})")
        lines.append(f"    A {res.hex_a.hex(' ')}")
        lines.append(f"    B {res.hex_b.hex(' ')}")
    lines.append(f"  耗时 {res.elapsed_ms} ms · 读出 {human_size(res.bytes_read)}")
    return "\n".join(lines)


def _json(res) -> str:
    return json.dumps(
        {
            "verdict": res.verdict,
            "size_a": res.size_a,
            "size_b": res.size_b,
            "sha256_a": res.sha_a,
            "sha256_b": res.sha_b,
            "first_diff": res.first_diff,
            "hex_a": res.hex_a.hex(),
            "hex_b": res.hex_b.hex(),
            "elapsed_ms": res.elapsed_ms,
            "note": res.note,
            "error": res.error,
        },
        ensure_ascii=False,
        indent=2,
    )


def main(argv=None) -> int:
    _utf8_console()
    ap = argparse.ArgumentParser(prog="filesame", description="判断两个文件是否完全一致")
    ap.add_argument("a", nargs="?", help="文件 A")
    ap.add_argument("b", nargs="?", help="文件 B")
    ap.add_argument("--cli", action="store_true", help="纯文本输出 + 退出码，不开窗口")
    ap.add_argument("--json", action="store_true", help="配合 --cli 输出 JSON")
    args = ap.parse_args(argv)

    if args.cli:
        _attach_console()
        if not args.a or not args.b:
            ap.error("--cli 需要两个文件路径")
        res = compare(args.a, args.b)
        text = _json(res) if args.json else _text(res)
        if res.verdict == "error":
            print(text, file=sys.stderr)
        else:
            print(text)
        return _EXIT[res.verdict]

    from ui.gui import run

    return run(args.a or "", args.b or "")


if __name__ == "__main__":
    raise SystemExit(main())
