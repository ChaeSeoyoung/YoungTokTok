from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from login_app.api.deps import CurrentAuth, get_current_auth
from login_app.core.config import get_settings
from login_app.core.security import create_access_token
from login_app.db.session import get_db
from login_app.schemas.auth import (
    LoginRequest,
    MeResponse,
    MessageResponse,
    SignupRequest,
    SignupResponse,
    TokenResponse,
    UserResponse,
)
from login_app.schemas.consent import ConsentListResponse, ConsentResponse, ConsentUpdateRequest
from login_app.services.auth_service import (
    DuplicateEmailError,
    GuardianConsentError,
    InvalidCredentialsError,
    RequiredConsentError,
    ResourceNotFoundError,
    authenticate_user,
    get_user_consents,
    register_user,
    revoke_token,
    update_user_consent,
)


router = APIRouter(prefix="/api/login", tags=["login"])


@router.post("/signup", response_model=SignupResponse, status_code=status.HTTP_201_CREATED)
async def signup(request: SignupRequest, session: AsyncSession = Depends(get_db)) -> SignupResponse:
    try:
        user, child, consent = await register_user(session, request)
    except DuplicateEmailError as exc:
        raise HTTPException(status_code=409, detail="이미 가입된 이메일입니다.") from exc
    except RequiredConsentError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": "필수 동의 항목이 누락되었습니다.", "fields": exc.fields},
        ) from exc
    except GuardianConsentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return SignupResponse(
        user=UserResponse.model_validate(user),
        child=child,
        consent=consent,
    )


@router.post("/login", response_model=TokenResponse)
async def login(request: LoginRequest, session: AsyncSession = Depends(get_db)) -> TokenResponse:
    try:
        user = await authenticate_user(session, str(request.email), request.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=401, detail="이메일 또는 비밀번호가 올바르지 않습니다.") from exc
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        expires_in=get_settings().jwt_expire_minutes * 60,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=MeResponse)
async def me(auth: CurrentAuth = Depends(get_current_auth)) -> MeResponse:
    return MeResponse(user=UserResponse.model_validate(auth.user), children=auth.user.children)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    auth: CurrentAuth = Depends(get_current_auth), session: AsyncSession = Depends(get_db)
) -> MessageResponse:
    await revoke_token(session, auth.user.id, auth.payload)
    return MessageResponse(message="로그아웃되었습니다.")


@router.get("/consents", response_model=ConsentListResponse)
async def get_consents(
    auth: CurrentAuth = Depends(get_current_auth), session: AsyncSession = Depends(get_db)
) -> ConsentListResponse:
    consents = await get_user_consents(session, auth.user.id)
    return ConsentListResponse(consents=consents)


@router.patch("/consents", response_model=ConsentResponse)
async def patch_consents(
    request: ConsentUpdateRequest,
    auth: CurrentAuth = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db),
) -> ConsentResponse:
    try:
        consent = await update_user_consent(session, auth.user.id, request)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ConsentResponse.model_validate(consent)

