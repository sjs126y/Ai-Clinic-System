"""种子数据：科室 + 医生 + 排班 + Admin + Agent 账号"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.auth import hash_password
from app.models.user import User, UserRole
from app.models.doctor import Doctor
from app.models.department import Department
from app.models.schedule import Schedule, Period

DEPT_DATA = [
    ("心内科", "诊治各类心脏和血管疾病"),
    ("神经内科", "诊治脑血管病、癫痫、帕金森等神经系统疾病"),
    ("消化内科", "诊治胃肠、肝胆、胰腺等消化系统疾病"),
    ("呼吸内科", "诊治肺炎、哮喘、慢阻肺等呼吸系统疾病"),
    ("骨科", "诊治骨折、关节炎、脊柱疾病等骨骼肌肉问题"),
    ("儿科", "0-14岁儿童常见疾病诊治"),
    ("皮肤科", "诊治各类皮肤病及性传播疾病"),
    ("眼科", "诊治各类眼部疾病及视力问题"),
]

DOCTOR_DATA = [
    # 心内科
    (
        "张心远",
        "心内科",
        "主任医师",
        "冠心病介入治疗，心律失常射频消融",
        ["心血管", "介入"],
    ),
    ("李心洁", "心内科", "副主任医师", "心力衰竭、心肌病综合诊治", ["心血管", "心衰"]),
    # 神经内科
    (
        "王神经",
        "神经内科",
        "主任医师",
        "脑血管病、头晕头痛、睡眠障碍",
        ["脑血管", "头痛"],
    ),
    (
        "赵脑科",
        "神经内科",
        "副主任医师",
        "癫痫、帕金森病、周围神经病",
        ["癫痫", "帕金森"],
    ),
    # 消化内科
    (
        "陈消化",
        "消化内科",
        "主任医师",
        "胃炎、溃疡、消化道出血、内镜诊治",
        ["胃肠", "内镜"],
    ),
    # 呼吸内科
    (
        "刘呼吸",
        "呼吸内科",
        "主任医师",
        "哮喘、慢阻肺、肺部感染、肺癌",
        ["哮喘", "感染"],
    ),
    # 骨科
    ("孙骨科", "骨科", "副主任医师", "关节置换、骨折手术、运动损伤", ["关节", "手术"]),
    # 儿科
    ("周儿科", "儿科", "主任医师", "小儿呼吸、消化常见病，儿童保健", ["儿科", "呼吸"]),
]


async def seed(db: AsyncSession):
    # 科室
    dept_map: dict[str, int] = {}
    for name, desc in DEPT_DATA:
        existing = await db.execute(select(Department).where(Department.name == name))
        if existing.scalar_one_or_none():
            continue
        dept = Department(name=name, description=desc)
        db.add(dept)
        await db.flush()
        dept_map[name] = dept.id
    print(f"科室: {len(dept_map)} 个")

    # 刷新已有科室映射
    result = await db.execute(select(Department))
    for d in result.scalars().all():
        dept_map[d.name] = d.id

    # Admin 账号
    admin_exists = await db.execute(select(User).where(User.email == "admin@clinic.ai"))
    if not admin_exists.scalar_one_or_none():
        db.add(
            User(
                email="admin@clinic.ai",
                password_hash=hash_password("admin123"),
                role=UserRole.ADMIN,
                name="系统管理员",
                gender="M",
            )
        )
        print("Admin: admin@clinic.ai / admin123")

    # AI Agent 账号
    agent_exists = await db.execute(select(User).where(User.email == "agent@clinic.ai"))
    if not agent_exists.scalar_one_or_none():
        db.add(
            User(
                email="agent@clinic.ai",
                password_hash=hash_password("agent123"),
                role=UserRole.ADMIN,  # 用 admin 角色，可调所有接口
                name="AI Agent",
                gender="M",
            )
        )
        print("AI Agent: agent@clinic.ai / agent123")

    # 医生
    user_map: dict[str, int] = {}
    for name, dept_name, title, specialty, tags in DOCTOR_DATA:
        dept_id = dept_map.get(dept_name)
        if not dept_id:
            print(f"ERROR: 科室 {dept_name} 不存在，跳过 {name}")
            continue

        existing_user = await db.execute(
            select(User).where(User.email == f"d_{name}@clinic.ai")
        )
        if existing_user.scalar_one_or_none():
            continue

        u = User(
            email=f"d_{name}@clinic.ai",
            password_hash=hash_password("123456"),
            role=UserRole.DOCTOR,
            name=name,
            gender="M" if name[0] not in "李赵周" else "F",
        )
        db.add(u)
        await db.flush()

        d = Doctor(
            user_id=u.id,
            department_id=dept_id,
            title=title,
            specialty=specialty,
            tags=tags,
        )
        db.add(d)
        await db.flush()
        user_map[name] = u.id
        doctor_id = d.id

        # 生成未来 7 天的排班
        today = date.today()
        for i in range(7):
            d_date = today + timedelta(days=i)
            for period in [Period.AM, Period.PM]:
                db.add(
                    Schedule(
                        doctor_id=doctor_id,
                        date=d_date,
                        period=period,
                        max_patients=20,
                        booked_count=0,
                    )
                )

    print(f"医生: {len(user_map)} 位 + 7天排班")

    # 嵌入知识规则到 PGVector
    await _embed_knowledge(db)

    await db.commit()
    print("种子数据写入完成")


async def _embed_knowledge(db: AsyncSession):
    """将 23 条药品相互作用规则编码存入 PGVector"""
    from app.rag.knowledge import KNOWLEDGE_RULES
    from app.rag.models import KnowledgeEmbedding
    from app.rag.embedding import encode_dense

    # 检查是否已有数据
    from sqlalchemy import func

    count = (
        await db.execute(select(func.count()).select_from(KnowledgeEmbedding))
    ).scalar()
    if count and count > 0:
        print(f"知识嵌入已存在 ({count} 条)，跳过")
        return

    texts = [r["rule"] for r in KNOWLEDGE_RULES]
    print(f"正在编码 {len(texts)} 条知识规则...")

    embeddings = await encode_dense(texts)
    print("编码完成，写入数据库...")

    for i, rule in enumerate(KNOWLEDGE_RULES):
        ke = KnowledgeEmbedding(
            text=rule["rule"],
            drugs=rule["drugs"],
            severity=rule["severity"],
            source_rule_id=str(i),
            embedding=embeddings[i],
        )
        db.add(ke)

    await db.flush()
    print(f"知识嵌入写入完成: {len(KNOWLEDGE_RULES)} 条")


async def main():
    async with async_session() as db:
        await seed(db)


if __name__ == "__main__":
    asyncio.run(main())
