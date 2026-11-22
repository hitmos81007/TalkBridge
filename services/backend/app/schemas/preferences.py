"""
Language pair preference schemas.
Validates Tamil (ta-IN) and Telugu (te-IN) v1 requirements.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

SupportedLanguage = Literal["ta-IN", "te-IN"]


class UserPreferenceBase(BaseModel):
    """Base language pair fields."""

    my_language: SupportedLanguage = Field(
        default="ta-IN",
        description="Source language of the mobile application user (ta-IN or te-IN)",
    )
    other_language: SupportedLanguage = Field(
        default="te-IN",
        description="Source language of the remote telephone participant (ta-IN or te-IN)",
    )
    region_hint: str | None = Field(
        default=None,
        max_length=64,
        description="Optional dialect/region hint (informational only; no tuned dialect claim)",
    )

    @model_validator(mode="after")
    def validate_languages_differ(self) -> "UserPreferenceBase":
        if self.my_language == self.other_language:
            raise ValueError(
                f"my_language ({self.my_language}) and other_language ({self.other_language}) "
                "must be different. A translation pair requires two distinct languages."
            )
        return self


class UserPreferenceUpdate(UserPreferenceBase):
    """Payload for updating language preferences."""

    pass


class UserPreferenceResponse(UserPreferenceBase):
    """Public preference response."""

    device_id: uuid.UUID = Field(description="Associated device installation ID")
    updated_at: datetime = Field(description="Timestamp of last preference update")

    model_config = {"from_attributes": True}
