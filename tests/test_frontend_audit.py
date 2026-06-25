"""前端全面审计 — 错误检查 + UX 评估 + 视觉质量

用法: uv run python tests/test_frontend_audit.py
"""

from __future__ import annotations

import asyncio
import random
from urllib.parse import quote

from playwright.async_api import async_playwright

BASE = "http://localhost:5173"
API = "http://localhost:8002"

# ══════════════════════════════════════
# 审计结果收集
# ══════════════════════════════════════

FINDINGS = []
SCREENSHOTS = []


def finding(sev: str, page: str, msg: str):
    FINDINGS.append((sev, page, msg))
    emoji = {"CRIT": "!!", "WARN": "!?", "INFO": ">>>", "OK": "OK"}
    print(f"  {emoji.get(sev, '')} [{sev}] [{page}] {msg}")


# ══════════════════════════════════════
# 工具函数
# ══════════════════════════════════════


async def collect_errors(page, label: str):
    """收集 console errors 和 page errors"""
    await asyncio.sleep(0.3)
    for e in page.errors:
        finding("CRIT", label, f"Console/Page error: {e[:200]}")
    page.errors.clear()


async def check_empty_state(page, label: str):
    """截图并检查是否有明显空白"""
    body = await page.locator("body").inner_text()
    btext = body.strip()
    if len(btext) < 20:
        finding("WARN", label, f"Nearly empty page ({len(btext)} chars): '{btext[:100]}'")
    return btext


async def screenshot(page, name: str):
    path = f"tests/screenshots/{name}.png"
    import os
    os.makedirs("tests/screenshots", exist_ok=True)
    await page.screenshot(path=path, full_page=True)
    SCREENSHOTS.append(path)


async def login_patient(page, name_prefix="UX"):
    """注册+登录患者，返回 email"""
    uid = random.randint(10000, 99999)
    email = f"{name_prefix.lower()}{uid}@test.com"
    pw = "test123"

    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(500)

    # 检查是否已登录（被重定向到 patient 页）
    if "/patient" in page.url:
        finding("INFO", "Login", f"Already logged in, URL: {page.url}")
        return email

    # 切到注册
    reg_btn = page.locator('button:has-text("注册")')
    if await reg_btn.count() > 0:
        await reg_btn.click()
        await page.wait_for_timeout(300)

    # 填表
    inputs = page.locator("input")
    cnt = await inputs.count()
    if cnt >= 3:
        await inputs.nth(0).fill(email)
        await inputs.nth(1).fill(pw)
        await inputs.nth(2).fill(f"{name_prefix}{uid}")
    elif cnt >= 2:
        await inputs.nth(0).fill(email)
        await inputs.nth(1).fill(pw)

    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(2500)

    if "/patient" not in page.url:
        finding("CRIT", f"Login({name_prefix})", f"Login failed, URL still: {page.url}")
        body = await page.locator("body").inner_text()
        finding("INFO", f"Login({name_prefix})", f"Body: {body[:200]}")

    await collect_errors(page, f"Login({name_prefix})")
    return email


async def login_doctor(page):
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(300)
    # 先清空已有登录状态
    # 填医生账号
    email_input = page.locator("input").first
    pwd_input = page.locator("input").nth(1)
    await email_input.fill("d_张心远@clinic.ai")
    await pwd_input.fill("123456")
    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(2000)
    await collect_errors(page, "DoctorLogin")


async def login_admin(page):
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(300)
    email_input = page.locator("input").first
    pwd_input = page.locator("input").nth(1)
    await email_input.fill("admin@clinic.ai")
    await pwd_input.fill("admin123")
    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(2000)
    await collect_errors(page, "AdminLogin")


# ══════════════════════════════════════
# 审计流程
# ══════════════════════════════════════


