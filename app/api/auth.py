from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import Request

from app import auth as auth_utils
from app.database import get_db
from app.models.user import User, UserRole
from app.rate_limit import login_limiter
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    # 检查邮箱是否已注册
    existing = await db.execute(select(User).where(User.email == req.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="邮箱已注册")

    # 校验角色
    if req.role not in [r.value for r in UserRole]:
        raise HTTPException(status_code=400, detail=f"无效角色: {req.role}")

    user = User(
        email=req.email,
        password_hash=auth_utils.hash_password(req.password),
        role=UserRole(req.role),
        name=req.name,
        phone=req.phone,
        gender=req.gender,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="用户登录",
    description="返回 JWT token，限流 5次/分/IP。患者: patient@clinic.ai/123456，医生: d_张心远@clinic.ai/123456，管理员: admin@clinic.ai/admin123",
)
async def login(
    req: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _rate: None = Depends(login_limiter),
):
    result = await db.execute(select(User).where(User.email == req.email))
    user = result.scalar_one_or_none()
    if not user or not auth_utils.verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="邮箱或密码错误")

    token = auth_utils.create_access_token({"sub": user.id, "role": user.role.value})
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        role=user.role.value,
        name=user.name,
    )


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(auth_utils.get_current_user)):
    return user
