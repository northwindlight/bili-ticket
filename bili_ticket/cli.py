"""命令行入口。

用法:
    abr check               检查依赖和 cookie 状态
    abr login               首次登录（终端显示二维码，手机扫码）
    abr renew               续期 cookie（无头浏览器，需已登录）
    abr download <url>      下载 B站视频
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from bili_ticket import __version__


def _default_config_dir() -> Path:
    """默认配置目录：$XDG_CONFIG_HOME/bili-ticket 或 ~/.config/...。"""
    base = os.environ.get("XDG_CONFIG_HOME", os.path.join(os.path.expanduser("~"), ".config"))
    return Path(base) / "bili-ticket"


def _default_cookie_file() -> Path:
    return _default_config_dir() / "cookies.txt"


def _default_profile_dir() -> Path:
    return _default_config_dir() / "chrome-profile"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="bili-ticket",
        description="B站 cookie 自动续期 + 视频下载工具",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--cookies", default=str(_default_cookie_file()),
        help="Netscape cookie 文件路径",
    )
    parser.add_argument(
        "--profile", default=str(_default_profile_dir()),
        help="Chromium profile 目录",
    )

    sub = parser.add_subparsers(dest="command", title="命令")

    # ---- check ----
    p_check = sub.add_parser("check", help="检查依赖和 cookie 状态")

    # ---- login ----
    p_login = sub.add_parser("login", help="首次登录（终端二维码 + 手机扫码）")

    # ---- renew ----
    p_renew = sub.add_parser("renew", help="续期 cookie（无头浏览器）")

    # ---- download ----
    p_dl = sub.add_parser("download", help="下载 B站视频")
    p_dl.add_argument("url", help="B站视频 URL 或 BV 号")
    p_dl.add_argument(
        "-o", "--output-dir", default=".",
        help="输出目录（默认当前目录）",
    )
    p_dl.add_argument(
        "--max-height", type=int, default=1080,
        help="最高分辨率（默认 1080）",
    )
    p_dl.add_argument(
        "--timeout", type=int, default=600,
        help="下载超时秒数（默认 600）",
    )

    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    # 确保配置目录存在。
    _default_config_dir().mkdir(parents=True, exist_ok=True)

    cookie_file = args.cookies
    profile_dir = args.profile

    if args.command == "check":
        _handle_check(cookie_file, profile_dir)

    elif args.command == "login":
        _handle_login(profile_dir, cookie_file)

    elif args.command == "renew":
        _handle_renew(profile_dir, cookie_file)

    elif args.command == "download":
        _handle_download(args.url, cookie_file, args.output_dir,
                         args.timeout, args.max_height)


def _handle_check(cookie_file: str, profile_dir: str) -> None:
    from bili_ticket.check import check_all, critical_failures, format_check_results

    print("🔍 检查依赖和状态…\n")
    results = check_all(cookie_file, profile_dir)
    print(format_check_results(results))

    if critical_failures(results):
        print("\n⚠️  关键依赖缺失，请先解决上述问题后再使用。")
        sys.exit(1)


def _handle_login(profile_dir: str, cookie_file: str) -> None:
    from bili_ticket.login import login

    print("🔑 登录 Bilibili…\n")
    if not login(profile_dir, cookie_file):
        sys.exit(1)


def _handle_renew(profile_dir: str, cookie_file: str) -> None:
    from bili_ticket.renew import renew

    print("🔄 续期 Bilibili cookie…\n")
    if not renew(profile_dir, cookie_file):
        sys.exit(1)


def _handle_download(url: str, cookie_file: str, output_dir: str,
                     timeout: int, max_height: int) -> None:
    from bili_ticket.download import download, is_bilibili_url

    if not is_bilibili_url(url):
        print(f"❌ {url!r} 不是有效的 B站视频链接或 BV 号", file=sys.stderr)
        sys.exit(1)

    path = download(url, cookie_file, output_dir, timeout, max_height)
    if path is None:
        sys.exit(1)


if __name__ == "__main__":
    main()
