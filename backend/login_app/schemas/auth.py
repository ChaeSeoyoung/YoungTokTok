from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from login_app.schemas.consent import ConsentCreate, ConsentResponse


class ChildGender(str, Enum):
    male = "male"
    female = "female"
    undisclosed = "undisclosed"


class ChildProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    age: int = Field(ge=0, le=18)
    gender: ChildGender


class ChildProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    age: int
    gender: ChildGender


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    child: ChildProfileCreate
    consents: ConsentCreate


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr


class SignupResponse(BaseModel):
    user: UserResponse
    child: ChildProfileResponse
    consent: ConsentResponse


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class MeResponse(BaseModel):
    user: UserResponse
    children: list[ChildProfileResponse]


class MessageResponse(BaseModel):
    message: str

