"""Unit tests for FileTokenStorage (0600 permissions, atomic writes, round-trip)."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl

from bhookh.auth.models import Platform
from bhookh.auth.storage import FileTokenStorage


@pytest.mark.asyncio
async def test_token_storage_round_trip_and_permissions(tmp_path: Path) -> None:
    tokens_path = tmp_path / "bhookh_cfg" / "tokens.json"
    swiggy_store = FileTokenStorage(
        platform=Platform.SWIGGY,
        server_url="https://mcp.swiggy.com/food",
        tokens_path=tokens_path,
        redirect_uri_used="http://127.0.0.1:8765/callback",
    )
    zomato_store = FileTokenStorage(
        platform=Platform.ZOMATO,
        server_url="https://mcp-server.zomato.com/mcp",
        tokens_path=tokens_path,
    )

    assert await swiggy_store.get_tokens() is None
    assert await swiggy_store.get_client_info() is None

    token = OAuthToken(
        access_token="secret-swiggy-access",
        token_type="Bearer",
        expires_in=3600,
        refresh_token="secret-swiggy-refresh",
        scope="mcp:tools",
    )
    client_info = OAuthClientInformationFull(
        client_id="swiggy-client-123",
        redirect_uris=[AnyUrl("http://127.0.0.1:8765/callback")],
    )

    await swiggy_store.set_tokens(token)
    await swiggy_store.set_client_info(client_info)

    assert tokens_path.exists()
    dir_mode = stat.S_IMODE(tokens_path.parent.stat().st_mode)
    file_mode = stat.S_IMODE(tokens_path.stat().st_mode)
    assert dir_mode == 0o700
    assert file_mode == 0o600

    loaded_tokens = await swiggy_store.get_tokens()
    loaded_client = await swiggy_store.get_client_info()
    assert loaded_tokens is not None
    assert loaded_tokens.access_token == "secret-swiggy-access"
    assert loaded_tokens.refresh_token == "secret-swiggy-refresh"
    assert loaded_client is not None
    assert loaded_client.client_id == "swiggy-client-123"

    # Zomato remains isolated in the same JSON file
    zomato_token = OAuthToken(access_token="secret-zomato-access", token_type="Bearer")
    await zomato_store.set_tokens(zomato_token)
    assert (await swiggy_store.get_tokens()) is not None
    assert (await zomato_store.get_tokens()) is not None

    # Clearing Swiggy preserves Zomato
    assert await swiggy_store.clear() is True
    assert await swiggy_store.clear() is False
    assert await swiggy_store.get_tokens() is None
    z_loaded = await zomato_store.get_tokens()
    assert z_loaded is not None
    assert z_loaded.access_token == "secret-zomato-access"

    # __repr__ never leaks tokens
    assert "secret-swiggy-access" not in repr(swiggy_store)
    assert "secret-zomato-access" not in repr(zomato_store)


def test_token_storage_requires_tokens_path() -> None:
    import inspect

    with pytest.raises(TypeError):
        inspect.signature(FileTokenStorage).bind(
            platform=Platform.SWIGGY,
            server_url="https://mcp.swiggy.com/food",
        )
