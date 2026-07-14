"""B站视频下载器 —— 基于 yt-dlp + 续期 cookie 的示例。

从 auto_bilibili_renewal 续期后的 cookie 文件读取登录态，调用 yt-dlp 下载
B站视频。支持完整的 BV 号和 URL。1080p 及以下自动选择最佳画质。

这是一个"用法示例"——展示续期 cookie 的下游用途。也可以独立使用。
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from bili_ticket.cookie_io import has_sessdata, sessdata_expired

# BV 号格式（10 位 Base58）。
_BV_RE = re.compile(r"^BV[0-9A-Za-z]{10}$")

# bilibili URL 模式。
_BILI_URL_RE = re.compile(r"^(?:https?://)?(?:www\.)?bilibili\.com/")

# yt-dlp 输出中的进度行。
_PROGRESS_RE = re.compile(r"\[download\]\s+(\d+\.?\d*)%")
_DEST_RE = re.compile(r"\[download\]\s+Destination:\s+(.+)")
_ALREADY_RE = re.compile(r"has already been downloaded")


def normalize_url(raw: str) -> str:
    """把 BV 号或短 URL 规整为完整 HTTPS URL。"""
    raw = raw.strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if _BV_RE.match(raw):
        return f"https://www.bilibili.com/video/{raw}"
    return f"https://{raw}"


def is_bilibili_url(s: str) -> bool:
    """判断是否像 B站视频链接或 BV 号。"""
    return bool(_BILI_URL_RE.match(s.strip()) or _BV_RE.match(s.strip()))


def download(
    url: str,
    cookie_file: str | Path,
    output_dir: str | Path = ".",
    timeout: int = 600,
    max_height: int = 1080,
) -> str | None:
    """下载 B站视频到 output_dir，返回文件路径；失败打印错误并返回 None。

    Args:
        url: B站视频 URL 或纯 BV 号。
        cookie_file: Netscape cookie 文件路径（需含有效 SESSDATA）。
        output_dir: 输出目录。
        timeout: yt-dlp 超时秒数。
        max_height: 最高分辨率（默认 1080p）。

    Returns:
        下载的 mp4 文件绝对路径，失败返回 None。
    """
    url = normalize_url(url)

    # —— 前置 cookie 检查 ——
    cf = Path(cookie_file)
    if not cf.exists():
        print(f"❌ cookie 文件 {cookie_file} 不存在，请先运行 login 或 renew",
              file=sys.stderr)
        return None
    if not has_sessdata(cf):
        print(f"❌ cookie 文件中无 SESSDATA，请先运行 login 登录 B站",
              file=sys.stderr)
        return None
    expired = sessdata_expired(cf)
    if expired:
        print(f"❌ SESSDATA 已过期，请重新运行 login 登录", file=sys.stderr)
        return None

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = str(int(time.time()))
    output_tpl = str(out_dir / f"bilibili_{ts}_%(title)s.%(ext)s")

    fmt = f"bestvideo[height<={max_height}]+bestaudio/best[height<={max_height}]"

    cmd = [
        "yt-dlp",
        "--no-playlist",
        "--merge-output-format", "mp4",
        "-f", fmt,
        "-o", output_tpl,
        "--cookies", str(cf),
        "--newline",
        "--no-mtime",
        "--retries", "5",
        "--fragment-retries", "5",
        url,
    ]

    print(f"📥 下载: {url}", file=sys.stderr)
    print(f"   {' '.join(cmd[:6])} ...", file=sys.stderr)

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,  # yt-dlp 把进度打到 stderr，合并
            text=True,
            bufsize=1,
        )

        destination: str | None = None
        already = False

        # 实时读取输出。
        for line in proc.stdout:  # type: ignore[union-attr]
            line = line.rstrip()
            if not line:
                continue

            # 捕获目标文件路径。
            if m := _DEST_RE.search(line):
                destination = m.group(1)
                print(f"   → {Path(destination).name}", file=sys.stderr)
            elif _ALREADY_RE.search(line):
                already = True
                print(f"   ⏭ 文件已存在，跳过下载", file=sys.stderr)
            elif m := _PROGRESS_RE.search(line):
                pct = float(m.group(1))
                bar = _progress_bar(pct)
                print(f"\r   [{bar}] {pct:5.1f}%", end="", file=sys.stderr, flush=True)
            else:
                # 其他信息行。
                if any(kw in line.lower() for kw in (
                    "error", "fail", "warning", "http 403", "http 404",
                    "login", "account", "cookie"
                )):
                    print(f"   ⚠️  {line}", file=sys.stderr)

        proc.wait(timeout=timeout)

        # 打印换行（进度条没有换行符）。
        print("", file=sys.stderr)

        if proc.returncode != 0:
            if already and destination:
                print(f"✅ 文件已存在: {destination}")
                return destination
            print(f"❌ yt-dlp 退出码 {proc.returncode}", file=sys.stderr)
            return None

    except subprocess.TimeoutExpired:
        proc.kill()
        print(f"\n❌ 下载超时（{timeout}s）", file=sys.stderr)
        return None
    except FileNotFoundError:
        print("❌ yt-dlp 未安装，请运行: pip install yt-dlp", file=sys.stderr)
        return None
    except Exception as e:
        print(f"❌ 下载出错: {e}", file=sys.stderr)
        return None

    # 确认文件存在。
    if not destination or not os.path.isfile(destination):
        print("❌ 下载完成但未找到输出文件", file=sys.stderr)
        return None

    size_mb = os.path.getsize(destination) / (1024 * 1024)
    print(f"✅ 下载完成: {destination} ({size_mb:.1f} MB)")
    return destination


def _progress_bar(pct: float, width: int = 30) -> str:
    """简单的 ASCII 进度条。"""
    filled = int(width * pct / 100)
    return "█" * filled + "░" * (width - filled)


def format_size(n: int) -> str:
    """字节数 → 人类可读的大小字符串。"""
    if n >= 1 << 30:
        return f"{n / (1 << 30):.1f} GB"
    if n >= 1 << 20:
        return f"{n / (1 << 20):.1f} MB"
    if n >= 1 << 10:
        return f"{n / (1 << 10):.1f} KB"
    return f"{n} B"
