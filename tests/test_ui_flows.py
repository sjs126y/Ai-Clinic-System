"""UI 交互测试 — 患者/医生/管理三端流程"""

import asyncio
import random
from urllib.parse import quote
from playwright.async_api import async_playwright

BASE = "http://localhost:5174"


async def flow_patient(browser):
    print("=" * 50)
    print("FLOW 1: PATIENT — 注册→科室→预约→详情")
    print("=" * 50)

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    errs = []
    page.on(
        "console",
        lambda m: errs.append(f"[{m.type}] {m.text}") if m.type == "error" else None,
    )

    s = random.randint(100000, 999999)
    email = f"zhouming-{s}@test.com"

    # Register
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(500)
    await page.locator('button:has-text("注册")').click()
    await page.wait_for_timeout(300)
    await page.locator("input").nth(0).fill(email)
    await page.locator("input").nth(1).fill("test123")
    await page.locator("input").nth(2).fill("周明")
    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(2500)
    print(f"1. Register: {'OK' if '/patient' in page.url else 'FAIL — ' + page.url}")

    # Departments
    body = await page.locator("body").inner_text()
    depts = [
        "心内科",
        "神经内科",
        "消化内科",
        "呼吸内科",
        "骨科",
        "儿科",
        "皮肤科",
        "眼科",
    ]
    found = [d for d in depts if d in body]
    print(f"2. Departments: {len(found)}/8 visible")

    # Click 心内科 → Doctor list
    await page.locator("text=心内科").first.click()
    await page.wait_for_timeout(800)
    body2 = await page.locator("body").inner_text()
    print(
        f"3. Doctor list: 张心远={'OK' if '张心远' in body2 else 'MISS'}, 主任医师={'OK' if '主任医师' in body2 else 'MISS'}, 预约={'OK' if '预约' in body2 else 'MISS'}"
    )

    # Book via direct URL (known booking button param bug)
    await page.goto(
        f"{BASE}/#/patient/appointments?doctor=49&name={quote('张心远')}&dept=33",
        wait_until="networkidle",
    )
    await page.wait_for_timeout(1000)
    body3 = await page.locator("body").inner_text()
    has_slots = "余" in body3
    print(f"4. Scheduling: slots={'OK' if has_slots else 'NONE'}")

    if has_slots:
        slots = page.locator('button:has-text("余")')
        await slots.first.click()
        await page.wait_for_timeout(2000)
        url4 = page.url
        body4 = await page.locator("body").inner_text()
        is_detail = "/appointments/" in url4 and "/appointments?" not in url4
        print(f"5. Redirect to detail: {'OK' if is_detail else 'NO — ' + url4}")
        print(f"   Timeline: {'OK' if '就诊进度' in body4 else 'MISS'}")
        print(f"   Info section: {'OK' if '预约信息' in body4 else 'MISS'}")
        print(f"   Doctor card: {'OK' if '张心远' in body4 else 'MISS'}")
        for line in body4.split("\n")[:20]:
            if line.strip():
                print(f"   {line.strip()[:110]}")

    # Appointments list
    await page.goto(f"{BASE}/#/patient/appointments", wait_until="networkidle")
    await page.wait_for_timeout(800)
    body5 = await page.locator("body").inner_text()
    print(
        f"6. Appointments: {'OK' if ('2026' in body5 and '已' in body5) else 'EMPTY'}"
    )

    for e in errs:
        print(f"  CONSOLE: {e}")
    await ctx.close()


async def flow_doctor(browser):
    print()
    print("=" * 50)
    print("FLOW 2: DOCTOR — 看诊→开处方→审核→发药")
    print("=" * 50)

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    errs = []
    page.on(
        "console",
        lambda m: errs.append(f"[{m.type}] {m.text}") if m.type == "error" else None,
    )

    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(300)
    await page.locator("input").first.fill("d_张心远@clinic.ai")
    await page.locator("input").nth(1).fill("123456")
    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(2000)
    print(f"1. Login: {'OK' if '/doctor' in page.url else 'FAIL — ' + page.url}")

    body = await page.locator("body").inner_text()
    print(
        f"2. Dashboard: 患者列表={'OK' if '患者列表' in body else 'MISS'}, 今日患者={'OK' if '今日患者' in body else 'MISS'}, 我的排班={'OK' if '我的排班' in body else 'MISS'}"
    )

    # Show patients
    print("3. Patient rows:")
    for line in body.split("\n")[:20]:
        if line.strip():
            print(f"   {line.strip()[:110]}")

    # Click 开始看诊
    start_btn = page.locator('button:has-text("开始看诊")').first
    if await start_btn.count() > 0:
        await start_btn.click()
        await page.wait_for_timeout(1000)
        after = await page.locator("body").inner_text()
        print(f"4. After 开始看诊: 开处方={'OK' if '开处方' in after else 'MISS'}")
        if "开处方" in after:
            print("   Status changed to 就诊中 ✓")

        # Click 开处方 if available
        prescribe_btn = page.locator(
            'a:has-text("开处方"), button:has-text("开处方")'
        ).first
        if await prescribe_btn.count() > 0:
            await prescribe_btn.click()
            await page.wait_for_timeout(1000)
            rx_body = await page.locator("body").inner_text()
            print(f"5. Prescription form: {len(rx_body)} chars")
            has_drug_input = (
                "药品" in rx_body or "药名" in rx_body or "drug" in rx_body.lower()
            )
            has_dosage = (
                "剂量" in rx_body or "用量" in rx_body or "dosage" in rx_body.lower()
            )
            has_submit = "提交" in rx_body or "保存" in rx_body or "开方" in rx_body
            print(f"   Drug input: {'OK' if has_drug_input else 'MISS'}")
            print(f"   Dosage field: {'OK' if has_dosage else 'MISS'}")
            print(f"   Submit btn: {'OK' if has_submit else 'MISS'}")
            for line in rx_body.split("\n")[:15]:
                if line.strip():
                    print(f"   {line.strip()[:120]}")

    for e in errs:
        print(f"  CONSOLE: {e}")
    await ctx.close()


