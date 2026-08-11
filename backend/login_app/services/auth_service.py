from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from login_app.core.security import hash_password, verify_password
from login_app.models.auth import ChildProfile, User
from login_app.models.consent import Consent
from login_app.models.revoked_token import RevokedToken
from login_app.schemas.auth import SignupRequest
from login_app.schemas.consent import ConsentUpdateRequest


class DuplicateEmailError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class RequiredConsentError(Exception):
    def __init__(self, fields: list[str]):
        self.fields = fields
        super().__init__("필수 동의 항목이 누락되었습니다.")


class GuardianConsentError(Exception):
    pass


class ResourceNotFoundError(Exception):
    pass


REQUIRED_CONSENT_FIELDS = (
    "terms_agreed",
    "privacy_agreed",
    "privacy_policy_acknowledged",
    "voice_data_agreed",
    "camera_data_agreed",
    "learning_data_agreed",
)


async def register_user(session: AsyncSession, request: SignupRequest) -> tuple[User, ChildProfile, Consent]:
    email = str(request.email).lower()
    missing_fields = [field for field in REQUIRED_CONSENT_FIELDS if not getattr(request.consents, field)]
    if missing_fields:
        raise RequiredConsentError(missing_fields)
    if request.child.age < 14 and not request.consents.guardian_consent_confirmed:
        raise GuardianConsentError("만 14세 미만 아동은 법정대리인 동의 확인이 필요합니다.")

    existing = await session.scalar(select(User).where(User.email == email))
    if existing:
        raise DuplicateEmailError

    user = User(email=email, password_hash=hash_password(request.password))
    child = ChildProfile(
        user=user,
        name=request.child.name.strip(),
        age=request.child.age,
        gender=request.child.gender.value,
    )
    consent = Consent(
        user=user,
        child_profile=child,
        **request.consents.model_dump(),
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise DuplicateEmailError from exc
    await session.refresh(user)
    await session.refresh(child)
    await session.refresh(consent)
    return user, child, consent


async def authenticate_user(session: AsyncSession, email: str, password: str) -> User:
    query = (
        select(User)
        .where(User.email == email.lower())
        .options(selectinload(User.children), selectinload(User.consents))
    )
    user = await session.scalar(query)
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise InvalidCredentialsError
    return user


async def get_user(session: AsyncSession, user_id: UUID) -> User:
    query = (
        select(User)
        .where(User.id == user_id, User.is_active.is_(True))
        .options(selectinload(User.children), selectinload(User.consents))
    )
    user = await session.scalar(query)
    if user is None:
        raise ResourceNotFoundError("사용자를 찾을 수 없습니다.")
    return user


async def get_user_consents(session: AsyncSession, user_id: UUID) -> list[Consent]:
    query = select(Consent).where(Consent.user_id == user_id).order_by(Consent.agreed_at.desc())
    return list((await session.scalars(query)).all())


async def update_user_consent(
    session: AsyncSession, user_id: UUID, request: ConsentUpdateRequest
) -> Consent:
    query = select(Consent).where(
        Consent.user_id == user_id,
        Consent.child_profile_id == request.child_profile_id,
    )
    consent = await session.scalar(query)
    if consent is None:
        raise ResourceNotFoundError("해당 자녀 프로필의 동의 정보를 찾을 수 없습니다.")

    update_values = request.model_dump(exclude={"child_profile_id"}, exclude_none=True)
    for field, value in update_values.items():
        setattr(consent, field, value)
    consent.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(consent)
    return consent


async def revoke_token(session: AsyncSession, user_id: UUID, payload: dict) -> None:
    expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    existing = await session.get(RevokedToken, payload["jti"])
    if existing is None:
        session.add(
            RevokedToken(
                jti=payload["jti"],
                user_id=user_id,
                expires_at=expires_at,
            )
        )
        await session.commit()

