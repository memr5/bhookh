"""Pydantic v2 DTOs for the HTTP and SSE web API."""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from bhookh.auth.models import AuthStatus, DeliveryLocation, Platform, PlatformAuthReport
from bhookh.models.comparison import ComparisonResult, PlatformQuoteStatus

_TWO_PLACES = Decimal("0.01")

_PLATFORM_DISPLAY_NAMES: dict[Platform, str] = {
    Platform.SWIGGY: "Swiggy Food",
    Platform.ZOMATO: "Zomato",
}


class CompareFilters(BaseModel):
    """Optional quick-filter constraints selected before running a comparison.

    Attributes:
        dietary: Dietary preference (``"veg"``, ``"non_veg"``, or ``"any"``).
        max_budget_inr: Optional maximum landed-cost budget in INR (strictly positive).
        fast_delivery: Whether to prioritize faster delivery ETA.
    """

    dietary: Literal["veg", "non_veg", "any"] = "any"
    max_budget_inr: Decimal | None = Field(default=None, gt=0)
    fast_delivery: bool = False

    @field_validator("max_budget_inr")
    @classmethod
    def _quantize_budget(cls, value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        return value.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


class PlatformAddressSelection(BaseModel):
    """Explicit per-platform saved delivery address selectors.

    Attributes:
        swiggy: Optional Swiggy Food native address ID or badge.
        zomato: Optional Zomato native address ID or badge.
    """

    model_config = ConfigDict(extra="forbid")

    swiggy: str | None = None
    zomato: str | None = None

    @field_validator("swiggy", "zomato")
    @classmethod
    def _trim_selector(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CompareRequest(BaseModel):
    """Request body for ``POST /api/compare``.

    Attributes:
        query: Non-empty natural-language food comparison query.
        addresses: Optional explicit per-platform saved address selectors.
        address_hint: Optional cross-platform free-text address selector or hint.
        prior_context: Optional prior query carried forward from a clarification prompt.
        session_id: Optional per-tab browser session identifier for trace thread grouping.
        filters: Optional quick-filter constraints.
    """

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1)
    addresses: PlatformAddressSelection = Field(default_factory=PlatformAddressSelection)
    address_hint: str | None = None
    prior_context: str | None = None
    session_id: str | None = Field(default=None, max_length=128)
    filters: CompareFilters = Field(default_factory=CompareFilters)

    @field_validator("query")
    @classmethod
    def _trim_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            msg = "Query must not be empty or whitespace-only."
            raise ValueError(msg)
        return cleaned

    @field_validator("address_hint", "prior_context", "session_id", mode="before")
    @classmethod
    def _trim_optional_text(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        return cleaned or None


class ProgressStage(StrEnum):
    """Canonical streaming progress milestones for ``POST /api/compare``."""

    PARSING = "parsing"
    CHECKING_SWIGGY = "checking_swiggy"
    CHECKING_ZOMATO = "checking_zomato"
    SYNTHESIZING = "synthesizing"
    COMPLETED = "completed"
    ERROR = "error"


class CompareProgressEvent(BaseModel):
    """JSON payload emitted inside each SSE frame for ``POST /api/compare``.

    Attributes:
        event: Event discriminator (``"progress"``, ``"result"``, or ``"error"``).
        stage: Current pipeline stage.
        message: Short human-readable progress or error message (secret-free).
        platform: Optional platform associated with a progress update.
        platform_status: Optional status reported when a platform node completes.
        result: Final ``ComparisonResult`` populated only when ``event == "result"``.
        trace_id: Root LangSmith trace UUID populated only on terminal ``result`` events
            when tracing is enabled.
        retryable: Whether the UI should offer one-tap retry on failure.
    """

    event: Literal["progress", "result", "error"]
    stage: ProgressStage
    message: str
    platform: Platform | None = None
    platform_status: PlatformQuoteStatus | None = None
    result: ComparisonResult | None = None
    trace_id: str | None = None
    retryable: bool = True


class FeedbackRequest(BaseModel):
    """Request body for ``POST /api/feedback``.

    Attributes:
        trace_id: Root comparison trace UUID returned in the terminal SSE ``result`` frame.
        score: Binary rating (``1`` for thumbs up, ``0`` for thumbs down).
        comment: Optional short user comment (trimmed, max 500 chars after trimming).
    """

    model_config = ConfigDict(extra="forbid")

    trace_id: UUID
    score: Literal[0, 1]
    comment: str | None = Field(default=None, max_length=500)

    @field_validator("score", mode="before")
    @classmethod
    def _reject_non_int_score(cls, value: Any) -> Any:
        if isinstance(value, bool) or not isinstance(value, int):
            msg = "Score must be an integer (0 or 1)."
            raise ValueError(msg)
        return value

    @field_validator("comment", mode="before")
    @classmethod
    def _trim_comment(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        return cleaned or None


class FeedbackResponse(BaseModel):
    """Response body for ``POST /api/feedback``.

    Attributes:
        status: Confirmation discriminator (always ``"recorded"``).
        feedback_id: Feedback record identifier returned by LangSmith.
    """

    status: Literal["recorded"] = "recorded"
    feedback_id: str


class PlatformStatusSummary(BaseModel):
    """Sanitized per-platform connection and saved-address summary.

    Never exposes OAuth tokens, refresh flags, client secrets, or internal MCP URLs.

    Attributes:
        platform: Platform identifier (``swiggy`` or ``zomato``).
        display_name: Human-readable platform display name.
        status: Current authentication/connectivity state.
        expires_at: Approximate UTC access-token expiry timestamp.
        saved_addresses_count: Number of saved delivery locations returned.
        addresses: Structured saved delivery locations.
        detail: Diagnostic message or next-step guidance.
        login_command: CLI login command hint when ``status`` is ``not_configured`` or ``expired``.
    """

    platform: Platform
    display_name: str
    status: AuthStatus
    expires_at: datetime | None = None
    saved_addresses_count: int | None = None
    addresses: list[DeliveryLocation] = Field(default_factory=list)
    detail: str | None = None
    login_command: str | None = None

    @classmethod
    def from_auth_report(cls, report: PlatformAuthReport) -> PlatformStatusSummary:
        """Build a secret-free ``PlatformStatusSummary`` from a ``PlatformAuthReport``.

        Args:
            report: Raw authentication report from ``AuthService``.

        Returns:
            Sanitized summary safe to return in HTTP responses.
        """
        login_command: str | None = None
        if report.status in {AuthStatus.NOT_CONFIGURED, AuthStatus.EXPIRED}:
            login_command = f"bhookh auth login {report.platform.value}"

        return cls(
            platform=report.platform,
            display_name=_PLATFORM_DISPLAY_NAMES[report.platform],
            status=report.status,
            expires_at=report.expires_at,
            saved_addresses_count=report.saved_addresses_count,
            addresses=list(report.addresses),
            detail=report.detail,
            login_command=login_command,
        )


class StatusResponse(BaseModel):
    """Response body for ``GET /api/status`` and ``POST /api/status/refresh``.

    Attributes:
        platforms: Ordered list of sanitized platform status summaries.
        any_connected: ``True`` if at least one platform is currently connected.
        cached: ``True`` when served from in-memory cache; ``False`` after a live fetch.
        last_refreshed_at: UTC timestamp of the last live status fetch.
        refresh_warning: Optional warning when one or more platforms failed to refresh.
    """

    platforms: list[PlatformStatusSummary]
    any_connected: bool
    cached: bool
    last_refreshed_at: datetime | None = None
    refresh_warning: str | None = None