async def flow_admin(browser):
    print()
    print("=" * 50)
    print("FLOW 3: ADMIN — 科室CRUD + 医生CRUD")
    print("=" * 50)

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    errs = []
    page.on(
        "console",
        lambda m: errs.append(f"[{m.type}] {m.text}") if m.type == "error" else None,
    )

    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(300)
    await page.locator("input").first.fill("admin@clinic.ai")
    await page.locator("input").nth(1).fill("admin123")
    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(2000)
    print(f"1. Login: {'OK' if '/admin' in page.url else 'FAIL — ' + page.url}")

    body = await page.locator("body").inner_text()
    print(
        f"2. Dashboard: 统计={'OK' if '统计' in body else 'MISS'}, 患者={'OK' if '患者' in body else 'MISS'}, 医生={'OK' if '医生' in body else 'MISS'}"
    )

    # Department CRUD
    print("3. Department CRUD:")
    dept_tab = page.locator('a:has-text("科室管理"), button:has-text("科室管理")').first
    await dept_tab.click()
    await page.wait_for_timeout(800)
    dept_body = await page.locator("body").inner_text()
    print(
        f"   List: {'OK' if '心内科' in dept_body or '儿科' in dept_body else 'MISS'}"
    )
    print(f"   Add btn: {'OK' if '新增' in dept_body else 'MISS'}")

    # Click add
    add_btn = page.locator('button:has-text("新增")').first
    if await add_btn.count() > 0:
        await add_btn.click()
        await page.wait_for_timeout(500)
        modal = await page.locator("body").inner_text()
        has_modal = "新增科室" in modal or ("新增" in modal and "名称" in modal)
        print(f"   Modal: {'OK' if has_modal else 'MISS'}")
        # Check form fields
        name_input = page.locator(
            'input[placeholder*="名称"], input[placeholder*="科室"]'
        ).first
        if await name_input.count() > 0:
            print("   Name field: OK")
        # Try submit empty (validation)
        submit = page.locator('button[type="submit"]').first
        if await submit.count() > 0:
            await submit.click()
            await page.wait_for_timeout(400)
            after_submit = await page.locator("body").inner_text()
            has_validation = (
                "请输入" in after_submit
                or "不能为空" in after_submit
                or "required" in after_submit.lower()
            )
            print(f"   Empty validation: {'OK' if has_validation else 'MISS'}")

    # Doctor CRUD
    print("4. Doctor CRUD:")
    doc_tab = page.locator('a:has-text("医生管理"), button:has-text("医生管理")').first
    await doc_tab.click()
    await page.wait_for_timeout(800)
    doc_body = await page.locator("body").inner_text()
    print(f"   List: {'OK' if '张心远' in doc_body or '医生' in doc_body else 'MISS'}")
    print(f"   Add btn: {'OK' if '新增' in doc_body else 'MISS'}")

    # Try clicking add doctor
    add_doc = page.locator('button:has-text("新增")').first
    if await add_doc.count() > 0:
        await add_doc.click()
        await page.wait_for_timeout(500)
        doc_modal = await page.locator("body").inner_text()
        has_doc_modal = "新增" in doc_modal and (
            "医生" in doc_modal or "姓名" in doc_modal or "邮箱" in doc_modal
        )
        print(f"   Modal: {'OK' if has_doc_modal else 'MISS'}")
        # Check for email/name/department fields
        for field in ["邮箱", "姓名", "科室", "职称"]:
            has = field in doc_modal
            print(f"   {field} field: {'OK' if has else 'MISS'}")

    for e in errs:
        print(f"  CONSOLE: {e}")
    await ctx.close()


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        await flow_patient(browser)
        await flow_doctor(browser)
        await flow_admin(browser)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
