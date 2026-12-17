"""Pydantic models for Swiggy Food and Zomato OAuth 2.1 authentication."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import BaseModel, Field, HttpUrl, model_validator

from bhookh.config import DEFAULT_MCP_SCOPES, BhookhSettings, get_settings


class Platform(StrEnum):
    """Supported food delivery MCP platforms."""

    SWIGGY = "swiggy"
    ZOMATO = "zomato"


class DeliveryLocation(BaseModel):
    """Saved delivery address retrieved from a platform's MCP server.

    Attributes:
        platform: Platform owning this saved address.
        address_id: Platform-specific address identifier.
        label: User-assigned address label (e.g. ``"Home"``, ``"Work"``).
        formatted_address: Full human-readable street address.
        building_or_society: Concise building, apartment, society, or tech-park name
            deterministically extracted from ``formatted_address``.
        display_name: Human-readable disambiguated identifier (``"<label> — <building>"``
            when ``building_or_society`` is present and distinct from ``label``, else ``label``).
        is_default: Whether this is the user's default delivery address.
    """

    platform: Platform
    address_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    formatted_address: str = ""
    building_or_society: str | None = None
    display_name: str = ""
    is_default: bool = False

    @model_validator(mode="after")
    def _populate_display_name(self) -> DeliveryLocation:
        """Populate canonical ``display_name`` from ``label`` and ``building_or_society``.

        Returns:
            The validated ``DeliveryLocation`` instance.
        """
        lbl = self.label.strip()
        building = (self.building_or_society or "").strip() or None
        self.building_or_society = building

        if self.display_name.strip():
            self.display_name = self.display_name.strip()
            return self

        if building and building.lower() != lbl.lower() and building.lower() not in lbl.lower():
            self.display_name = f"{lbl} — {building}"
        else:
            self.display_name = lbl
        return self


class PlatformEndpointConfig(BaseModel):
    """Static or overridable connection metadata for an official MCP server.

    Attributes:
        platform: Target food delivery platform.
        display_name: Human-readable platform label.
        mcp_url: Streamable HTTP MCP server endpoint URL.
        default_scopes: Default OAuth 2.1 scopes to request.
        redirect_uri_override: Optional whitelisted OAuth redirect URI override.
        allow_loopback_callback: Whether to attempt a local loopback callback first.
    """

    platform: Platform
    display_name: str
    mcp_url: HttpUrl
    default_scopes: list[str] = Field(default_factory=lambda: list(DEFAULT_MCP_SCOPES))
    redirect_uri_override: str | None = None
    allow_loopback_callback: bool = True


class StoredPlatformAuth(BaseModel):
    """Persisted per-platform OAuth state inside ``tokens.json``.

    Attributes:
        platform: Target food delivery platform.
        server_url: MCP server URL associated with this credential record.
        tokens: OAuth 2.1 access and refresh token bundle.
        client_info: RFC 7591 dynamic client registration metadata.
        obtained_at: UTC timestamp when tokens were stored.
        redirect_uri_used: Redirect URI registered and used during OAuth login.
    """

    platform: Platform
    server_url: str
    tokens: OAuthToken | None = None
    client_info: OAuthClientInformationFull | None = None
    obtained_at: datetime | None = None
    redirect_uri_used: str | None = None


class TokenStoreFile(BaseModel):
    """Root schema for ``~/.config/bhookh/tokens.json``.

    Attributes:
        version: Schema version literal.
        platforms: Mapping of platform enum to stored authentication records.
    """

    version: Literal[1] = 1
    platforms: dict[Platform, StoredPlatformAuth] = Field(default_factory=dict)


class AuthStatus(StrEnum):
    """Connectivity and authentication status for a platform."""

    CONNECTED = "connected"
    EXPIRED = "expired"
    NOT_CONFIGURED = "not_configured"
    UNREACHABLE = "unreachable"
    REDIRECT_REJECTED = "redirect_rejected"


class PlatformAuthReport(BaseModel):
    """Status report returned by ``bhookh auth status`` and login verification.

    Attributes:
        platform: Target food delivery platform.
        status: Current connectivity or authentication state.
        mcp_url: MCP server endpoint checked.
        has_refresh_token: Whether a refresh token is persisted locally.
        expires_at: Approximate UTC expiry timestamp for the access token.
        saved_addresses_count: Number of saved addresses returned by live verification.
        address_labels: Disambiguated display names of saved addresses
            (e.g. ``["Home — Prestige Shantiniketan", "Work — Embassy TechVillage"]``).
        addresses: Full structured saved delivery addresses returned by live verification.
        detail: Human-readable diagnostic message or next-step hint.
    """

    platform: Platform
    status: AuthStatus
    mcp_url: str
    has_refresh_token: bool = False
    expires_at: datetime | None = None
    saved_addresses_count: int | None = None
    address_labels: list[str] = Field(default_factory=list)
    addresses: list[DeliveryLocation] = Field(default_factory=list)
    detail: str | None = None


def get_platform_endpoint_config(
    platform: Platform,
    settings: BhookhSettings | None = None,
) -> PlatformEndpointConfig:
    """Build the endpoint configuration for a given platform.

    Args:
        platform: Target platform.
        settings: Optional pre-loaded runtime settings.

    Returns:
        Configured ``PlatformEndpointConfig`` for the requested platform.
    """
    resolved = settings or get_settings()
    if platform is Platform.SWIGGY:
        return PlatformEndpointConfig(
            platform=Platform.SWIGGY,
            display_name="Swiggy Food",
            mcp_url=HttpUrl(resolved.swiggy_mcp_url),
            default_scopes=list(DEFAULT_MCP_SCOPES),
            redirect_uri_override=None,
            allow_loopback_callback=True,
        )
    return PlatformEndpointConfig(
        platform=Platform.ZOMATO,
        display_name="Zomato",
        mcp_url=HttpUrl(resolved.zomato_mcp_url),
        default_scopes=list(DEFAULT_MCP_SCOPES),
        redirect_uri_override=resolved.zomato_redirect_uri,
        allow_loopback_callback=True,
    )
