# bili-ticket

B站 cookie 自动续期工具。纯 Python，无头 Chromium 驱动。

项目名就是 B站的核心续签 cookie —— `bili_ticket`。

## 这是什么

B站的 `bili_ticket` cookie 大约每 **3 天**过期，`SESSDATA` 约每 **6 个月**过期。
cookie 一过期，yt-dlp 下载视频就会被登录墙挡住。

本工具做两件事：

1. **自动续期** —— 无头 Chromium 访问 B站首页，让前端 JS 自动刷新 cookie，
   导出 Netscape 格式供 yt-dlp / curl_cffi 等工具使用
2. **视频下载**（示例）—— 基于续期后的 cookie 调 yt-dlp 下载 B站视频

一次登录，长期自动续，不用反复扫码。

## 安装

```bash
# 1. 系统依赖
sudo apt install chromium

# 2. Python 依赖
pip install playwright
playwright install --no-shell

# 3. 安装本工具
pip install -e .

# 4.（可选）视频下载
pip install yt-dlp
```

## 快速开始

```bash
# ① 检查环境
bili-ticket check

# ② 首次登录（终端二维码，手机 Bilibili App 扫码）
bili-ticket login

# ③ 续期 cookie（以后每天跑这个）
bili-ticket renew

# ④ 下载视频（示例）
bili-ticket download BV1xx411c7mD
bili-ticket download -o /tmp "https://www.bilibili.com/video/BV1xx411c7mD"
```

## 命令

| 命令 | 作用 |
|------|------|
| `bili-ticket check` | 检查所有依赖（Chromium/yt-dlp/cookie/网络），缺什么直说 |
| `bili-ticket login` | 首次扫码登录，终端显示二维码 |
| `bili-ticket renew` | 无头续期 cookie，导出 Netscape 格式 |
| `bili-ticket download <url>` | 下载 B站视频（支持 BV 号 / 完整 URL） |

## 自动续期（systemd timer）

```ini
# ~/.config/systemd/user/bili-ticket.service
[Unit]
Description=Auto-renew bilibili cookies

[Service]
Type=oneshot
ExecStart=%h/.venv/bin/bili-ticket renew

# ~/.config/systemd/user/bili-ticket.timer
[Unit]
Description=Daily bilibili cookie renewal

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now bili-ticket.timer
```

## 文件结构

```
~/.config/bili-ticket/
├── chrome-profile/     # Chromium 持久化 profile（含登录态）
└── cookies.txt         # 导出的 Netscape cookie（yt-dlp 直接用）
```

## 原理

```
login（一次）
  └→ Chromium persistent profile（含 SESSDATA）
       └→ renew（每天）→ 访问 bilibili.com → JS 续 bili_ticket
              └→ 导出 cookies.txt
                     └→ yt-dlp --cookies cookies.txt <url>
```

## 设计哲学

- **文件系统即状态** —— 不用数据库，profile + cookie 文件就是全部状态
- **依赖前置检查** —— `check` 一次性检查所有依赖，缺什么直接告诉用户
- **不造轮子** —— 浏览器用 Playwright，下载用 yt-dlp，cookie 格式用标准 Netscape

## 许可

MIT

---

🤖 100% AI 打造（Claude Code + DeepSeek-v4）
