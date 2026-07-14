"""bili-ticket — B站 cookie 自动续期 + 视频下载工具。

纯 Python 实现，使用 Playwright 驱动无头 Chromium 自动续签 B站 cookie
（bili_ticket / SESSDATA），导出 Netscape 格式供 yt-dlp 等工具使用。
内含一个基于 yt-dlp 的视频下载器作为使用示例。

子模块:
- cookie_io : Netscape cookie 文件读写
- check     : 依赖检查（chromium / yt-dlp / cookie / 网络）
- renew     : 无头自动续期
- login     : 首次扫码登录
- download  : 视频下载器（yt-dlp 封装）
- cli       : 命令行入口
"""

__version__ = "1.0.0"
