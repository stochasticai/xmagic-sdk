"""Suite-wide fixtures.

One job today: let ``respx`` keep mocking the OpenAI SDK across its HTTP-stack
change. ``openai`` 2.x sends requests through ``httpx``, which respx patches.
``openai`` 3.x sends them through ``httpx2`` (on ``httpcore2``), which respx
cannot see, so without this every OpenAI adapter test reaches the real API.

The bridge sits at the transport layer: an ``httpx2`` transport that rebuilds
each request as an ``httpx`` request, hands it to ``httpx.HTTPTransport`` (the
method respx patches), and rebuilds the answer as an ``httpx2`` response. The
routes in the test files stay exactly as they are, and a request nobody mocked
still fails as unmocked instead of leaking out.

It is injected only into the clients the OpenAI SDK builds for itself, never
into ``httpx2`` at large: the MCP tests drive a real loopback server over
``httpx2``, with long-lived SSE streams a buffering bridge would break
(DESIGN.md §8). Bodies are buffered whole, which is fine for mocked responses
and is the one way this differs from the real stack.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import httpx
import pytest

try:
    import openai
    import openai._base_client as _openai_base_client
except ImportError:  # the [openai] extra is optional
    openai = None  # type: ignore[assignment]

_OPENAI_ON_HTTPX2 = openai is not None and int(openai.__version__.split(".")[0]) >= 3

if _OPENAI_ON_HTTPX2:
    import httpx2

    def _to_httpx(request: httpx2.Request, body: bytes) -> httpx.Request:
        return httpx.Request(
            request.method,
            str(request.url),
            headers=list(request.headers.raw),
            content=body,
            extensions=dict(request.extensions),
        )

    def _to_httpx2(
        response: httpx.Response, body: bytes, request: httpx2.Request
    ) -> httpx2.Response:
        # `body` is the raw stream, so Content-Encoding still describes it and
        # httpx2 decodes it exactly as it would off the wire.
        return httpx2.Response(
            response.status_code,
            headers=list(response.headers.raw),
            content=body,
            request=request,
        )

    class _BridgeTransport(httpx2.BaseTransport):
        def __init__(self) -> None:
            self._inner = httpx.HTTPTransport()

        def handle_request(self, request: httpx2.Request) -> httpx2.Response:
            response = self._inner.handle_request(_to_httpx(request, request.read()))
            try:
                body = b"".join(response.iter_raw())
            finally:
                response.close()
            return _to_httpx2(response, body, request)

        def close(self) -> None:
            self._inner.close()

    class _AsyncBridgeTransport(httpx2.AsyncBaseTransport):
        def __init__(self) -> None:
            self._inner = httpx.AsyncHTTPTransport()

        async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
            body_in = await request.aread()
            response = await self._inner.handle_async_request(_to_httpx(request, body_in))
            try:
                body = b"".join([chunk async for chunk in response.aiter_raw()])
            finally:
                await response.aclose()
            return _to_httpx2(response, body, request)

        async def aclose(self) -> None:
            await self._inner.aclose()

    class _BridgedSyncClient(_openai_base_client.SyncHttpxClientWrapper):
        def __init__(self, **kwargs: Any) -> None:
            kwargs.setdefault("transport", _BridgeTransport())
            super().__init__(**kwargs)

    class _BridgedAsyncClient(_openai_base_client.AsyncHttpxClientWrapper):
        def __init__(self, **kwargs: Any) -> None:
            kwargs.setdefault("transport", _AsyncBridgeTransport())
            super().__init__(**kwargs)


@pytest.fixture(autouse=True)
def _openai_through_respx(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Route OpenAI SDK 3.x traffic through httpx, where respx can mock it."""
    if _OPENAI_ON_HTTPX2:
        # raising=True (the default): if openai renames these, fail loudly here
        # rather than silently letting tests reach the network again.
        monkeypatch.setattr(_openai_base_client, "SyncHttpxClientWrapper", _BridgedSyncClient)
        monkeypatch.setattr(_openai_base_client, "AsyncHttpxClientWrapper", _BridgedAsyncClient)
    yield
