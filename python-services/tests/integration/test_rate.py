import os
from uuid import uuid4

import pytest

from app.config import settings
from app.core.exceptions import ApiError
from app.security.rate_limiter import limit, redis_client


@pytest.mark.integration
def test_rate_limit(monkeypatch):
    url = os.getenv("BR_TEST_REDIS_URL")
    if not url:
        pytest.skip("Set BR_TEST_REDIS_URL to isolated Redis")
    monkeypatch.setenv("REDIS_URL", url)
    monkeypatch.setenv("READ_LIMIT", "2")
    settings.cache_clear()
    redis_client.cache_clear()
    subject = str(uuid4())
    limit(subject, "read")
    limit(subject, "read")
    with pytest.raises(ApiError) as ex:
        limit(subject, "read")
    assert ex.value.status == 429
