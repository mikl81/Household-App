"""Test setup: SQLite via aiosqlite so tests run without Docker.

The architecture calls for pytest against a real PostgreSQL container for the
RLS and tenancy suite; point HH_DATABASE_URL at one to run these there too.
"""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("HH_DATABASE_URL", f"sqlite+aiosqlite:///{_tmp}/test.db")
os.environ["HH_ENV"] = "test"
os.environ["HH_UPLOAD_DIR"] = f"{_tmp}/uploads"

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.core.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.modules import load  # noqa: E402
from app.worker.dispatcher import dispatch_outbox, handle_event  # noqa: E402

load("models")


@pytest.fixture(autouse=True)
async def fresh_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


class FakeRedis:
    """Stands in for ArqRedis: runs enqueued handler jobs immediately."""

    def __init__(self):
        self.published = []
        self._jobs = set()

    async def enqueue_job(self, name, *args, _job_id=None):
        if _job_id in self._jobs:
            return
        self._jobs.add(_job_id)
        assert name == "handle_event"
        await handle_event({}, *args)

    async def publish(self, channel, data):
        self.published.append((channel, data))


@pytest.fixture
def drain():
    """Run the outbox dispatcher until empty, executing every durable handler."""
    redis = FakeRedis()

    async def run():
        while await dispatch_outbox({"redis": redis}):
            pass
        return redis

    return run


class Api:
    """Signed-in client that sends the CSRF header automatically."""

    def __init__(self, client: httpx.AsyncClient, csrf: str, user: dict):
        self.client, self.csrf, self.user = client, csrf, user

    async def request(self, method, url, **kw):
        headers = kw.pop("headers", {})
        if method not in ("GET", "HEAD"):
            headers["X-CSRF-Token"] = self.csrf
        return await self.client.request(method, url, headers=headers, **kw)

    async def get(self, url, **kw):
        return await self.request("GET", url, **kw)

    async def post(self, url, **kw):
        return await self.request("POST", url, **kw)

    async def delete(self, url, **kw):
        return await self.request("DELETE", url, **kw)


@pytest.fixture
async def make_user():
    clients = []

    async def make(email="alex@example.com", name="Alex") -> Api:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        r = await client.post(
            "/api/auth/register", json={"email": email, "display_name": name, "password": "correct horse 1"}
        )
        assert r.status_code == 201, r.text
        body = r.json()
        return Api(client, body["csrf_token"], body["user"])

    yield make
    for c in clients:
        await c.aclose()


@pytest.fixture
async def owner(make_user):
    api = await make_user()
    r = await api.post("/api/households", json={"name": "Home"})
    assert r.status_code == 201, r.text
    api.hid = r.json()["id"]
    return api
