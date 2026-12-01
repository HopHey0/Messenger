import re

from pydantic import Field, field_validator

from libs.messenger_common.models import ContractModel


class Credentials(ContractModel):
    email: str
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value) or len(value) > 254:
            raise ValueError("Некорректная электронная почта")
        return value.casefold()


class Verification(ContractModel):
    email: str
    code: str = Field(min_length=1, max_length=32)


class ProfilePatch(ContractModel):
    display_name: str = ""
    bio: str = ""
