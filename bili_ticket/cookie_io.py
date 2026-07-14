"""Netscape cookie 文件读写。

Cookie 文件格式（Netscape HTTP Cookie File）：
    domain  flag  path  secure  expires  name  value
（tab 分隔，7 个字段）

只处理 bilibili.com 相关域名的 cookie，其他域名过滤掉。
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import NamedTuple


class Cookie(NamedTuple):
    domain: str
    path: str
    secure: bool
    expires: int
    name: str
    value: str


def read_netscape(path: str | Path) -> list[Cookie]:
    """读 Netscape cookie 文件，返回 bilibili.com cookie 列表。缺文件返回空列表。"""
    p = Path(path)
    if not p.exists():
        return []

    cookies: list[Cookie] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 7:
            continue
        domain, _flag, cpath, secure, expires, name, value = parts
        if "bilibili.com" not in domain:
            continue
        try:
            exp = int(expires) if expires and expires != "0" else 0
        except ValueError:
            exp = 0
        cookies.append(Cookie(
            domain=domain,
            path=cpath or "/",
            secure=(secure == "TRUE"),
            expires=exp,
            name=name,
            value=value,
        ))
    return cookies


def write_netscape(cookies: list[Cookie], path: str | Path) -> set[str]:
    """把 Cookie 列表写成 Netscape 格式文件（只写 bilibili.com 的）。

    返回写入的 cookie name 集合。文件权限设为 0o600（含凭据，不可泄露）。
    """
    p = Path(path)
    lines = [
        "# Netscape HTTP Cookie File",
        "# bili-ticket — do not commit (contains SESSDATA)",
        "",
    ]
    names: set[str] = set()
    for c in cookies:
        if "bilibili.com" not in c.domain:
            continue
        flag = "TRUE" if c.domain.startswith(".") else "FALSE"
        secure = "TRUE" if c.secure else "FALSE"
        exp = str(c.expires) if c.expires > 0 else "0"
        lines.append(
            f"{c.domain}\t{flag}\t{c.path or '/'}\t{secure}\t{exp}\t{c.name}\t{c.value}"
        )
        names.add(c.name)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    p.chmod(0o600)
    return names


def find_cookie(path: str | Path, name: str) -> Cookie | None:
    """查找指定名称的 cookie，未找到返回 None。"""
    for c in read_netscape(path):
        if c.name == name:
            return c
    return None


def has_sessdata(path: str | Path) -> bool:
    """检查是否包含 SESSDATA cookie（B站登录态）。"""
    return find_cookie(path, "SESSDATA") is not None


def has_bili_ticket(path: str | Path) -> bool:
    """检查是否包含 bili_ticket cookie（B站短期续签 token）。"""
    return find_cookie(path, "bili_ticket") is not None


def sessdata_expired(path: str | Path) -> bool | None:
    """检查 SESSDATA 是否已过期。

    返回 True=已过期, False=未过期, None=不存在或无过期时间（无法判断）。
    """
    c = find_cookie(path, "SESSDATA")
    if c is None:
        return None
    if c.expires <= 0:
        return None  # 无过期时间信息
    return int(time.time()) > c.expires


def cookie_status(path: str | Path) -> str:
    """返回 cookie 文件状态的人类可读摘要。"""
    p = Path(path)
    if not p.exists():
        return "⚠️  cookie 文件不存在"

    parts: list[str] = []
    if has_sessdata(path):
        expired = sessdata_expired(path)
        if expired:
            parts.append("❌ SESSDATA 已过期（需重新登录）")
        elif expired is None:
            parts.append("✅ SESSDATA 存在（过期时间未知）")
        else:
            parts.append("✅ SESSDATA 有效")
    else:
        parts.append("❌ 无 SESSDATA（需登录）")

    if has_bili_ticket(path):
        parts.append("✅ bili_ticket 存在")
    else:
        parts.append("⚠️  bili_ticket 缺失（续期后会生成）")

    return "  ".join(parts)
