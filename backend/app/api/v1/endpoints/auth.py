from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.core.database import get_db
from app.core.security import verify_password, get_password_hash, create_access_token, decode_token
from app.core.config import settings
from app.core.token_blocklist import revoke_token
from app.models.user import User, UserPermission
from app.api.v1.schemas.auth import (
    Token, UserRead, UserCreate, UserUpdate, UserNameRead, PasswordChange, PermissionsRead
)
from app.api.v1.deps import get_current_active_user, get_current_superuser

router = APIRouter()

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def _build_token_response(user: User) -> Token:
    """Build the full token response including permissions."""
    perms = user.permissions
    perm_data = PermissionsRead.model_validate(perms) if perms else PermissionsRead()
    token = create_access_token(data={"sub": user.username})
    return Token(
        access_token=token,
        token_type="bearer",
        username=user.username,
        user_id=user.id,
        role="admin" if user.is_superuser else "user",
        email=user.email,
        permissions=perm_data,
    )


@router.post("/token", response_model=Token)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User)
        .where(User.username == form_data.username)
        .options(selectinload(User.permissions))
    )
    user = result.scalar_one_or_none()

    # Account lockout check
    if user and user.locked_until:
        if datetime.now(timezone.utc) < user.locked_until.replace(tzinfo=timezone.utc):
            remaining = int((user.locked_until.replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).total_seconds() / 60) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Account locked. Try again in {remaining} minute(s).",
            )
        else:
            user.failed_login_attempts = 0
            user.locked_until = None

    if not user or not verify_password(form_data.password, user.hashed_password):
        if user:
            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
                user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=LOCKOUT_MINUTES)
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(status_code=400, detail="Account is disabled")

    # Reset failed attempts on success
    user.failed_login_attempts = 0
    user.locked_until = None
    await db.commit()
    result2 = await db.execute(
        select(User).where(User.id == user.id).options(selectinload(User.permissions))
    )
    user = result2.scalar_one()
    return _build_token_response(user)


@router.post("/register", response_model=UserRead, status_code=201)
async def register(
    body: UserCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.username == body.username))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already taken")

    if body.email:
        result = await db.execute(select(User).where(User.email == body.email))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        username=body.username,
        email=body.email,
        hashed_password=get_password_hash(body.password),
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    await db.flush()  # get user.id before adding permissions

    perms = UserPermission(user_id=user.id)
    db.add(perms)
    await db.commit()
    # Reload with permissions eager-loaded
    result2 = await db.execute(
        select(User).where(User.id == user.id).options(selectinload(User.permissions))
    )
    return result2.scalar_one()


@router.post("/token/logout", status_code=204)
async def logout(
    request: Request,
    _: User = Depends(get_current_active_user),
):
    """Revoke the current access token so it cannot be reused."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[len("Bearer "):]
        payload = decode_token(token)
        if payload and payload.get("jti"):
            exp = payload.get("exp", 0)
            now = int(datetime.now(timezone.utc).timestamp())
            ttl = max(exp - now, 1)
            await revoke_token(payload["jti"], ttl)


@router.get("/token/refresh", response_model=Token)
async def refresh_token(
    current_user: User = Depends(get_current_active_user),
):
    return _build_token_response(current_user)


@router.get("/users/me", response_model=UserRead)
async def read_me(current_user: User = Depends(get_current_active_user)):
    return current_user


@router.get("/users/names", response_model=list[UserNameRead])
async def list_user_names(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Lightweight endpoint returning only id+username — used by dropdowns."""
    result = await db.execute(select(User.id, User.username).where(User.is_active == True))
    rows = result.all()
    return [{"id": r.id, "username": r.username} for r in rows]


@router.get("/users", response_model=list[UserRead])
async def list_users(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(User).options(selectinload(User.permissions)))
    return result.scalars().all()


@router.post("/users", response_model=UserRead, status_code=201)
async def create_user(
    body: UserCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(User).where(User.username == body.username))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already registered")
    user = User(
        username=body.username,
        email=body.email,
        hashed_password=get_password_hash(body.password),
    )
    db.add(user)
    await db.flush()
    db.add(UserPermission(user_id=user.id))
    await db.commit()
    await db.refresh(user)
    return user


@router.get("/users/{user_id}", response_model=UserRead)
async def get_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.put("/users/{user_id}", response_model=UserRead)
async def update_user(
    user_id: int,
    body: UserUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if body.email is not None:
        user.email = body.email
    if body.password is not None:
        user.hashed_password = get_password_hash(body.password)
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.permissions is not None:
        if user.permissions:
            for field, val in body.permissions.model_dump().items():
                setattr(user.permissions, field, val)
        else:
            db.add(UserPermission(user_id=user.id, **body.permissions.model_dump()))
    await db.commit()
    await db.refresh(user)
    return user


@router.delete("/users/{user_id}", status_code=204)
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superuser),
):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    await db.delete(user)
    await db.commit()


@router.post("/users/me/change-password", status_code=204)
async def change_password(
    body: PasswordChange,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    current_user.hashed_password = get_password_hash(body.new_password)
    await db.commit()
    # Invalidate the token used for this request
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[len("Bearer "):]
        payload = decode_token(token)
        if payload and payload.get("jti"):
            exp = payload.get("exp", 0)
            now = int(datetime.now(timezone.utc).timestamp())
            ttl = max(exp - now, 1)
            await revoke_token(payload["jti"], ttl)
