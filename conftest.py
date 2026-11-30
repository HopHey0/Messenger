from datetime import timedelta
from importlib import import_module

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from libs.messenger_common.repositories import MemoryRepository
from libs.messenger_common.settings import Settings
from libs.messenger_common.web import new_id, now
from stubs.app import app as stubs


PORTS = dict(zip("account status chats calls files stories channels notifications subscriptions".split(), range(8001, 8010)))


def pytest_addoption(parser):
    parser.addoption("--component-containers", action="store_true", help="Run HTTP cases against test Compose stack")


class RecordingPublisher:
    def __init__(self):
        self.items = []

    async def publish(self, event):
        self.items.append(event)


@pytest.fixture
def component(request, tmp_path):
    service = request.node.path.parts[-4]
    containers = request.config.getoption("--component-containers")
    if containers:
        settings = Settings()
    else:
        settings = Settings(_env_file=None, jwt_secret="test-signing-key-only-xxxxxxxxxxxx",
                            file_directory=str(tmp_path), file_async_threshold=16,
                            file_processing_seconds=.3, dev_fixed_verification_code="314159",
                            enable_internal_api=True)
    publisher = RecordingPublisher()
    repo = MemoryRepository()

    def authorize(user=None):
        token = jwt.encode({"sub": user or new_id(), "sid": new_id(), "exp": now() + timedelta(minutes=10)},
                           settings.jwt_secret, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    request.node.component_repo = repo
    request.node.component_publisher = publisher
    request.node.component_container = containers
    if containers:
        with httpx.Client(base_url=f"http://127.0.0.1:{PORTS[service]}", timeout=5, trust_env=False) as client:
            try:
                assert client.get("/health").status_code == 200
            except httpx.ConnectError:
                pytest.skip("Контейнер тестируемого сервиса недоступен")
            yield client, authorize
    else:
        app = import_module(f"services.{service}.app.main").create_app(
            settings=settings, repository=repo, publisher=publisher, http_transport=httpx.ASGITransport(app=stubs),
        )
        with TestClient(app, raise_server_exceptions=True) as client:
            yield client, authorize
