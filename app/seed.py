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
    # 心内科 (3)
    ("张心远", "心内科", "主任医师", "冠心病介入治疗，心律失常射频消融", ["心血管", "介入"]),
    ("李心洁", "心内科", "副主任医师", "心力衰竭、心肌病综合诊治", ["心血管", "心衰"]),
    ("王志明", "心内科", "主治医师", "高血压、高脂血症管理", ["高血压", "预防"]),
    # 神经内科 (2)
    ("陈神经", "神经内科", "主任医师", "脑血管病、头晕头痛、睡眠障碍", ["脑血管", "头痛"]),
    ("赵敏慧", "神经内科", "副主任医师", "癫痫、帕金森病、周围神经病", ["癫痫", "帕金森"]),
    # 消化内科 (2)
    ("刘消化", "消化内科", "主任医师", "胃炎、溃疡、消化道出血、内镜诊治", ["胃肠", "内镜"]),
    ("孙晓芳", "消化内科", "副主任医师", "肝炎、肝硬化、胰腺炎诊治", ["肝病", "胰腺"]),
    # 呼吸内科 (2)
    ("周呼吸", "呼吸内科", "主任医师", "哮喘、慢阻肺、肺部感染", ["哮喘", "感染"]),
    ("吴晓明", "呼吸内科", "副主任医师", "肺结节、肺癌筛查与诊治", ["肺结节", "肿瘤"]),
    # 骨科 (2)
    ("郑骨科", "骨科", "主任医师", "关节置换、脊柱微创手术", ["关节", "脊柱"]),
    ("冯建华", "骨科", "副主任医师", "骨折手术、运动损伤康复", ["创伤", "运动"]),
    # 儿科 (2)
    ("黄儿科", "儿科", "主任医师", "小儿呼吸、消化常见病，儿童保健", ["儿科", "呼吸"]),
    ("杨丽华", "儿科", "副主任医师", "新生儿疾病、早产儿管理", ["新生儿", "营养"]),
    # 皮肤科 (2)
    ("沈皮肤", "皮肤科", "主任医师", "银屑病、湿疹、痤疮诊治", ["银屑病", "过敏"]),
    ("吕方", "皮肤科", "主治医师", "皮肤美容、激光治疗", ["美容", "激光"]),
    # 眼科 (2)
    ("许眼科", "眼科", "主任医师", "白内障、青光眼手术", ["白内障", "青光眼"]),
    ("何明", "眼科", "副主任医师", "眼底病、近视防控", ["眼底", "屈光"]),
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
            gender="F" if name[-1] in "芳慧丽敏华方明洁" else "M",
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

        # 生成未来 14 天的排班
        today = date.today()
        for i in range(14):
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

    print(f"医生: {len(user_map)} 位 + 14天排班")

    # 嵌入知识规则到 PGVector
    await _embed_knowledge(db)

    await db.commit()
    print("种子数据写入完成")


async def _embed_knowledge(db: AsyncSession):
    """将 23 条药品相互作用规则编码存入 PGVector（通过 ingestion 管线）"""
    from app.rag.ingestion import get_embedding_count, clear_and_reingest

    count = await get_embedding_count(db)
    if count > 0:
        print(f"知识嵌入已存在 ({count} 条)，跳过。如需重建请调 API reingest")
        return

    total = await clear_and_reingest(db)
    print(f"知识嵌入写入完成: {total} 条")


async def main():
    async with async_session() as db:
        await seed(db)


if __name__ == "__main__":
    asyncio.run(main())
