"""把现有医生改成正常姓名，并把排班余量统一改为 5（患者数据已清）"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text

from app.database import async_session

# 旧姓名（seed.py 原名字） -> 新姓名
NAME_MAP = {
    "张心远": "张志强",
    "李心洁": "李雅琴",
    "王志明": "王伟",
    "陈神经": "陈志刚",
    "赵敏慧": "赵敏",
    "刘消化": "刘建华",
    "孙晓芳": "孙丽",
    "周呼吸": "周建国",
    "吴晓明": "吴明",
    "郑骨科": "郑勇",
    "冯建华": "冯磊",
    "黄儿科": "黄丽萍",
    "杨丽华": "杨帆",
    "沈皮肤": "沈静",
    "吕方": "吕婷",
    "许眼科": "许文杰",
    "何明": "何晓燕",
    "赵心力": "赵军",
    "林心怡": "林娜",
    "钱神明": "钱波",
    "吴晓燕": "吴倩",
    "马晨光": "马晓东",
    "孙志刚": "孙强",
    "郑巧玲": "郑欣",
    "周婉婷": "周雪",
    "唐晋": "唐敏",
    "戴明辉": "戴俊",
    "宋远志": "宋涛",
}


async def main():
    print("开始更新医生姓名和排班余量...")
    async with async_session() as db:
        for old_name, new_name in NAME_MAP.items():
            r = await db.execute(
                text("UPDATE users SET name = :new_name WHERE name = :old_name AND role = 'DOCTOR'"),
                {"old_name": old_name, "new_name": new_name},
            )
            if r.rowcount:
                print(f"  {old_name} -> {new_name}")

        r = await db.execute(
            text("UPDATE schedules SET max_patients = 5, booked_count = 0")
        )
        print(f"  updated schedules: {r.rowcount} rows, max_patients=5")
        await db.commit()
    print("完成。")


if __name__ == "__main__":
    asyncio.run(main())
