"""支付网关 — 接口与支付宝沙箱一致，换真支付宝只改此文件

流程：create_order → 返回支付页 URL → 用户支付 → 回调 → 队列保证幂等
"""

from __future__ import annotations

import uuid


# 挂号费 10 元 = 1000 分
REGISTRATION_FEE = 1000
# 药费固定 5 元 = 500 分（后续可改为按处方算）
MEDICINE_FEE = 500


def create_payment_order(
    payment_id: int,
    amount: int,
    subject: str,
) -> dict:
    """生成支付单号 + 返回支付信息。

    将来换真支付宝：调 alipay.trade.create()，返回 qr_code / pay_url。
    现在用本地模拟，返回一个前端模拟收银台 URL。
    """
    trade_no = f"PAY{payment_id:08d}{uuid.uuid4().hex[:6].upper()}"
    pay_url = f"/#/patient/payment/{payment_id}?trade_no={trade_no}&amount={amount}&subject={subject}"

    return {
        "trade_no": trade_no,
        "amount": amount,
        "subject": subject,
        "pay_url": pay_url,
    }


def verify_callback(trade_no: str, amount: int | None) -> bool:
    """验证回调签名（将来用支付宝公钥验签）。

    现在：any valid trade_no passes.
    将来：alipay SDK verify(trade_no, amount, sign).
    """
    # 模拟：trade_no 格式校验
    if not trade_no or not trade_no.startswith("PAY"):
        return False
    return True


async def calc_medicine_fee(items: list[dict]) -> int:
    """按处方药品名查价格表计算药费"""
    from app.database import async_session
    from app.models.medicine import Medicine
    from sqlalchemy import select

    drug_names = [i.get("drug_name", "") for i in items if i.get("drug_name")]
    if not drug_names:
        return 0

    async with async_session() as db:
        result = await db.execute(select(Medicine).where(Medicine.name.in_(drug_names)))
        price_map = {m.name: m.price for m in result.scalars().all()}

    unit_price = 500  # 未找到价格时的默认单价（分）
    total = 0
    for i in items:
        price = price_map.get(i.get("drug_name", ""), 0)
        if price <= 0:
            price = unit_price
        total += price
    return max(total, 100)  # 最低 ¥1
