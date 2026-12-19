"""Админка: ученики — список, создание аккаунта, сброс пароля и доступ к курсам.

Открытая регистрация выключена (settings.REGISTRATION_ENABLED): аккаунты учениц создаёт
администратор. Пароль генерируется и показывается один раз — в базе только хеш.
"""

import logging
import re
import secrets
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import exists, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.dependencies import require_admin
from auth.security import get_password_hash
from core.templating import CsrfTemplates
from db import models
from db.database import get_db
from services.course_access import grant_course_access, revoke_course_access

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/students", tags=["Админ: ученики"])
templates = CsrfTemplates(directory="templates")

# без похожих символов (0/O, 1/l/I), чтобы пароль легко переписать с экрана
_PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_PASSWORD_LENGTH = 12


# Логин ученицы: латиница, цифры, точка, дефис, подчёркивание (и @ — если захочется почту).
# Временно хранится в колонке users.email: учениц пока не привязываем к людям (без имени и почты).
_LOGIN_RE = re.compile(r"^[a-z0-9._@-]{3,64}$")


async def _suggest_login(db: AsyncSession) -> str:
    """Следующий свободный логин вида user01, user02 …"""
    taken = set(
        (await db.execute(select(models.User.email).where(models.User.email.like("user%")))).scalars().all()
    )
    number = 1
    while f"user{number:02d}" in taken:
        number += 1
    return f"user{number:02d}"


def generate_password() -> str:
    return "".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(_PASSWORD_LENGTH))


async def _paid_courses(db: AsyncSession) -> list[models.Course]:
    return list(
        (
            await db.execute(
                select(models.Course)
                .where(models.Course.is_free.is_(False))
                .order_by(models.Course.title.asc())
            )
        ).scalars().all()
    )


