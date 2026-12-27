import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx2 as http
import pytest

from backend.live.quota import Budget, LiveError, QuotaManager
from backend.live.store import LiveStore
from backend.live.youtube import Cost, YouTubeApiClient


@pytest.fixture
def store():
    repo = LiveStore(Path(".runtime/tests") / f"{uuid4()}.sqlite")
    try:
        yield repo
    finally:
        repo.close()
        repo.path.unlink(missing_ok=True)


def test_parallel_and_persistent(store):
    manager = QuotaManager(store)

    def attempt(_):
        try:
            manager.consume("search", "manual")
            return True
        except LiveError:
            return False

    with ThreadPoolExecutor(6) as pool:
        assert sum(pool.map(attempt, range(35))) == 20
    manager.configure(Budget(manual=25, topic=20))
    snapshot = QuotaManager(store).snapshot()
    assert snapshot["left"]["manual"] == 5 and snapshot["remaining"] == 80
    manager.block("search")
    manager.consume("videos", "manual")
    assert manager.snapshot()["remaining"] == 0 and manager.snapshot()["other_left"] == 9999


@pytest.mark.parametrize("month,hour", [(7, 7), (1, 8)])
def test_pt_midnight(store, month, hour):
    now = datetime(2026, month, 15, hour - 1, 59, tzinfo=UTC)
    q = QuotaManager(store, lambda: now)
    q.consume("search", "auto", 1)
    with pytest.raises(LiveError):
        q.consume("search", "auto", 1)
    assert q.snapshot()["total"] == 1
    now = datetime(2026, month, 15, hour, tzinfo=UTC)
    assert q.snapshot()["total"] == 0


@pytest.mark.parametrize(
    "status,reason,code",
    [
        (400, "API_KEY_INVALID", "invalid"),
        (403, "SERVICE_DISABLED", "inactive"),
        (403, "API_KEY_SERVICE_BLOCKED", "restricted"),
        (403, "quotaExceeded", "quota"),
        (429, "rateLimitExceeded", "rate"),
        (503, "backendError", "network"),
    ],
)
def test_client_errors(store, status, reason, code, caplog):
    marker = uuid4().hex

    def handler(request):
        assert marker not in str(request.url)
        assert request.headers["X-Goog-Api-Key"] == marker
        return http.Response(
            status, json={"error": {"message": marker, "details": [{"reason": reason}]}}
        )

    async def run():
        api = YouTubeApiClient(QuotaManager(store), http.MockTransport(handler), 0)
        cost = Cost()
        with pytest.raises(LiveError) as exc:
            await api.call("search", {}, marker, cost=cost)
        assert exc.value.code == code and marker not in str(exc.value)
        assert cost.search == (3 if code in ("rate", "network") else 1)
        assert marker not in caplog.text
        await api.close()
        assert api.http.is_closed

    asyncio.run(run())


def test_retry_after_timeout(store):
    count = 0

    def handler(request):
        nonlocal count
        count += 1
        if count == 1:
            raise http.ReadTimeout("network")
        return http.Response(200, json={"items": [{"id": "ru"}]})

    async def run():
        api = YouTubeApiClient(QuotaManager(store), http.MockTransport(handler), 0)
        await api.test(uuid4().hex)
        assert api.quota.snapshot()["used"]["other"] == 2
        await api.close()

    asyncio.run(run())
