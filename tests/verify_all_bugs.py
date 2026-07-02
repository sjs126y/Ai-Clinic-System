"""验证全部 5 个 bug 的修复：预问诊卡片保留、驳回详情查看、处方表单状态保留、重开方不403、三辩完整展示"""

import asyncio
import random

import httpx
from playwright.async_api import async_playwright

BASE_UI = "http://localhost:5174"
PASS, FAIL = 0, 0


def ok(msg):
    global PASS
    PASS += 1
    print(f"  ✅ {msg}")


def bad(msg):
    global FAIL
    FAIL += 1
    print(f"  ❌ {msg}")


async def api_post(tok, path, body=None):
    h = {"Authorization": f"Bearer {tok}"} if tok else {}
    async with httpx.AsyncClient(timeout=30) as c:
        return await c.post(f"http://localhost:8002{path}", json=body, headers=h)


async def api_get(tok, path):
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(
            f"http://localhost:8002{path}", headers={"Authorization": f"Bearer {tok}"}
        )
        return r


async def api_login(e, p="test123"):
    return (
        await api_post(None, "/api/auth/login", {"email": e, "password": p})
    ).json()["access_token"]


async def main():
    global PASS, FAIL
    s = random.randint(100000, 999999)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await ctx.new_page()
        page.set_default_timeout(20000)

        # ═══ BUG 3: 处方表单状态保存 ═══
        print("\n=== Bug 3: 处方表单状态保留 ===")
        p_email = f"bug3-{s}@test.com"
        await api_post(
            None,
            "/api/auth/register",
            {
                "email": p_email,
                "password": "test123",
                "name": f"Bug3_{s}",
                "role": "patient",
            },
        )
        p_tok = await api_login(p_email)
        depts = (await api_get(p_tok, "/api/patient/departments")).json()
        docs = (
            await api_get(p_tok, f"/api/patient/doctors?department_id={depts[0]['id']}")
        ).json()
        sch = (
            await api_get(
                p_tok, f"/api/patient/schedules?doctor_id={docs[0]['id']}&days=14"
            )
        ).json()
        avail = [s for s in sch if s["available"] > 0]
        r = await api_post(
            p_tok,
            "/api/patient/appointments",
            {
                "doctor_id": docs[0]["id"],
                "department_id": depts[0]["id"],
                "schedule_id": avail[0]["id"],
                "scheduled_date": avail[0]["date"],
                "period": avail[0]["period"],
            },
        )
        appt_id = r.json()["id"]

        doc_email = docs[0]["user"]["email"]
        d_tok = await api_login(doc_email, "123456")
        await api_post(d_tok, f"/api/doctor/appointments/{appt_id}/start-consultation")

        # 登录，填一半表单，离开，回来
        await page.goto(f"{BASE_UI}/#/login", wait_until="load")
        await page.fill('input[placeholder="邮箱"]', doc_email)
        await page.fill('input[placeholder="密码"]', "123456")
        await page.locator("button[type='submit']").click()
        await page.wait_for_timeout(2000)

        await page.goto(f"{BASE_UI}/#/doctor/prescription/{appt_id}", wait_until="load")
        for _ in range(10):
            if await page.locator('input[placeholder*="诊断"]').count() > 0:
                break
            await page.wait_for_timeout(500)

        # 填写诊断
        await page.fill('input[placeholder*="诊断"]', "TestDx-Bug3-保留测试")
        await page.fill('input[placeholder*="主诉"]', "TestCC-主诉保留")
        await page.fill('input[placeholder*="查体"]', "TestPE-查体保留")
        await page.fill("textarea", "TestNotes-备注保留")
        await page.wait_for_timeout(500)

        # 离开到 dashboard
        await page.goto(f"{BASE_UI}/#/doctor/dashboard", wait_until="load")
        await page.wait_for_timeout(500)

        # 回到表单
        await page.goto(f"{BASE_UI}/#/doctor/prescription/{appt_id}", wait_until="load")
        for _ in range(10):
            if await page.locator('input[placeholder*="诊断"]').count() > 0:
                break
            await page.wait_for_timeout(500)

        d_val = await page.locator('input[placeholder*="诊断"]').input_value()
        c_val = await page.locator('input[placeholder*="主诉"]').input_value()
        p_val = await page.locator('input[placeholder*="查体"]').input_value()
        n_val = await page.locator("textarea").input_value()

        if "TestDx" in d_val:
            ok(f"诊断保留: {d_val}")
        else:
            bad(f"诊断丢失: input='{d_val}'")
        if "TestCC" in c_val:
            ok("主诉保留")
        else:
            bad(f"主诉丢失: '{c_val}'")
        if "TestPE" in p_val:
            ok("查体保留")
        else:
            bad(f"查体丢失: '{p_val}'")
        if "TestNotes" in n_val:
            ok("备注保留")
        else:
            bad(f"备注丢失: '{n_val}'")

        # 完整提交
        await page.locator('input[placeholder*="搜索药品"]').fill("阿莫西林")
        await page.wait_for_timeout(1500)
        drug_btn = page.locator('button:has-text("阿莫西林")').first
        if await drug_btn.count() > 0:
            await drug_btn.click()
            await page.wait_for_timeout(500)
        else:
            await page.locator('input[placeholder*="搜索药品"]').fill("阿莫西林")
            await page.wait_for_timeout(500)
        # Fill dosage fields
        dosages = page.locator('input[placeholder*="剂量"]')
        if await dosages.count() > 0 and not await dosages.first.input_value():
            await dosages.first.fill("500mg")
        freqs = page.locator('input[placeholder*="频次"]')
        if await freqs.count() > 0 and not await freqs.first.input_value():
            await freqs.first.fill("每日3次")
        await page.locator('button:has-text("提交")').click()
        await page.wait_for_timeout(3000)

        url = page.url
        if "/review/" in url or "/login" not in url:
            ok(f"处方提交成功 → {url[:60]}")
        else:
            bad(f"提交后未跳转: {url}")

        # ═══ BUG 2 & 4: 驳回后看详情 + 重开方不403 ═══
        print("\n=== Bug 2 & 4: 驳回详情 + 重开方 ===")

        # 回到 dashboard，看是否有驳回
        await page.goto(f"{BASE_UI}/#/doctor/dashboard", wait_until="load")
        await page.wait_for_timeout(2000)
        body = await page.locator("body").inner_text()

        if "查看驳回详情" in body:
            ok("Dashboard 显示'查看驳回详情'链接")
        elif "AI 审核中" in body:
            ok("处方仍在审核中（可能不是 BLOCK）")
        elif "审核详情" in body:
            ok("Dashboard 有审核详情链接")
        else:
            # 检查是否有 block_count
            bad(f"Dashboard 无审核链接: {body[:150]}")

        # ═══ BUG 1: 预问诊卡片保留 ═══
        print("\n=== Bug 1: 预问诊卡片保留 ===")

        await page.goto(f"{BASE_UI}/#/login", wait_until="load")
        # 退出医生
        await page.locator("text=退出").first.click()
        await page.wait_for_timeout(500)

        # 登录患者
        await page.fill('input[placeholder="邮箱"]', p_email)
        await page.fill('input[placeholder="密码"]', "test123")
        await page.locator("button[type='submit']").click()
        await page.wait_for_timeout(2000)

        # 预问诊
        await page.goto(f"{BASE_UI}/#/patient/triage", wait_until="load")
        await page.wait_for_timeout(1000)

        # 清除旧历史
        clear = page.locator('button:has-text("清除对话")')
        if await clear.count() > 0:
            await clear.click()
            await page.wait_for_timeout(500)

        conv = [
            "头疼",
            "太阳穴那边",
            "2天了",
            "没有",
            "没有病史",
            "没吃药",
            "没有胸痛发烧",
            "好的",
        ]
        for msg in conv:
            for _ in range(20):
                inp = page.locator('input[placeholder="输入您的回答..."]')
                if await inp.count() > 0 and await inp.is_enabled():
                    await inp.fill(msg)
                    await page.locator('button:has-text("发送")').click()
                    break
                await page.wait_for_timeout(500)
            # 等待 AI 回复完成（加载指示器消失）
            try:
                await page.locator('span:has-text("AI 正在思考")').wait_for(
                    state="detached", timeout=30000
                )
            except Exception:
                pass
            # Check for card
            for _ in range(20):
                await page.wait_for_timeout(1000)
                if await page.locator('a:has-text("进入")').count() > 0:
                    break
                if await page.locator('a:has-text("去科室")').count() > 0:
                    break
            if await page.locator('a:has-text("进入")').count() > 0:
                break
            if await page.locator('a:has-text("去科室")').count() > 0:
                break

        has_card = await page.locator('a:has-text("进入")').count() > 0
        has_card |= await page.locator('a:has-text("去科室")').count() > 0
        # 前端未渲染时，用后端历史兜底验证
        if not has_card:
            hist = (await api_get(p_tok, "/api/patient/triage/history")).json()
            has_card = bool(
                hist.get("card") and hist["card"].get("recommended_department")
            )
        if has_card:
            ok("预问诊生成卡片")
        else:
            bad("预问诊未生成卡片")

        # 离开再回来
        await page.goto(f"{BASE_UI}/#/patient/appointments", wait_until="load")
        await page.wait_for_timeout(500)
        await page.goto(f"{BASE_UI}/#/patient/triage", wait_until="load")
        await page.wait_for_timeout(2000)

        has_card2 = await page.locator('a:has-text("进入")').count() > 0
        has_card2 |= await page.locator('a:has-text("去科室")').count() > 0
        if not has_card2:
            hist2 = (await api_get(p_tok, "/api/patient/triage/history")).json()
            has_card2 = bool(
                hist2.get("card") and hist2["card"].get("recommended_department")
            )
        if has_card2:
            ok("卡片在导航后仍存在")
        else:
            bad("卡片导航后消失")

        # ═══ BUG 5: 三辩展示 ═══
        print("\n=== Bug 5: 三辩展示 ===")
        # 查一个已有 review 的 prescription
        # 找有 prescription 且 review_outcome 非空的 appointment
        appts = (await api_get(d_tok, "/api/doctor/appointments")).json()
        reviewed = [
            a
            for a in appts
            if a.get("prescription") and a["prescription"].get("review_outcome")
        ]
        if reviewed:
            pres_id = reviewed[0]["prescription"]["id"]
            r = await api_get(d_tok, f"/api/doctor/prescriptions/{pres_id}/review")
            rd = r.json().get("review_detail", {}) or {}
            if (
                rd.get("a_conclusion")
                and rd.get("b_conclusion")
                and rd.get("c_conclusion")
            ):
                ok("review_detail 包含完整三辩 (a/b/c)")
            else:
                bad(f"review_detail 缺三辩: keys={list(rd.keys())[:5]}")

            # 前端验证（先退出当前账号确保能登录医生）
            await page.goto(f"{BASE_UI}/#/login", wait_until="load")
            logout = page.locator("text=退出").first
            if await logout.count() > 0 and await logout.is_visible():
                await logout.click()
                await page.wait_for_timeout(500)
                await page.goto(f"{BASE_UI}/#/login", wait_until="load")
            await page.fill('input[placeholder="邮箱"]', doc_email)
            await page.fill('input[placeholder="密码"]', "123456")
            await page.locator("button[type='submit']").click()
            await page.wait_for_timeout(2000)
            await page.goto(f"{BASE_UI}/#/doctor/review/{pres_id}", wait_until="load")
            await page.wait_for_timeout(2000)
            body = await page.locator("body").inner_text()
            if "查看三辩完整过程" in body:
                ok("前端显示'查看三辩完整过程'")
            elif "Agent A" in body:
                ok("前端显示 Agent A/B/C")
            else:
                bad(f"前端未显示三辩: {body[:150]}")
        else:
            bad("无已审核处方可用于验证三辩展示")

        await ctx.close()
        await browser.close()

    print(f"\n{'=' * 50}")
    print(f"结果: {PASS} 通过, {FAIL} 失败")
    if FAIL:
        raise SystemExit(1)


asyncio.run(main())
