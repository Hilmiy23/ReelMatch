from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402


@pytest.fixture(scope="session")
def app():
    application = create_app({"TESTING": True})
    if application.extensions.get("recommender") is None:
        pytest.skip("Model artifacts are missing. Run pipelines/train_model.py first.")
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture(scope="session")
def recommender(app):
    return app.extensions["recommender"]


@pytest.fixture(scope="session")
def movies(recommender):
    return recommender.movies
