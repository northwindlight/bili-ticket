"""无头自动续签 B站 cookie。

用持久化 Chromium profile 起一次无头浏览器，访问 B站首页让前端 JS 自己续
bili_ticket（约每 3 天过期）、必要时也延长 SESSDATA，然后把最新 cookie 导出
成 Netscape 格式供 yt-dlp / curl_cffi 等工具使用。

前提：profile 目录中已有登录态（通过 login 命令获得）。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from bili_ticket.check import find_chromium
from bili_ticket.cookie_io import Cookie, write_netscape

# 与系统 Chromium 版本对齐的 UA。不含 HeadlessChrome 标识，避免被风控识别。
CHROME_UA = (
    "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36"
)

# 页面加载后留给续签 JS 的落地时间。
RENEW_WAIT_SEC = 3.0


def renew(profile_dir: str | Path, cookie_file: str | Path) -> bool:
    """续期 B站 cookie：无头访问首页 → 导出 cookie。

    Args:
        profile_dir: Playwright 持久化 profile 目录（需已有登录态）。
        cookie_file: 导出的 Netscape cookie 文件路径。

    Returns:
        True 表示续期成功并已导出。
    """
    pd = Path(profile_dir)
    if not pd.exists():
        print(f"❌ profile 目录 {pd} 不存在，请先运行 login 登录", file=sys.stderr)
        return False

    chromium = find_chromium()
    if not chromium:
        print("❌ 未找到 Chromium，无法续期", file=sys.stderr)
        return False

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(pd),
            executable_path=chromium,
            headless=True,
            user_agent=CHROME_UA,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        page = ctx.new_page()

        # 访问首页，触发前端续签 JS。
        try:
            page.goto("https://www.bilibili.com/", wait_until="networkidle",
                       timeout=30_000)
        except Exception:
            # networkidle 可能超时（B站首页太重），不影响续签。
            pass

        page.wait_for_timeout(int(RENEW_WAIT_SEC * 1000))

        raw_cookies = ctx.cookies()
        ctx.close()

    # 转换并过滤。
    cookies: list[Cookie] = []
    for c in raw_cookies:
        if "bilibili.com" not in c.get("domain", ""):
            continue
        cookies.append(Cookie(
            domain=c.get("domain", ""),
            path=c.get("path", "/"),
            secure=c.get("secure", False),
            expires=int(c.get("expires", 0)) if c.get("expires") and c["expires"] > 0 else 0,
            name=c["name"],
            value=c["value"],
        ))

    if not cookies:
        print("❌ 未获取到任何 bilibili cookie，profile 可能已损坏", file=sys.stderr)
        return False

    names = {c.name for c in cookies}
    if "SESSDATA" not in names:
        print("❌ profile 已失效（无 SESSDATA），请重新运行 login 登录",
              file=sys.stderr)
        return False

    _ = write_netscape(cookies, cookie_file)

    has_ticket = "bili_ticket" in names
    print(f"✅ 续期完成 → {cookie_file}")
    print(f"   SESSDATA ✓  {'bili_ticket ✓' if has_ticket else 'bili_ticket ✗（续期可能未生效）'}")
    return True
