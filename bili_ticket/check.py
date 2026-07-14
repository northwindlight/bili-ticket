"""依赖检查：验证运行所需的外部程序、文件和网络连通性。

在续期 / 下载之前跑一遍，提前暴露问题而不是跑到一半才崩。
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
from dataclasses import dataclass
from pathlib import Path

from bili_ticket.cookie_io import cookie_status, has_sessdata, sessdata_expired


@dataclass
class DepResult:
    name: str       # 人类可读的检查项名称
    ok: bool        # 是否通过
    detail: str     # 详情（通过时是路径，失败时是原因）
    critical: bool = False  # 关键依赖（失败则不应继续）


def find_chromium() -> str | None:
    """在 PATH 和常见路径中查找可用的 Chromium/Chrome 二进制。

    返回绝对路径，未找到返回 None。
    """
    # 先查 PATH。
    for name in ("chromium", "chromium-browser", "google-chrome",
                 "chrome", "google-chrome-stable"):
        p = shutil.which(name)
        if p:
            return p

    # 再查绝对路径。
    for p in (
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
        "/snap/bin/chromium",
        "/usr/bin/chrome",
    ):
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p

    return None


def check_tcp(host: str, port: int, timeout: float = 5.0) -> bool:
    """TCP 端口连通性检查。"""
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        return True
    except OSError:
        return False


def check_all(cookie_file: str | Path,
              profile_dir: str | Path) -> list[DepResult]:
    """运行全部依赖检查，返回结果列表。

    采用收集模式：不会在第一个失败项就退出，而是收集所有问题一次性报告，
    方便用户一次修完。
    """
    results: list[DepResult] = []

    # —— Chromium ——
    chromium = find_chromium()
    if chromium:
        results.append(DepResult("Chromium", True, chromium))
    else:
        results.append(DepResult(
            "Chromium", False,
            "未找到 chromium/chrome（续期/登录功能需要）\n"
            "    安装：sudo apt install chromium",
            critical=True,
        ))

    # —— yt-dlp ——
    ytdlp = shutil.which("yt-dlp")
    if ytdlp:
        results.append(DepResult("yt-dlp", True, ytdlp))
    else:
        # yt-dlp 不是关键依赖——仅下载功能需要
        results.append(DepResult(
            "yt-dlp", False,
            "未找到（下载视频需要）→ pip install yt-dlp",
        ))

    # —— Cookie 文件 ——
    cf = Path(cookie_file)
    if cf.exists():
        ok = has_sessdata(cf)
        expired = sessdata_expired(cf)
        detail = cookie_status(cf)
        if expired:
            ok = False
        results.append(DepResult("Cookie 文件", ok, detail, critical=True))
    else:
        results.append(DepResult(
            "Cookie 文件", False,
            f"{cookie_file} 不存在（运行 login 或 renew 创建）",
            critical=True,
        ))

    # —— Profile 目录 ——
    pd = Path(profile_dir)
    if pd.exists():
        results.append(DepResult("Chrome Profile", True, str(pd)))
    else:
        results.append(DepResult(
            "Chrome Profile", False,
            f"{profile_dir} 不存在（运行 login 创建）",
        ))

    # —— B站连通性 ——
    if check_tcp("www.bilibili.com", 443):
        results.append(DepResult("B站连通性", True, "bilibili.com 可达"))
    else:
        results.append(DepResult(
            "B站连通性", False,
            "无法连接 bilibili.com:443（检查网络 / DNS / 代理）",
        ))

    # —— qrencode（登录用，非关键） ——
    qr = shutil.which("qrencode")
    if qr:
        results.append(DepResult("qrencode", True, qr))
    else:
        results.append(DepResult(
            "qrencode", False,
            "未找到（login 命令将退化为打印原始链接）→ sudo apt install qrencode",
        ))

    return results


def format_check_results(results: list[DepResult]) -> str:
    """格式化检查结果为人类可读的字符串。"""
    lines: list[str] = []
    all_ok = True
    for r in results:
        icon = "✅" if r.ok else "❌"
        tag = " [关键]" if (not r.ok and r.critical) else ""
        lines.append(f"  {icon} {r.name}:{tag} {r.detail}")
        if not r.ok:
            all_ok = False
    if all_ok:
        lines.append("\n🎉 所有检查通过！")
    else:
        lines.append("\n⚠️  存在未通过的检查项，请先解决后再使用。")
    return "\n".join(lines)


def critical_failures(results: list[DepResult]) -> list[DepResult]:
    """返回关键检查失败项。"""
    return [r for r in results if not r.ok and r.critical]
