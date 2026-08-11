from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from login_app.core.security import decode_access_token
from login_app.db.session import get_db
from login_app.models.auth import User
from login_app.models.revoked_token import RevokedToken
from login_app.services.auth_service import ResourceNotFoundError, get_user


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/login/login")


@dataclass(frozen=True)
class CurrentAuth:
    user: User
    payload: dict


async def get_current_auth(
    token: str = Depends(oauth2_scheme), session: AsyncSession = Depends(get_db)
) -> CurrentAuth:
    try:
        payload = decode_access_token(token)
        user_id = UUID(payload["sub"])
    except (ValueError, KeyError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="유효하지 않은 인증입니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    revoked = await session.scalar(select(RevokedToken).where(RevokedToken.jti == payload["jti"]))
    if revoked is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그아웃된 인증 토큰입니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user = await get_user(session, user_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="유효하지 않은 인증입니다.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return CurrentAuth(user=user, payload=payload)

