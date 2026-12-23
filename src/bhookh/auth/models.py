"""Pydantic models for Swiggy Food and Zomato OAuth 2.1 authentication."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from enum import StrEnum
from typing import Literal

from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import BaseModel, Field, HttpUrl, model_validator

from bhookh.config import DEFAULT_MCP_SCOPES, BhookhSettings, get_settings

_CROCKFORD_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
_MAX_BADGE_SLUG_LEN = 14
_BADGE_TOKEN_RE = re.compile(r"[a-z0-9]+")
_BADGE_STOP_WORDS: frozenset[str] = frozenset(
    {
        "apartments",
        "apartment",
        "residency",
        "towers",
        "tower",
        "society",
        "chs",
        "layout",
        "road",
        "street",
        "main",
        "cross",
        "phase",
        "block",
        "sector",
        "enclave",
        "heights",
        "complex",
        "gardens",
        "garden",
        "plaza",
        "park",
        "villas",
        "villa",
        "estates",
        "estate",
        "floor",
        "wing",
        "flat",
        "home",
        "work",
        "other",
        "friends",
        "family",
        "and",
    }
)


class Platform(StrEnum):
    """Supported food delivery MCP platforms."""

    SWIGGY = "swiggy"
    ZOMATO = "zomato"


def _extract_badge_slug(text: str | None) -> str | None:
    """Extract a descriptive lowercase alphanumeric badge slug from text.

    Args:
        text: Candidate building/society name or label text.

    Returns:
        Best descriptive token (capped at ``_MAX_BADGE_SLUG_LEN`` chars), or ``None``.
    """
    if not text or not text.strip():
        return None
    tokens = [
        tok
        for tok in _BADGE_TOKEN_RE.findall(text.lower())
        if len(tok) >= 2 and any("a" <= ch <= "z" for ch in tok)
    ]
    if not tokens:
        return None
    descriptive = [tok for tok in tokens if tok not in _BADGE_STOP_WORDS]
    if not descriptive:
        return None

    best = descriptive[0]
    for tok in descriptive[1:]:
        if len(tok) >= len(best):
            best = tok
    return best[:_MAX_BADGE_SLUG_LEN]


def compute_address_badge(
    platform: Platform,
    address_id: str,
    building_or_society: str | None = None,
    label: str = "",
    *,
    hash_len: int = 2,
) -> str:
    """Compute a deterministic Option C short badge for a saved delivery address.

    Uses ``hashlib.blake2s`` over ``"{platform.value}:{address_id}"`` encoded in
    lowercase Crockford Base32 (excluding ``i``, ``l``, ``o``, ``u``). Extracts a
    descriptive slug from ``building_or_society`` (falling back to ``label`` if
    non-generic) and formats ``"<slug>-<hash>"``; falls back to
    ``"<sw|zm>-<4-char-hash>"`` when no descriptive token is available.

    Args:
        platform: Platform owning the saved address.
        address_id: Native platform address identifier (or deterministic placeholder).
        building_or_society: Optional extracted building or society name.
        label: User-assigned address label.
        hash_len: Number of Crockford Base32 hash characters to append (2 or 4).

    Returns:
        Deterministic lowercase short badge string.
    """
    digest = hashlib.blake2s(
        f"{platform.value}:{address_id}".encode(),
        digest_size=4,
    ).digest()
    val = int.from_bytes(digest, "big")
    encoded = "".join(_CROCKFORD_ALPHABET[(val >> (27 - 5 * i)) & 0x1F] for i in range(6))

    slug = _extract_badge_slug(building_or_society) or _extract_badge_slug(label)
    if slug:
        return f"{slug}-{encoded[:hash_len]}"

    prefix = "sw" if platform is Platform.SWIGGY else "zm"
    return f"{prefix}-{encoded[: max(4, hash_len)]}"


class DeliveryLocation(BaseModel):
    """Saved delivery address retrieved from a platform's MCP server.

    Attributes:
        platform: Platform owning this saved address.
        address_id: Platform-specific native address identifier (or deterministic
            placeholder when ``has_native_id`` is ``False``).
        label: User-assigned address label (e.g. ``"Home"``, ``"Work"``).
        formatted_address: Full human-readable street address.
        building_or_society: Concise building, apartment, society, or tech-park name
            deterministically extracted from ``formatted_address``.
        display_name: Human-readable disambiguated identifier (``"<label> — <building>"``
            when ``building_or_society`` is present and distinct from ``label``, else ``label``).
        badge: Deterministic short badge (``<slug>-<2-char-hash>`` or ``<sw|zm>-<4-char-hash>``).
        has_native_id: ``True`` when the platform payload supplied a native address ID.
        is_default: Whether this is the user's default delivery address.
    """

    platform: Platform
    address_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    formatted_address: str = ""
    building_or_society: str | None = None
    display_name: str = ""
    badge: str = ""
    has_native_id: bool = True
    is_default: bool = False

    @model_validator(mode="after")
    def _populate_display_name_and_badge(self) -> DeliveryLocation:
        """Populate canonical ``display_name`` and deterministic ``badge``.

        Returns:
            The validated ``DeliveryLocation`` instance.
        """
        lbl = self.label.strip()
        building = (self.building_or_society or "").strip() or None
        self.building_or_society = building

        if self.display_name.strip():
            self.display_name = self.display_name.strip()
        elif building and building.lower() != lbl.lower() and building.lower() not in lbl.lower():
            self.display_name = f"{lbl} — {building}"
        else:
            self.display_name = lbl

        if self.badge.strip():
            self.badge = self.badge.strip()
        else:
            self.badge = compute_address_badge(
                self.platform,
                self.address_id,
                self.building_or_society,
                lbl,
            )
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