async def audit():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()

        # 初始化 error 收集
        page.errors: list[str] = []
        page.on("console", lambda msg: page.errors.append(f"[{msg.type}] {msg.text}") if msg.type == "error" else None)
        page.on("pageerror", lambda err: page.errors.append(f"[PAGE] {err.message}"))

        # ══════════════════════════════════════
        # 1. LOGIN PAGE AUDIT
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("1. LOGIN PAGE")
        print("="*60)

        await page.goto(f"{BASE}/#/login", wait_until="networkidle")
        await page.wait_for_timeout(500)
        await collect_errors(page, "LoginPage")

        body = await check_empty_state(page, "LoginPage")
        finding("INFO", "LoginPage", f"Body ({len(body)} chars): {body[:200]}")

        # 检查关键元素
        has_email = "邮箱" in body or "email" in body.lower()
        has_password = "密码" in body
        has_submit = "登录" in body
        has_register = "注册" in body

        if not has_email:
            finding("WARN", "LoginPage", "Missing email field label")
        if not has_password:
            finding("WARN", "LoginPage", "Missing password field label")
        if not has_submit:
            finding("WARN", "LoginPage", "Missing login submit button")
        if not has_register:
            finding("WARN", "LoginPage", "Missing register tab/button")

        finding("OK", "LoginPage", "Layout check complete")

        # 测试空表单提交
        await page.locator('button[type="submit"]').click()
        await page.wait_for_timeout(800)
        await collect_errors(page, "LoginPage-EmptySubmit")
        body2 = await page.locator("body").inner_text()
        if "请输入" not in body2 and "不能为空" not in body2 and "required" not in body2.lower():
            finding("WARN", "LoginPage", "No validation on empty form submit")

        # 测试错误密码
        await page.locator("input").first.fill("admin@clinic.ai")
        await page.locator("input").nth(1).fill("wrongpassword")
        await page.locator('button[type="submit"]').click()
        await page.wait_for_timeout(1500)
        body3 = await page.locator("body").inner_text()
        if "错误" not in body3 and "失败" not in body3 and "invalid" not in body3.lower():
            finding("WARN", "LoginPage", "No error message for wrong password")
        else:
            finding("OK", "LoginPage", "Wrong password shows error")

        await screenshot(page, "01-login-page")

        # ══════════════════════════════════════
        # 2. PATIENT REGISTRATION + LOGIN
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("2. PATIENT REGISTRATION")
        print("="*60)

        await login_patient(page)

        # ══════════════════════════════════════
        # 3. NAVIGATION / LAYOUT
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("3. NAVIGATION + LAYOUT")
        print("="*60)

        # 检查导航栏
        nav = page.locator("nav, header, [role='navigation']").first
        nav_exists = await nav.count() > 0
        if nav_exists:
            nav_text = await nav.inner_text()
            finding("INFO", "Navigation", f"Nav bar: {nav_text[:200]}")
        else:
            finding("WARN", "Navigation", "No nav/header element found")

        # 检查是否有侧边栏或顶部导航
        body = await page.locator("body").inner_text()
        nav_items = ["科室", "预约", "问诊", "康复", "个人"]
        found_nav = [n for n in nav_items if n in body]
        if found_nav:
            finding("OK", "Navigation", f"Nav items found: {found_nav}")
        else:
            finding("WARN", "Navigation", "No nav items found for patient")

        await collect_errors(page, "Navigation")
        await screenshot(page, "02-patient-home")

        # ══════════════════════════════════════
        # 4. DEPARTMENTS PAGE
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("4. DEPARTMENTS PAGE")
        print("="*60)

        await page.goto(f"{BASE}/#/patient/departments", wait_until="networkidle")
        await page.wait_for_timeout(800)
        await collect_errors(page, "Departments")

        body = await check_empty_state(page, "Departments")
        expected_depts = ["心内科", "神经内科", "消化内科", "呼吸内科", "骨科", "儿科", "皮肤科", "眼科"]
        found = [d for d in expected_depts if d in body]
        missing = [d for d in expected_depts if d not in body]

        if len(found) >= 8:
            finding("OK", "Departments", f"All {len(found)} departments shown")
        else:
            finding("WARN", "Departments", f"Only {len(found)}/8 depts found. Missing: {missing}")

        # 检查测试数据泄露
        if "测试科室" in body:
            finding("CRIT", "Departments", "TEST DATA LEAK: '测试科室' visible to users!")
        if "test" in body.lower() and "测试" not in body:
            finding("INFO", "Departments", "'test' found in body, checking context...")

        # 检查卡片/列表布局
        cards = page.locator("[class*='card'], [class*='border'], [class*='rounded']").first
        if await cards.count() > 0:
            finding("OK", "Departments", "Card/rounded layout exists")

        await screenshot(page, "03-departments")

        # ══════════════════════════════════════
        # 5. DOCTOR LIST (心内科)
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("5. DOCTOR LIST")
        print("="*60)

        # 点击心内科
        dept_link = page.locator('text=心内科').first
        if await dept_link.count() > 0:
            await dept_link.click()
            await page.wait_for_timeout(1000)
            await collect_errors(page, "DoctorList(dept=1)")

            body = await check_empty_state(page, "DoctorList")
            print(f"  DoctorList body ({len(body)} chars):")
            for line in body.split("\n")[:20]:
                if line.strip():
                    print(f"    {line.strip()[:120]}")

            # 检查医生信息完整性
            if "张心远" in body:
                finding("OK", "DoctorList", "Doctor '张心远' shown")
                if "主任医师" in body:
                    finding("OK", "DoctorList", "Title shown")
                else:
                    finding("WARN", "DoctorList", "Doctor title missing")
            else:
                finding("WARN", "DoctorList", "No known doctor names found")

            # 检查预约按钮
            book_btns = page.locator('a:has-text("预约"), button:has-text("预约")')
            book_count = await book_btns.count()
            finding("INFO", "DoctorList", f"Book buttons: {book_count}")

            # 检查预约按钮的 href（关键 bug！）
            if book_count > 0:
                href = await book_btns.first.get_attribute("href")
                finding("INFO", "DoctorList", f"Book button href: {href}")
                if href and "doctor=" in href:
                    finding("OK", "DoctorList", "Book link HAS query params ✅")
                elif href and "doctor=" not in href:
                    finding("CRIT", "DoctorList", f"Book link MISSING query params! href={href}")
                else:
                    finding("WARN", "DoctorList", "Book button has no href")

            await screenshot(page, "04-doctor-list")
        else:
            finding("CRIT", "DoctorList", "Cannot find 心内科 link to click!")

        # ══════════════════════════════════════
        # 6. SCHEDULING + BOOKING
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("6. SCHEDULING + BOOKING")
        print("="*60)

        # 直接导航到带参数的预约页
        await page.goto(
            f"{BASE}/#/patient/appointments?doctor=1&name={quote('张心远')}&dept=1",
            wait_until="networkidle"
        )
        await page.wait_for_timeout(800)
        await collect_errors(page, "Scheduling")

        body = await check_empty_state(page, "Scheduling")
        print(f"  Scheduling body ({len(body)} chars):")
        for line in body.split("\n")[:15]:
            if line.strip():
                print(f"    {line.strip()[:120]}")

        if "选择时段" in body:
            finding("OK", "Scheduling", "Scheduling page loaded correctly")
        elif "暂无" in body:
            finding("WARN", "Scheduling", "Shows empty state — correct (no params)")

        # 检查时段按钮
        slots = page.locator('button:has-text("余")')
        slot_count = await slots.count()
        finding("INFO", "Scheduling", f"Available time slots: {slot_count}")

        if slot_count > 0:
            # 点第一个时段预约
            await slots.first.click()
            await page.wait_for_timeout(1500)
            await collect_errors(page, "Scheduling-AfterBook")
            body2 = await page.locator("body").inner_text()
            if "预约成功" in body2:
                finding("OK", "Scheduling", "Booking SUCCESS ✅")
            elif "失败" in body2:
                finding("WARN", "Scheduling", f"Booking failed: {body2[:200]}")
            else:
                finding("INFO", "Scheduling", f"Booking result: {body2[:200]}")

        await screenshot(page, "05-scheduling")

        # ══════════════════════════════════════
        # 7. MY APPOINTMENTS
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("7. MY APPOINTMENTS")
        print("="*60)

        await page.goto(f"{BASE}/#/patient/appointments", wait_until="networkidle")
        await page.wait_for_timeout(800)
        await collect_errors(page, "Appointments")

        body = await check_empty_state(page, "Appointments")
        print(f"  Appointments body ({len(body)} chars):")
        for line in body.split("\n")[:15]:
            if line.strip():
                print(f"    {line.strip()[:120]}")

        if "暂无" in body:
            finding("INFO", "Appointments", "No appointments (expected for new user)")
        else:
            has_doctor = "医生" in body or "张心远" in body
            has_dept = "科室" in body or "心内科" in body
            has_date = "2026" in body
            has_status = "已确认" in body or "CONFIRMED" in body

            if has_doctor:
                finding("OK", "Appointments", "Doctor info shown")
            else:
                finding("WARN", "Appointments", "Missing doctor name in appointment card")

            if has_dept:
                finding("OK", "Appointments", "Department shown")
            else:
                finding("WARN", "Appointments", "Missing department in appointment card")

            if has_date:
                finding("OK", "Appointments", "Date shown")
            else:
                finding("WARN", "Appointments", "Missing date in appointment card")

            if has_status:
                finding("OK", "Appointments", "Status badge shown")

        await screenshot(page, "06-appointments")

        # ══════════════════════════════════════
        # 8. AI TRIAGE
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("8. AI TRIAGE")
        print("="*60)

        await page.goto(f"{BASE}/#/patient/triage", wait_until="networkidle")
        await page.wait_for_timeout(1000)
        await collect_errors(page, "Triage")

        body = await check_empty_state(page, "Triage")
        print(f"  Triage body ({len(body)} chars):")
        for line in body.split("\n")[:10]:
            if line.strip():
                print(f"    {line.strip()[:150]}")

        # 找输入框和发送按钮
        inp = page.locator('input, textarea').first
        send_btn = page.locator('button:has-text("发送")').first

        has_input = await inp.count() > 0
        has_send = await send_btn.count() > 0

        if has_input and has_send:
            finding("OK", "Triage", "Input + Send button present")

            # 输入症状
            await inp.fill("头痛三天了，有点发烧")
            await page.wait_for_timeout(200)
            await send_btn.click()
            await page.wait_for_timeout(8000)  # AI 响应需要时间

            await collect_errors(page, "Triage-AfterSend")
            body2 = await page.locator("body").inner_text()
            print(f"\n  After sending symptoms ({len(body2)} chars):")
            for line in body2.split("\n")[:20]:
                if line.strip():
                    print(f"    {line.strip()[:150]}")

            # 检查 AI 是否回复了
            has_response = any(kw in body2 for kw in ["多久", "时长", "症状", "病史", "红旗", "紧急", "推荐", "科室", "医生", "预约"])
            if has_response:
                finding("OK", "Triage", "AI agent responded with follow-up questions")
            else:
                finding("WARN", "Triage", f"AI response unclear: {body2[:300]}")

            # 尝试第二轮到第五轮（模拟完整的预问诊流程）
            print("\n  --- Multi-round triage conversation ---")
            for round_num in range(2, 6):
                inp = page.locator('input, textarea').first
                send_btn = page.locator('button:has-text("发送")').first
                if await inp.count() == 0:
                    finding("WARN", "Triage", f"Round {round_num}: Input disappeared")
                    break

                # 模拟患者回答
                answers = [
                    "大概三天了",
                    "没有，以前没这样过",
                    "没有药物过敏",
                    "最近没有吃什么特别的",
                ]
                if round_num - 2 < len(answers):
                    answer = answers[round_num - 2]
                    await inp.fill(answer)
                    await page.wait_for_timeout(200)
                    await send_btn.click()
                    await page.wait_for_timeout(6000)
                    await collect_errors(page, f"Triage-Round{round_num}")
                    body_r = await page.locator("body").inner_text()
                    print(f"  Round {round_num}: sent '{answer}' → body {len(body_r)} chars")
                    # 检查是否有推荐卡片出现
                    if "推荐" in body_r and "预约" in body_r:
                        finding("OK", "Triage", f"Round {round_num}: Recommendation card appeared!")
                        break
                else:
                    break
        else:
            finding("WARN", "Triage", f"No input/send. Input:{has_input} Send:{has_send}")

        await screenshot(page, "07-triage")

        # ══════════════════════════════════════
        # 9. DOCTOR DASHBOARD
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("9. DOCTOR DASHBOARD")
        print("="*60)

        # 需要新 context 切换用户
        ctx2 = await browser.new_context(viewport={"width": 1440, "height": 900})
        page2 = await ctx2.new_page()
        page2.errors = []
        page2.on("console", lambda msg: page2.errors.append(f"[{msg.type}] {msg.text}") if msg.type == "error" else None)
        page2.on("pageerror", lambda err: page2.errors.append(f"[PAGE] {err.message}"))

        await page2.goto(f"{BASE}/#/login", wait_until="networkidle")
        await page2.wait_for_timeout(300)
        await page2.locator("input").first.fill("d_张心远@clinic.ai")
        await page2.locator("input").nth(1).fill("123456")
        await page2.locator('button[type="submit"]').click()
        await page2.wait_for_timeout(2000)
        await collect_errors(page2, "DoctorDashboard")

        body = await check_empty_state(page2, "DoctorDashboard")
        print(f"  Doctor dashboard ({len(body)} chars):")
        for line in body.split("\n")[:20]:
            if line.strip():
                print(f"    {line.strip()[:120]}")

        if "/doctor" in page2.url:
            finding("OK", "DoctorDashboard", "Redirected to doctor page")

            # 检查核心功能
            checks = {
                "患者列表": "患者" in body or "patient" in body.lower(),
                "医生信息": "张心远" in body,
                "看诊面板": "看诊" in body or "处方" in body or "诊断" in body,
            }
            for name, ok in checks.items():
                if ok:
                    finding("OK", "DoctorDashboard", f"'{name}' visible")
                else:
                    finding("WARN", "DoctorDashboard", f"'{name}' NOT found")
        else:
            finding("CRIT", "DoctorDashboard", f"Login failed, URL: {page2.url}")

        await screenshot(page2, "08-doctor-dashboard")
        await ctx2.close()

        # ══════════════════════════════════════
        # 10. ADMIN DASHBOARD
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("10. ADMIN DASHBOARD")
        print("="*60)

        ctx3 = await browser.new_context(viewport={"width": 1440, "height": 900})
        page3 = await ctx3.new_page()
        page3.errors = []
        page3.on("console", lambda msg: page3.errors.append(f"[{msg.type}] {msg.text}") if msg.type == "error" else None)
        page3.on("pageerror", lambda err: page3.errors.append(f"[PAGE] {err.message}"))

        await page3.goto(f"{BASE}/#/login", wait_until="networkidle")
        await page3.wait_for_timeout(300)
        await page3.locator("input").first.fill("admin@clinic.ai")
        await page3.locator("input").nth(1).fill("admin123")
        await page3.locator('button[type="submit"]').click()
        await page3.wait_for_timeout(2000)
        await collect_errors(page3, "AdminDashboard")

        body = await check_empty_state(page3, "AdminDashboard")
        print(f"  Admin dashboard ({len(body)} chars):")
        for line in body.split("\n")[:20]:
            if line.strip():
                print(f"    {line.strip()[:120]}")

        if "/admin" in page3.url:
            finding("OK", "AdminDashboard", "Redirected to admin page")

            checks = {
                "统计面板": "统计" in body or "stats" in body.lower() or "总数" in body,
                "科室管理": "科室" in body or "department" in body.lower(),
                "医生管理": "医生" in body or "doctor" in body.lower(),
                "药品管理": "药品" in body or "drug" in body.lower(),
            }
            for name, ok in checks.items():
                if ok:
                    finding("OK", "AdminDashboard", f"'{name}' visible")
                else:
                    finding("INFO", "AdminDashboard", f"'{name}' not visible (not yet implemented)")
        else:
            finding("CRIT", "AdminDashboard", f"Login failed, URL: {page3.url}")

        await screenshot(page3, "09-admin-dashboard")
        await ctx3.close()

        # ══════════════════════════════════════
        # 11. RESPONSIVE / MOBILE
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("11. MOBILE VIEWPORT")
        print("="*60)

        ctx4 = await browser.new_context(viewport={"width": 375, "height": 812})
        page4 = await ctx4.new_page()
        page4.errors = []
        page4.on("console", lambda msg: page4.errors.append(f"[{msg.type}] {msg.text}") if msg.type == "error" else None)
        page4.on("pageerror", lambda err: page4.errors.append(f"[PAGE] {err.message}"))

        await page4.goto(f"{BASE}/#/login", wait_until="networkidle")
        await page4.wait_for_timeout(500)
        await collect_errors(page4, "Mobile-Login")
        await screenshot(page4, "10-mobile-login")

        # 登录
        await page4.locator("button:has-text('注册')").click()
        await page4.wait_for_timeout(200)
        uid = random.randint(10000, 99999)
        await page4.locator("input").nth(0).fill(f"mobile{uid}@test.com")
        await page4.locator("input").nth(1).fill("test123")
        await page4.locator("input").nth(2).fill(f"M{uid}")
        await page4.locator('button[type="submit"]').click()
        await page4.wait_for_timeout(2500)
        await collect_errors(page4, "Mobile-LoggedIn")

        # 检查科室列表
        await page4.goto(f"{BASE}/#/patient/departments", wait_until="networkidle")
        await page4.wait_for_timeout(500)
        await screenshot(page4, "10-mobile-departments")

        body = await page4.locator("body").inner_text()
        dept_count = sum(1 for d in ["心内科","神经内科","消化内科","呼吸内科","骨科","儿科","皮肤科","眼科"] if d in body)
        if dept_count >= 6:
            finding("OK", "Mobile", f"Departments visible on mobile ({dept_count}/8)")
        else:
            finding("WARN", "Mobile", f"Mobile layout: only {dept_count}/8 depts visible")

        # 检查溢出/截断
        body = await page4.locator("body").inner_text()
        if "..." in body or "…" in body:
            finding("INFO", "Mobile", "Text truncation detected (may be intentional)")

        await ctx4.close()

        # ══════════════════════════════════════
        # 12. ERROR STATE / EDGE CASES
        # ══════════════════════════════════════
        print("\n" + "="*60)
        print("12. EDGE CASES")
        print("="*60)

        ctx5 = await browser.new_context(viewport={"width": 1440, "height": 900})
        page5 = await ctx5.new_page()
        page5.errors = []
        page5.on("console", lambda msg: page5.errors.append(f"[{msg.type}] {msg.text}") if msg.type == "error" else None)
        page5.on("pageerror", lambda err: page5.errors.append(f"[PAGE] {err.message}"))

        # 未登录访问受保护页面
        await page5.goto(f"{BASE}/#/patient/appointments", wait_until="networkidle")
        await page5.wait_for_timeout(800)
        if "/login" in page5.url:
            finding("OK", "AuthGuard", "Unauthenticated user redirected to login")
        else:
            finding("WARN", "AuthGuard", f"Not redirected to login, URL: {page5.url}")

        # 未登录访问 doctor
        await page5.goto(f"{BASE}/#/doctor", wait_until="networkidle")
        await page5.wait_for_timeout(500)
        if "/login" in page5.url:
            finding("OK", "AuthGuard", "Unauth /doctor → login redirect")

        # 未登录访问 admin
        await page5.goto(f"{BASE}/#/admin", wait_until="networkidle")
        await page5.wait_for_timeout(500)
        if "/login" in page5.url:
            finding("OK", "AuthGuard", "Unauth /admin → login redirect")

        # 404 页面
        await page5.goto(f"{BASE}/#/nonexistent-page-xyz", wait_until="networkidle")
        await page5.wait_for_timeout(500)
        body_404 = await page5.locator("body").inner_text()
        finding("INFO", "404", f"404 page body: {body_404[:200]}")

        await ctx5.close()

        # ══════════════════════════════════════
        # CLEANUP
        # ══════════════════════════════════════
        await context.close()
        await browser.close()

    # ══════════════════════════════════════
    # REPORT
    # ══════════════════════════════════════
    print("\n\n" + "="*60)
    print("AUDIT REPORT")
    print("="*60)

    sev_order = {"CRIT": 0, "WARN": 1, "INFO": 2, "OK": 3}
    FINDINGS.sort(key=lambda f: sev_order.get(f[0], 99))

    crits = [f for f in FINDINGS if f[0] == "CRIT"]
    warns = [f for f in FINDINGS if f[0] == "WARN"]
    infos = [f for f in FINDINGS if f[0] == "INFO"]
    oks = [f for f in FINDINGS if f[0] == "OK"]

    print(f"\n!! CRITICAL ({len(crits)})")
    for f in crits:
        print(f"  [{f[1]}] {f[2]}")

    print(f"\n!? WARNINGS ({len(warns)})")
    for f in warns:
        print(f"  [{f[1]}] {f[2]}")

    print(f"\n>>> INFO ({len(infos)})")
    for f in infos:
        print(f"  [{f[1]}] {f[2]}")

    print(f"\nOK ({len(oks)})")
    # 只打印 OK 汇总
    ok_by_page = {}
    for f in oks:
        ok_by_page[f[1]] = ok_by_page.get(f[1], 0) + 1
    for page, count in sorted(ok_by_page.items()):
        print(f"  {page}: {count} checks passed")

    print(f"\nScreenshots: {len(SCREENSHOTS)}")
    for s in SCREENSHOTS:
        print(f"  {s}")

    print(f"\nTotal: {len(FINDINGS)} findings ({len(crits)} crit, {len(warns)} warn, {len(infos)} info, {len(oks)} ok)")
    return len(crits), len(warns)


if __name__ == "__main__":
    crits, warns = asyncio.run(audit())
    if crits > 0:
        exit(1)
    exit(0)
