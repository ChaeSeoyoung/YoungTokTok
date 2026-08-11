from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator


class ConsentCreate(BaseModel):
    terms_agreed: bool = False
    privacy_agreed: bool = False
    privacy_policy_acknowledged: bool = False
    voice_data_agreed: bool = False
    camera_data_agreed: bool = False
    learning_data_agreed: bool = False
    analytics_agreed: bool = False
    guardian_consent_confirmed: bool = False


class ConsentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    child_profile_id: UUID
    terms_agreed: bool
    privacy_agreed: bool
    privacy_policy_acknowledged: bool
    voice_data_agreed: bool
    camera_data_agreed: bool
    learning_data_agreed: bool
    analytics_agreed: bool
    guardian_consent_confirmed: bool
    consent_version: str
    agreed_at: datetime
    updated_at: datetime


class ConsentUpdateRequest(BaseModel):
    child_profile_id: UUID
    terms_agreed: bool | None = None
    privacy_agreed: bool | None = None
    privacy_policy_acknowledged: bool | None = None
    voice_data_agreed: bool | None = None
    camera_data_agreed: bool | None = None
    learning_data_agreed: bool | None = None
    analytics_agreed: bool | None = None
    guardian_consent_confirmed: bool | None = None

    @model_validator(mode="after")
    def require_an_update(self) -> "ConsentUpdateRequest":
        if not any(
            value is not None
            for field, value in self.model_dump().items()
            if field != "child_profile_id"
        ):
            raise ValueError("변경할 동의 항목을 하나 이상 입력해야 합니다.")
        return self


class ConsentListResponse(BaseModel):
    consents: list[ConsentResponse]
