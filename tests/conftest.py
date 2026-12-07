import os
import tempfile

import pytest

os.environ["ROUND_INTERVAL_SECONDS"] = "0"
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")

from arena import db


@pytest.fixture(autouse=True)
def clean_db():
    if db.engine is None:
        db.init_db()
    db.reset_db()
    yield
