"""Loopback OAuth callback HTTP server and manual redirect URL paste parser."""

from __future__ import annotations

import asyncio
import html
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

CALLBACK_HOST = "127.0.0.1"
CALLBACK_PATH = "/callback"


class OAuthCallbackError(RuntimeError):
    """Raised when an OAuth callback contains an error or invalid parameters."""


@dataclass(frozen=True, slots=True)
class CallbackResult:
    """Parsed OAuth 2.1 authorization callback parameters.

    Attributes:
        code: Authorization code issued by the authorization server.
        state: Optional CSRF state parameter echoed back by the server.
        iss: Optional issuer identifier (RFC 9207) if included in the callback.
    """

    code: str
    state: str | None = None
    iss: str | None = None


def parse_redirect_url(redirect_url: str) -> CallbackResult:
    """Parse ``code``, ``state``, and ``iss`` from a pasted OAuth redirect URL.

    Args:
        redirect_url: Full redirect URL copied from the browser address bar.

    Returns:
        Parsed ``CallbackResult`` containing the authorization code and optional state/issuer.

    Raises:
        OAuthCallbackError: If the URL contains an OAuth error or is missing ``code``.
    """
    cleaned = redirect_url.strip()
    if not cleaned:
        msg = "Redirect URL cannot be empty."
        raise OAuthCallbackError(msg)

    parsed = urlparse(cleaned)
    params = parse_qs(parsed.query, keep_blank_values=False)

    if "error" in params:
        err = params["error"][0]
        desc = params.get("error_description", [""])[0]
        detail = f"{err}: {desc}" if desc else err
        msg = f"Authorization server returned an error: {detail}"
        raise OAuthCallbackError(msg)

    codes = params.get("code")
    if not codes or not codes[0].strip():
        msg = "Redirect URL does not contain an authorization 'code' query parameter."
        raise OAuthCallbackError(msg)

    state_vals = params.get("state")
    iss_vals = params.get("iss")
    return CallbackResult(
        code=codes[0].strip(),
        state=state_vals[0].strip() if state_vals and state_vals[0].strip() else None,
        iss=iss_vals[0].strip() if iss_vals and iss_vals[0].strip() else None,
    )


def find_free_loopback_port() -> int:
    """Allocate an available ephemeral TCP port on ``127.0.0.1``.

    Returns:
        An available local TCP port number.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((CALLBACK_HOST, 0))
        return int(sock.getsockname()[1])


class LoopbackCallbackServer:
    """Minimal asyncio HTTP server listening on ``127.0.0.1`` for an OAuth callback."""

    def __init__(self, port: int | None = None, path: str = CALLBACK_PATH) -> None:
        """Initialize the loopback callback server.

        Args:
            port: Optional fixed loopback port; if ``None``, picks an ephemeral free port.
            path: Callback URL path to accept (default ``/callback``).
        """
        self._port = port if port is not None else find_free_loopback_port()
        self._path = path
        self._server: asyncio.Server | None = None
        self._future: asyncio.Future[CallbackResult] | None = None

    @property
    def port(self) -> int:
        """Return the bound loopback port.

        Returns:
            TCP port number on ``127.0.0.1``.
        """
        return self._port

    @property
    def redirect_uri(self) -> str:
        """Return the full loopback redirect URI.

        Returns:
            Formatted ``http://127.0.0.1:<port>/callback`` URI.
        """
        return f"http://{CALLBACK_HOST}:{self._port}{self._path}"

    async def start(self) -> None:
        """Start listening for the OAuth callback on ``127.0.0.1``."""
        loop = asyncio.get_running_loop()
        self._future = loop.create_future()
        self._server = await asyncio.start_server(
            self._handle_client,
            host=CALLBACK_HOST,
            port=self._port,
        )
        if self._server.sockets:
            self._port = int(self._server.sockets[0].getsockname()[1])

    async def wait_for_callback(self, timeout: float = 300.0) -> CallbackResult:
        """Wait until the OAuth callback request arrives or times out.

        Args:
            timeout: Maximum seconds to wait for the browser redirect.

        Returns:
            Parsed ``CallbackResult``.

        Raises:
            OAuthCallbackError: If the server was not started, timed out, or received an OAuth error.
        """
        if self._future is None:
            msg = "LoopbackCallbackServer must be started before waiting for a callback."
            raise OAuthCallbackError(msg)
        try:
            return await asyncio.wait_for(self._future, timeout=timeout)
        except TimeoutError as exc:
            msg = f"Timed out waiting for OAuth callback on {self.redirect_uri}."
            raise OAuthCallbackError(msg) from exc

    async def stop(self) -> None:
        """Close the loopback listener cleanly."""
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def __aenter__(self) -> LoopbackCallbackServer:
        """Enter async context and start the loopback server.

        Returns:
            The started ``LoopbackCallbackServer`` instance.
        """
        await self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Exit async context and stop the loopback server."""
        await self.stop()

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Handle a single HTTP request on the loopback callback socket.

        Args:
            reader: Async TCP stream reader.
            writer: Async TCP stream writer.
        """
        try:
            request_line_bytes = await asyncio.wait_for(reader.readline(), timeout=10.0)
            if not request_line_bytes:
                return
            request_line = request_line_bytes.decode("utf-8", errors="replace").strip()
            parts = request_line.split(" ")
            if len(parts) < 2:
                await self._send_response(writer, 400, "Bad Request")
                return

            target = parts[1]
            parsed = urlparse(target)
            if parsed.path != self._path:
                await self._send_response(writer, 404, "Not Found")
                return

            try:
                result = parse_redirect_url(f"http://{CALLBACK_HOST}:{self._port}{target}")
            except OAuthCallbackError as exc:
                if self._future is not None and not self._future.done():
                    self._future.set_exception(exc)
                await self._send_response(
                    writer,
                    400,
                    f"Authentication failed: {html.escape(str(exc))}",
                )
                return

            if self._future is not None and not self._future.done():
                self._future.set_result(result)

            await self._send_response(
                writer,
                200,
                "Authentication complete! You can close this tab and return to your terminal.",
            )
        finally:
            writer.close()
            await writer.wait_closed()

    @staticmethod
    async def _send_response(
        writer: asyncio.StreamWriter,
        status_code: int,
        message: str,
    ) -> None:
        """Write a minimal HTML HTTP/1.1 response.

        Args:
            writer: Async TCP stream writer.
            status_code: HTTP status code (e.g. 200, 400, 404).
            message: Plain message rendered in the response HTML body.
        """
        reason = {200: "OK", 400: "Bad Request", 404: "Not Found"}.get(status_code, "Error")
        body = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>bhookh OAuth</title></head>"
            f"<body style='font-family:sans-serif;padding:2rem;'><h2>bhookh</h2>"
            f"<p>{message}</p></body></html>"
        ).encode()
        headers = (
            f"HTTP/1.1 {status_code} {reason}\r\n"
            "Content-Type: text/html; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii")
        writer.write(headers + body)
        await writer.drain()


async def prompt_manual_callback(
    prompt_fn: Callable[[str], str] = input,
) -> CallbackResult:
    """Prompt the user to paste the final OAuth redirect URL from their browser.

    Args:
        prompt_fn: Blocking input function (injectable for testing).

    Returns:
        Parsed ``CallbackResult`` extracted from the pasted redirect URL.
    """
    pasted = await asyncio.to_thread(
        prompt_fn,
        "Paste the full redirect URL from your browser address bar: ",
    )
    return parse_redirect_url(pasted)
