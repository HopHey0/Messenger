from types import SimpleNamespace

import pytest

from libs.messenger_common.repositories import MemoryRepository
from libs.messenger_common.settings import Settings
from libs.messenger_common.web import new_id
from services.files.app.services import file_path, owned, store


@pytest.mark.integration
def test_file_round_trip(tmp_path):
    settings = Settings(file_directory=str(tmp_path / "uploads"), file_async_threshold=1024)
    ctx = SimpleNamespace(settings=settings, repo=MemoryRepository())
    user = new_id()
    data = bytes(range(256))
    record, operation = store(ctx, user, ("sample.bin", data, "application/octet-stream"))

    assert operation is None
    with ctx.repo.transaction() as tx:
        saved = owned(tx, user, record["id"], settings)
    assert saved["size_bytes"] == len(data)
    assert saved["status"] == "ready"
    path = file_path(settings, saved["id"])
    assert path == tmp_path / "uploads" / record["id"]
    assert path.read_bytes() == data
