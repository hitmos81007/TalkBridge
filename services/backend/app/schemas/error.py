"""
Standardized error response schemas for TalkBridge API.
Provides consistent error structures across validation, HTTP, and internal errors.
"""

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Detailed error information."""

    code: str = Field(description="Machine-readable error code")
    message: str = Field(description="Human-readable error explanation")
    field: str | None = Field(default=None, description="Request field that caused the error, if applicable")


class ErrorResponse(BaseModel):
    """Root standardized error response."""

    error: ErrorDetail = Field(description="Structured error details")
