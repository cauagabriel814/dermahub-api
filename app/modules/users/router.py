"""User management — admin only."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.db.session import get_async_session
from app.models.user import User, UserRole
from app.modules.auth.dependencies import get_admin_user

router = APIRouter(prefix="/users", tags=["users"])


class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: UserRole = UserRole.secretary


class UserUpdate(BaseModel):
    name: str | None = None
    email: str | None = None
    role: UserRole | None = None


class PasswordReset(BaseModel):
    new_password: str


@router.get("")
async def list_users(
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_admin_user),
):
    result = await session.execute(
        select(User).where(User.clinic_id == current_user.clinic_id).order_by(User.name)
    )
    users = result.scalars().all()
    return [
        {
            "id": str(u.id),
            "clinic_id": str(u.clinic_id),
            "name": u.name,
            "email": u.email,
            "role": u.role.value,
            "created_at": u.created_at.isoformat(),
        }
        for u in users
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_admin_user),
):
    existing = await session.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email ja cadastrado")

    user = User(
        clinic_id=current_user.clinic_id,
        name=body.name,
        email=body.email,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)

    return {
        "id": str(user.id),
        "clinic_id": str(user.clinic_id),
        "name": user.name,
        "email": user.email,
        "role": user.role.value,
        "created_at": user.created_at.isoformat(),
    }


@router.patch("/{user_id}")
async def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_admin_user),
):
    result = await session.execute(
        select(User).where(User.clinic_id == current_user.clinic_id, User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if body.name is not None:
        user.name = body.name
    if body.email is not None:
        user.email = body.email
    if body.role is not None:
        user.role = body.role

    await session.commit()
    await session.refresh(user)

    return {
        "id": str(user.id),
        "clinic_id": str(user.clinic_id),
        "name": user.name,
        "email": user.email,
        "role": user.role.value,
        "created_at": user.created_at.isoformat(),
    }


@router.patch("/{user_id}/reset-password")
async def reset_user_password(
    user_id: uuid.UUID,
    body: PasswordReset,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_admin_user),
):
    result = await session.execute(
        select(User).where(User.clinic_id == current_user.clinic_id, User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.password_hash = hash_password(body.new_password)
    await session.commit()
    return {"ok": True}
