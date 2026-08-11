import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from login_app.db.base import Base

if TYPE_CHECKING:
    from login_app.models.auth import ChildProfile, User
from login_app.models.auth import utc_now


class Consent(Base):
    __tablename__ = "login_consents"
    __table_args__ = (UniqueConstraint("user_id", "child_profile_id", name="uq_login_consents_user_child"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("login_users.id", ondelete="CASCADE"), nullable=False
    )
    child_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("login_child_profiles.id", ondelete="CASCADE"), nullable=False
    )
    terms_agreed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    privacy_agreed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    privacy_policy_acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False)
    voice_data_agreed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    camera_data_agreed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    learning_data_agreed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    analytics_agreed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    guardian_consent_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    consent_version: Mapped[str] = mapped_column(String(30), nullable=False, default="v1")
    agreed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    user: Mapped["User"] = relationship(back_populates="consents")
    child_profile: Mapped["ChildProfile"] = relationship(back_populates="consent")
