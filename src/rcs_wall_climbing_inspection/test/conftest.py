# pyright: basic
from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

import anyio.to_thread
import pytest

_T = TypeVar("_T")


async def _run_sync_inline(
    func: Callable[..., _T],
    *args: object,
    abandon_on_cancel: bool = False,
    cancellable: bool | None = None,
    limiter: object | None = None,
) -> _T:
    del abandon_on_cancel, cancellable, limiter
    return func(*args)


@pytest.fixture(autouse=True)
def stable_async_thread_bridge(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
):
    if request.node.get_closest_marker("asyncio") is None:
        yield
        return
    monkeypatch.setattr(anyio.to_thread, "run_sync", _run_sync_inline)
    yield
