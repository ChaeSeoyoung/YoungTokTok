import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from login_app.db.base import Base
from login_app.models.auth import utc_now


class PronunciationResult(Base):
    __tablename__ = "login_pronunciation_results"
    __table_args__ = (
        Index("ix_login_pronunciation_results_user_id", "user_id"),
        Index("ix_login_pronunciation_results_child_id", "child_profile_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("login_users.id", ondelete="CASCADE"), nullable=False
    )
    child_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("login_child_profiles.id", ondelete="CASCADE"), nullable=False
    )
    story_id: Mapped[str] = mapped_column(String(150), nullable=False)
    scene_number: Mapped[int] = mapped_column(Integer, nullable=False)
    target_word: Mapped[str] = mapped_column(String(100), nullable=False)
    narration: Mapped[str] = mapped_column(String(500), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    no_speech: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    assessment: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
