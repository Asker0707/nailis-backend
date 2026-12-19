"""Аккаунт ученицы: смена пароля из личного кабинета (/user/dashboard, блок «Смена пароля»)."""

import logging

from fastapi import APIRouter, Depends, Form, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from auth.dependencies import get_current_user
from auth.security import get_password_hash, verify_password
from core.config import settings
from db import models
from db.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Аккаунт"])


class PasswordChangeResponse(BaseModel):
    detail: str


@router.put("/api/account/password", response_model=PasswordChangeResponse)
async def change_password(
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> PasswordChangeResponse:
    """Смена пароля текущего пользователя."""
    user = await db.get(models.User, current_user.id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    if not verify_password(current_password, str(user.hashed_password)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Текущий пароль указан неверно")

    min_len = int(getattr(settings, "MIN_PASSWORD_LENGTH", 8) or 8)
    if len(new_password) < min_len:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Новый пароль должен быть не короче {min_len} символов",
        )
    if new_password != confirm_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Пароли не совпадают")
    if new_password == current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Новый пароль должен отличаться от текущего",
        )

    user.hashed_password = get_password_hash(new_password)
    await db.commit()
    logger.info("Пользователь %s сменил пароль", user.email)
    return PasswordChangeResponse(detail="Пароль обновлён")
