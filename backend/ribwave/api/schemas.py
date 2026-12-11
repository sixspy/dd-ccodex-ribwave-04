"""作曲台请求体。字段名按值机习惯用工号和带号，不照搬通用用户表。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class LoginBody(BaseModel):
    badge: str = Field(min_length=1, max_length=32)
    pin: str = Field(min_length=1, max_length=64)


class PushBody(BaseModel):
    reel_no: str = Field(min_length=1, max_length=40)
    hex_body: str = Field(default="", max_length=800)
    note: str = Field(default="", max_length=200)


class DecodeBody(BaseModel):
    hex_body: str = Field(default="", max_length=800)
