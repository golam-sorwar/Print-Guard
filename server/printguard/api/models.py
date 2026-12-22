"""Shapes of the data the web service accepts."""
from pydantic import BaseModel, Field


class Enroll(BaseModel):
    key: str
    hostname: str = Field(min_length=1, max_length=200)
    os_user: str = Field(min_length=1, max_length=200)
    os: str = Field("", max_length=100)
    location: str = Field("", max_length=200)
    version: str = Field("", max_length=40)


class Decision(BaseModel):
    job_ids: list[int]


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class Approval(Decision, Credentials):
    stay: bool = False


class SessionToken(BaseModel):
    session: str = Field(min_length=1, max_length=100)


class SessionApproval(Decision, SessionToken):
    pass


class VerifyLink(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    email_field: str = Field(min_length=1, max_length=100)
    password_field: str = Field(min_length=1, max_length=100)
    success_by_status_only: bool = False
    success_field: str = Field("", max_length=200)
    success_value: str = Field("", max_length=200)      # as typed; "" means any value
    name_field: str = Field("", max_length=200)


class SettingsEdit(BaseModel):
    verify: VerifyLink
    stay_minutes: int = Field(ge=0, le=240)
    password: str = Field(min_length=1, max_length=1024)


class VerifyTest(Credentials):
    verify: VerifyLink


class PasswordChange(BaseModel):
    current: str = Field(min_length=1, max_length=1024)
    new: str = Field(min_length=12, max_length=1024)


class DeviceEdit(BaseModel):
    location: str = Field(max_length=200)


class Reason(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class Hold(Reason):
    on_hold: bool
