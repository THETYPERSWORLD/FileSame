"""两个文件是否一致的判定内核：只算结果，不打印、不弹窗、不依赖界面。"""

from __future__ import annotations

import hashlib
import os
import stat
import time
from dataclasses import dataclass

CHUNK = 8 << 20          # 每块 8 MiB
SAMPLE = 64              # 差异处取样字节数

_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


@dataclass
class Result:
    verdict: str                    # "same" | "different" | "error"
    size_a: int = -1
    size_b: int = -1
    sha_a: str = ""
    sha_b: str = ""
    first_diff: int | None = None
    hex_a: bytes = b""
    hex_b: bytes = b""
    note: str = ""
    error: str = ""
    elapsed_ms: int = 0
    bytes_read: int = 0

    @property
    def is_same(self) -> bool:
        return self.verdict == "same"


def human_size(n: int) -> str:
    if n is None or n < 0:
        return "—"
    v = float(n)
    i = 0
    while v >= 1024 and i < len(_UNITS) - 1:
        v /= 1024
        i += 1
    if i == 0:
        return f"{int(v)} {_UNITS[i]}"
    if v < 10:
        return f"{v:.2f} {_UNITS[i]}"
    return f"{v:.1f} {_UNITS[i]}"


def short_sha(sha: str, width: int = 16) -> str:
    if not sha:
        return "—"
    if width >= len(sha):
        return sha
    return sha[:width] + "…"


def _long(path: str) -> str:
    """给超过 MAX_PATH 的绝对路径加长路径前缀，避免长路径打不开。"""
    if os.name != "nt":
        return path
    try:
        p = os.path.abspath(path)
    except (OSError, ValueError):
        return path
    if p.startswith("\\\\?\\"):
        return p
    if len(p) < 240:
        return p
    if p.startswith("\\\\"):
        return "\\\\?\\UNC\\" + p[2:]
    return "\\\\?\\" + p


def _plain(path: str) -> str:
    """去掉长路径前缀，用于报错信息。"""
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    if path.startswith("\\\\?\\"):
        return path[4:]
    return path


def _elapsed(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def _read(fh, n: int) -> bytes:
    """尽量读满 n 字节（普通文件一般一次就够，这里防短读）。"""
    parts = []
    got = 0
    while got < n:
        buf = fh.read(n - got)
        if not buf:
            break
        parts.append(buf)
        got += len(buf)
    if not parts:
        return b""
    if len(parts) == 1:
        return parts[0]
    return b"".join(parts)


def _same_identity(pa: str, pb: str, sa, sb) -> bool:
    if os.path.normcase(os.path.abspath(pa)) == os.path.normcase(os.path.abspath(pb)):
        return True
    ino_a = getattr(sa, "st_ino", 0)
    ino_b = getattr(sb, "st_ino", 0)
    return bool(ino_a) and ino_a == ino_b and getattr(sa, "st_dev", 0) == getattr(sb, "st_dev", 0)


def compare(a, b, chunk: int = CHUNK, sample: int = SAMPLE, progress=None) -> Result:
    """比较两个文件。

    progress(done, total) 会在每读一块后回调，供界面显示进度。
    只读一遍：等长时同一趟循环里同时算 SHA-256 和定位首个不同字节。
    """
    t0 = time.perf_counter()
    res = Result(verdict="error")
    pa, pb = _long(os.fspath(a)), _long(os.fspath(b))

    for p in (pa, pb):
        try:
            os.stat(p)
        except FileNotFoundError:
            res.error = f"文件不存在：{_plain(p)}"
            res.elapsed_ms = _elapsed(t0)
            return res
        except OSError as exc:
            res.error = f"无法访问 {_plain(p)}：{exc.strerror or exc}"
            res.elapsed_ms = _elapsed(t0)
            return res

    sa, sb = os.stat(pa), os.stat(pb)
    res.size_a, res.size_b = sa.st_size, sb.st_size

    if stat.S_ISDIR(sa.st_mode) or stat.S_ISDIR(sb.st_mode):
        res.error = "这是文件夹，只比较文件"
        res.elapsed_ms = _elapsed(t0)
        return res

    if _same_identity(pa, pb, sa, sb):
        res.verdict = "same"
        res.note = "同一个文件（路径相同或硬链接），未读内容"
        res.elapsed_ms = _elapsed(t0)
        return res

    if sa.st_size != sb.st_size:
        res.verdict = "different"
        res.note = "大小不同，未读内容"
        res.elapsed_ms = _elapsed(t0)
        return res

    ha, hb = hashlib.sha256(), hashlib.sha256()
    first = None
    hex_a = hex_b = b""
    read = 0
    total = sa.st_size
    note = ""

    try:
        with open(pa, "rb") as fa, open(pb, "rb") as fb:
            while True:
                ca = _read(fa, chunk)
                cb = _read(fb, chunk)
                if not ca and not cb:
                    break
                ha.update(ca)
                hb.update(cb)
                if len(ca) != len(cb):
                    note = "读取长度不一致，文件可能在被写入"
                    read += len(ca)
                    break
                if first is None and ca != cb:
                    x = int.from_bytes(ca, "big") ^ int.from_bytes(cb, "big")
                    i = len(ca) - (x.bit_length() + 7) // 8
                    first = read + i
                    hex_a = ca[i:i + sample]
                    hex_b = cb[i:i + sample]
                read += len(ca)
                if progress is not None:
                    progress(read, total)
    except PermissionError as exc:
        res.error = f"没有权限，或被其他程序独占：{exc.strerror or exc}"
        res.elapsed_ms = _elapsed(t0)
        return res
    except OSError as exc:
        res.error = f"读取失败：{exc.strerror or exc}"
        res.elapsed_ms = _elapsed(t0)
        return res

    res.sha_a, res.sha_b = ha.hexdigest(), hb.hexdigest()
    res.bytes_read = read
    res.elapsed_ms = _elapsed(t0)

    if first is not None:
        res.verdict = "different"
        res.first_diff = first
        res.hex_a, res.hex_b = hex_a, hex_b
    elif res.sha_a == res.sha_b:
        res.verdict = "same"
    else:
        res.verdict = "different"
        note = "SHA-256 不同，但读取期间文件被改动，未能定位差异"

    if read != total:
        more = "读取长度与开始时的大小不符，文件可能在被写入"
        note = f"{note}；{more}" if note else more
    res.note = note
    return res