def _credentials_response(
    request: Request,
    current_user: models.User,
    student: models.User,
    password: str,
    *,
    created: bool,
    course: models.Course | None = None,
) -> HTMLResponse:
    """Страница с логином и паролем. Без редиректа: пароль живёт только в этом ответе."""
    response = templates.TemplateResponse(
        "admin/student_credentials.html",
        {
            "request": request,
            "user": current_user,
            "student": student,
            "password": password,
            "created": created,
            "course": course,
            "login_url": str(request.base_url).rstrip("/") + "/auth/login",
        },
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/", response_class=HTMLResponse)
async def students_list_page(
    request: Request,
    q: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(require_admin),
):
    """Полный список учеников сразу; поиск фильтрует на странице."""
    students = list(
        (
            await db.execute(
                select(models.User)
                .where(
                    models.User.is_admin.is_(False),
                    models.User.role != models.UserRole.admin,
                )
                .order_by(models.User.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    access_counts: dict[UUID, int] = {}
    if students:
        rows = await db.execute(
            select(
                models.UserCourseAccess.user_id,
                func.count(models.UserCourseAccess.id),
            )
            .where(models.UserCourseAccess.user_id.in_([s.id for s in students]))
            .group_by(models.UserCourseAccess.user_id)
        )
        access_counts = {row[0]: int(row[1]) for row in rows.fetchall()}

    return templates.TemplateResponse(
        "admin/students_list.html",
        {
            "request": request,
            "user": current_user,
            "students": students,
            "access_counts": access_counts,
            "q": (q or "").strip(),
        },
    )


@router.get("/new", response_class=HTMLResponse)
async def student_new_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(require_admin),
):
    return templates.TemplateResponse(
        "admin/student_new.html",
        {
            "request": request,
            "user": current_user,
            "courses": await _paid_courses(db),
            "form": {"login": await _suggest_login(db)},
            "error": None,
        },
    )


@router.post("/new", response_class=HTMLResponse)
async def student_create(
    request: Request,
    login: str = Form(""),
    course_id: str = Form(""),
    consent: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(require_admin),
):
    form = {
        "login": login.lower().strip(),
        "course_id": course_id.strip(),
        "consent": consent == "1",
    }

    async def form_error(message: str) -> HTMLResponse:
        return templates.TemplateResponse(
            "admin/student_new.html",
            {
                "request": request,
                "user": current_user,
                "courses": await _paid_courses(db),
                "form": form,
                "error": message,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if not _LOGIN_RE.match(form["login"]):
        return await form_error(
            "Логин — от 3 до 64 символов: латинские буквы, цифры, точка, дефис или подчёркивание. Например: user01."
        )
    if not form["consent"]:
        return await form_error(
            "Отметьте, что ученица приняла оферту и согласилась на обработку персональных данных."
        )
    if await db.scalar(select(exists().where(models.User.email == form["login"]))):
        return await form_error("Такой логин уже занят — выберите другой.")

    course = None
    if form["course_id"]:
        try:
            course = await db.get(models.Course, UUID(form["course_id"]))
        except ValueError:
            course = None
        if course is None:
            return await form_error("Курс не найден — выберите его из списка ещё раз.")

    password = generate_password()
    student = models.User(
        email=form["login"],
        hashed_password=get_password_hash(password),
        consent_confirmed_at=datetime.now(timezone.utc),
    )
    try:
        db.add(student)
        await db.flush()
        if course is not None:
            # в той же транзакции, что и аккаунт: либо создаются оба, либо ничего
            db.add(models.UserCourseAccess(
                user_id=student.id,
                course_id=course.id,
                granted_by_id=current_user.id,
                note="выдан при создании аккаунта",
            ))
        await db.commit()
        await db.refresh(student)
    except SQLAlchemyError:
        await db.rollback()
        logger.exception("Не удалось создать ученицу %s", form["login"])
        return await form_error("Не удалось создать аккаунт. Попробуйте ещё раз.")

    logger.info(
        "Администратор %s создал аккаунт ученицы %s%s",
        current_user.email, student.email, f" с доступом к курсу {course.id}" if course else "",
    )
    return _credentials_response(request, current_user, student, password, created=True, course=course)


@router.post("/{student_id}/password", response_class=HTMLResponse)
async def student_reset_password(
    student_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(require_admin),
):
    student = await db.get(models.User, student_id)
    if not student or student.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Ученик не найден")

    password = generate_password()
    student.hashed_password = get_password_hash(password)
    await db.commit()
    logger.info("Администратор %s задал новый пароль ученице %s", current_user.email, student.email)
    return _credentials_response(request, current_user, student, password, created=False)


@router.get("/{student_id}", response_class=HTMLResponse)
async def student_detail_page(
    student_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(require_admin),
):
    student = (
        await db.execute(select(models.User).where(models.User.id == student_id))
    ).scalars().first()
    if not student or student.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Ученик не найден")

    courses = (
        await db.execute(select(models.Course).order_by(models.Course.title.asc()))
    ).scalars().all()
    grants = (
        await db.execute(
            select(models.UserCourseAccess).where(
                models.UserCourseAccess.user_id == student.id
            )
        )
    ).scalars().all()
    granted_ids = {g.course_id for g in grants}
    grant_by_course = {g.course_id: g for g in grants}

    return templates.TemplateResponse(
        "admin/student_detail.html",
        {
            "request": request,
            "user": current_user,
            "student": student,
            "courses": courses,
            "granted_ids": granted_ids,
            "grant_by_course": grant_by_course,
        },
    )


@router.post("/{student_id}/access/grant")
async def grant_access_form(
    student_id: UUID,
    course_id: UUID = Form(...),
    note: str = Form(""),
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(require_admin),
):
    student = (
        await db.execute(select(models.User).where(models.User.id == student_id))
    ).scalars().first()
    if not student or student.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Ученик не найден")

    course = (
        await db.execute(select(models.Course).where(models.Course.id == course_id))
    ).scalars().first()
    if not course:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Курс не найден")

    await grant_course_access(
        db,
        user_id=student.id,
        course_id=course.id,
        granted_by_id=current_user.id,
        note=(note or "").strip() or None,
    )
    return RedirectResponse(
        f"/admin/students/{student_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{student_id}/access/revoke")
async def revoke_access_form(
    student_id: UUID,
    course_id: UUID = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(require_admin),
):
    student = (
        await db.execute(select(models.User).where(models.User.id == student_id))
    ).scalars().first()
    if not student or student.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Ученик не найден")

    await revoke_course_access(db, user_id=student.id, course_id=course_id)
    return RedirectResponse(
        f"/admin/students/{student_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
