"""B站扫码登录——终端二维码 + 持久化 profile。

复用 passport 二维码 API + qrencode 的老办法，会话使用 Playwright 持久化上下文
（系统 Chromium，不下 Playwright 自带浏览器包）。登录态存进 profile 目录，之后
renew 命令靠它自动续签；同时导出一份 Netscape cookie 给下载等工具用。

必须在终端里跑（二维码实时显示供手机扫码）。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from bili_ticket.check import find_chromium
from bili_ticket.cookie_io import Cookie, has_sessdata, write_netscape

GEN = "https://passport.bilibili.com/x/passport-login/web/qrcode/generate"
POLL = "https://passport.bilibili.com/x/passport-login/web/qrcode/poll"

CHROME_UA = (
    "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36"
)

LOGIN_TIMEOUT = 180  # 扫码超时（秒）
POLL_INTERVAL = 2    # 轮询间隔（秒）


def render_qr(url: str) -> None:
    """用 qrencode 在终端渲染二维码；若不可用则退化为打印原始链接。"""
    if shutil.which("qrencode"):
        p = subprocess.run(
            ["qrencode", "-t", "UTF8", "-s", "1", "-m", "2", url],
            capture_output=True, text=True,
        )
        if p.returncode == 0:
            print(p.stdout, flush=True)
            return
    print(f"[!] qrencode 不可用，原始链接：\n{url}", flush=True)


def login(profile_dir: str | Path, cookie_file: str | Path) -> bool:
    """扫码登录 B站：在终端显示二维码，手机扫码确认。

    登录成功后 profile 和 cookie 文件都会持久化。
    如果 profile 已经登录（有 SESSDATA），直接导出 cookie 不重扫。

    Returns:
        True 表示登录成功并已导出 cookie。
    """
    pd = Path(profile_dir)
    pd.mkdir(parents=True, exist_ok=True)

    chromium = find_chromium()
    if not chromium:
        print("❌ 未找到 Chromium，无法登录", file=sys.stderr)
        print("   安装：sudo apt install chromium", file=sys.stderr)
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

        # 预热：访问首页拿 buvid 等设备指纹。
        try:
            page.goto("https://www.bilibili.com/",
                       wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass

        # 已是登录态就直接导出。
        if any(c["name"] == "SESSDATA" for c in ctx.cookies()):
            raw_cookies = ctx.cookies()
            ctx.close()

            cookies = _playwright_to_cookies(raw_cookies)
            _ = write_netscape(cookies, cookie_file)
            print(f"✅ profile 已是登录态，直接导出 cookie → {cookie_file}")
            return True

        # —— 走扫码流程 ——
        j = ctx.request.get(GEN).json()
        if j.get("code") != 0:
            print(f"❌ 生成二维码失败: {j.get('message')}", file=sys.stderr)
            ctx.close()
            return False

        data = j["data"]
        print("\n📷 用 Bilibili App 扫码登录：\n", flush=True)
        render_qr(data["url"])
        print("", flush=True)

        deadline = time.time() + LOGIN_TIMEOUT
        last = None
        while time.time() < deadline:
            resp = ctx.request.get(
                POLL, params={"qrcode_key": data["qrcode_key"]}
            ).json()
            d = resp.get("data", {})
            code = d.get("code")

            if code != last:
                msgs = {
                    86101: "  ⏳ 等待扫码…",
                    86090: "  📱 已扫码，请在手机上确认…",
                    0:      "  ✅ 登录成功！",
                    86038: "  ❌ 二维码已过期，请重跑",
                }
                msg = msgs.get(code, f"  ❓ code={code} {d.get('message', '')}")
                print(msg, flush=True)
                last = code

            if code == 0:
                break
            if code == 86038:
                ctx.close()
                print("二维码已过期，请重新运行 login", file=sys.stderr)
                return False

            time.sleep(POLL_INTERVAL)
        else:
            print("  ⏰ 超时", flush=True)
            ctx.close()
            return False

        # 确认登录成功。
        raw_cookies = ctx.cookies()
        ctx.close()

        if not any(c["name"] == "SESSDATA" for c in raw_cookies):
            print("❌ 轮询成功但未拿到 SESSDATA，登录未完成", file=sys.stderr)
            return False

        cookies = _playwright_to_cookies(raw_cookies)
        names = write_netscape(cookies, cookie_file)

        print(f"\n📝 登录态已存入 {pd}/ 并导出 cookie 到 {cookie_file}")
        key_names = {"SESSDATA", "bili_jct", "DedeUserID", "buvid3"} & names
        print(f"   关键 cookie: {sorted(key_names)}")
        return True


def _playwright_to_cookies(raw: list[dict]) -> list[Cookie]:
    """Playwright ctx.cookies() → 我们的 Cookie 列表（只保留 bilibili.com）。"""
    cookies: list[Cookie] = []
    for c in raw:
        if "bilibili.com" not in c.get("domain", ""):
            continue
        expires = c.get("expires", 0)
        if expires and expires > 0:
            expires = int(expires)
        else:
            expires = 0
        cookies.append(Cookie(
            domain=c.get("domain", ""),
            path=c.get("path", "/"),
            secure=c.get("secure", False),
            expires=expires,
            name=c["name"],
            value=c["value"],
        ))
    return cookies
