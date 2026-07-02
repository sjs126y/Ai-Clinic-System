"""
连接 Windows 桌面 Chrome（CDP），让 Hermes 操控本地浏览器。
用法：.venv/bin/python scripts/cdp_browser.py
前置：Windows 侧先启动 chrome-cdp.bat
"""

from playwright.sync_api import sync_playwright


def main():
    # Windows 的 localhost 从 WSL 侧可直接访问
    CDP_URL = "http://localhost:9222"

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP_URL)
        print(f"✅ 已连接 Windows Chrome，当前 {len(browser.contexts)} 个上下文")

        # 用默认 context（你桌面已打开的标签页也在里面）
        context = browser.contexts[0]
        page = context.new_page()
        page.goto("https://www.baidu.com")
        print(f"📄 标题: {page.title()}")
        print("✅ 连接成功！你现在可以说 '小马帮我打开XX' 操控桌面浏览器了。")
        page.close()


if __name__ == "__main__":
    main()
