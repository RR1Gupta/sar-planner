import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest  # noqa: E402

from app import create_app, ratelimit  # noqa: E402
from app.routes import SAMPLE  # noqa: E402


@pytest.fixture
def client(tmp_path):
    ratelimit.reset()
    app = create_app({"DB_PATH": str(tmp_path / "t.db"), "TESTING": True, "RATE_LIMIT_PER_MIN": 0})
    return app.test_client()


@pytest.fixture
def sample():
    return dict(SAMPLE)
