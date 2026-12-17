"""Atomic 0600 JSON token storage implementing ``mcp.client.auth.TokenStorage``."""

from __future__ import annotations

import asyncio
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

from mcp.client.auth import TokenStorage
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from bhookh.auth.models import Platform, StoredPlatformAuth, TokenStoreFile
from bhookh.config import get_settings

DIR_MODE = 0o700
FILE_MODE = 0o600


class FileTokenStorage(TokenStorage):
    """Per-platform OAuth token storage backed by a shared 0600 JSON file.

    Tokens are never logged or printed to stdout/stderr. Writes use a sibling
    temporary file with ``0o600`` permissions followed by an atomic ``os.replace``.
    """

    _file_locks: ClassVar[dict[Path, asyncio.Lock]] = {}

    def __init__(
        self,
        platform: Platform,
        server_url: str,
        tokens_path: Path | None = None,
        redirect_uri_used: str | None = None,
    ) -> None:
        """Initialize token storage for a single platform.

        Args:
            platform: Target platform scoped by this storage adapter.
            server_url: MCP server URL associated with the platform.
            tokens_path: Optional override path for ``tokens.json``.
            redirect_uri_used: Optional redirect URI recorded during login.
        """
        self._platform = platform
        self._server_url = server_url
        self._tokens_path = (tokens_path or get_settings().tokens_path).expanduser().resolve()
        self._redirect_uri_used = redirect_uri_used

    @property
    def tokens_path(self) -> Path:
        """Return the resolved path to the underlying token store file.

        Returns:
            Resolved ``Path`` to ``tokens.json``.
        """
        return self._tokens_path

    def _get_lock(self) -> asyncio.Lock:
        """Return an asyncio lock keyed by the token store file path.

        Returns:
            An ``asyncio.Lock`` serializing concurrent reads/writes to the same file.
        """
        lock = self._file_locks.get(self._tokens_path)
        if lock is None:
            lock = asyncio.Lock()
            self._file_locks[self._tokens_path] = lock
        return lock

    def _read_store_sync(self) -> TokenStoreFile:
        """Read and validate the token store file synchronously.

        Returns:
            Parsed ``TokenStoreFile``, or an empty store if the file does not exist.
        """
        if not self._tokens_path.exists():
            return TokenStoreFile()
        raw = self._tokens_path.read_text(encoding="utf-8")
        if not raw.strip():
            return TokenStoreFile()
        return TokenStoreFile.model_validate_json(raw)

    def _write_store_sync(self, store: TokenStoreFile) -> None:
        """Atomically persist the token store file with 0700 dir and 0600 file modes.

        Args:
            store: Complete token store model to serialize.

        Raises:
            Exception: If writing or atomically replacing the token file fails.
        """
        parent = self._tokens_path.parent
        parent.mkdir(parents=True, exist_ok=True)
        parent.chmod(DIR_MODE)

        payload = store.model_dump_json(indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            prefix=".tokens.",
            suffix=".tmp",
            dir=str(parent),
        )
        tmp_path = Path(tmp_name)
        try:
            os.fchmod(fd, FILE_MODE)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            tmp_path.replace(self._tokens_path)
            self._tokens_path.chmod(FILE_MODE)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    async def get_record(self) -> StoredPlatformAuth | None:
        """Load the stored authentication record for this platform.

        Returns:
            The ``StoredPlatformAuth`` record, or ``None`` if not configured.
        """
        async with self._get_lock():
            store = self._read_store_sync()
            return store.platforms.get(self._platform)

    async def get_tokens(self) -> OAuthToken | None:
        """Retrieve stored OAuth tokens for this platform.

        Returns:
            Stored ``OAuthToken`` if present, otherwise ``None``.
        """
        record = await self.get_record()
        return record.tokens if record is not None else None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        """Persist OAuth tokens for this platform atomically.

        Args:
            tokens: OAuth token payload returned by the authorization server.
        """
        async with self._get_lock():
            store = self._read_store_sync()
            existing = store.platforms.get(self._platform)
            record = StoredPlatformAuth(
                platform=self._platform,
                server_url=self._server_url,
                tokens=tokens,
                client_info=existing.client_info if existing is not None else None,
                obtained_at=datetime.now(tz=UTC),
                redirect_uri_used=(
                    self._redirect_uri_used
                    if self._redirect_uri_used is not None
                    else (existing.redirect_uri_used if existing is not None else None)
                ),
            )
            store.platforms[self._platform] = record
            self._write_store_sync(store)

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        """Retrieve stored dynamic client registration metadata for this platform.

        Returns:
            Stored ``OAuthClientInformationFull`` if present, otherwise ``None``.
        """
        record = await self.get_record()
        return record.client_info if record is not None else None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        """Persist dynamic client registration metadata for this platform atomically.

        Args:
            client_info: RFC 7591 client registration response to store.
        """
        async with self._get_lock():
            store = self._read_store_sync()
            existing = store.platforms.get(self._platform)
            record = StoredPlatformAuth(
                platform=self._platform,
                server_url=self._server_url,
                tokens=existing.tokens if existing is not None else None,
                client_info=client_info,
                obtained_at=existing.obtained_at if existing is not None else None,
                redirect_uri_used=(
                    self._redirect_uri_used
                    if self._redirect_uri_used is not None
                    else (existing.redirect_uri_used if existing is not None else None)
                ),
            )
            store.platforms[self._platform] = record
            self._write_store_sync(store)

    async def clear(self) -> bool:
        """Remove stored credentials for this platform from ``tokens.json``.

        Returns:
            ``True`` if a record existed and was removed, ``False`` otherwise.
        """
        async with self._get_lock():
            store = self._read_store_sync()
            if self._platform not in store.platforms:
                return False
            del store.platforms[self._platform]
            self._write_store_sync(store)
            return True

    def __repr__(self) -> str:
        """Return a safe representation that never exposes secret tokens.

        Returns:
            Redacted string representation of the storage adapter.
        """
        return (
            f"FileTokenStorage(platform={self._platform.value!r}, path={str(self._tokens_path)!r})"
        )
