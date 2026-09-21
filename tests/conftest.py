from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from newcomex.api import create_app
from newcomex.db import Store

SAO_PAULO = timezone(timedelta(hours=-3))


@pytest.fixture
def clock():
    return lambda: datetime(2026, 9, 21, 10, 0, tzinfo=SAO_PAULO)


@pytest.fixture
def store(tmp_path, clock):
    return Store(tmp_path, clock=clock)


@pytest.fixture
def api(store):
    return TestClient(create_app(store))
