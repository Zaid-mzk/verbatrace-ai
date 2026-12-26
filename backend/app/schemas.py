import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def validate_bcrypt_password_length(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must be no more than 72 UTF-8 bytes.")
    return password


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def strip_name(cls, name: str) -> str:
        name = name.strip()
        if len(name) < 2:
            raise ValueError("Name must contain at least 2 non-whitespace characters.")
        return name

    @field_validator("password")
    @classmethod
    def limit_bcrypt_password_bytes(cls, password: str) -> str:
        return validate_bcrypt_password_length(password)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("password")
    @classmethod
    def limit_bcrypt_password_bytes(cls, password: str) -> str:
        return validate_bcrypt_password_length(password)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: EmailStr
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    original_filename: str
    content_type: str
    file_size_bytes: int
    page_count: int | None
    status: str
    chunk_count: int = 0
    created_at: datetime

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
class SourceResponse(BaseModel):
    page_number: int
    chunk_index: int
    excerpt: str
class AskResponse(BaseModel):
    answer: str
    sources: list[SourceResponse]

class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: Literal["user", "assistant"]
    content: str
    sources: list[SourceResponse] | None = None
