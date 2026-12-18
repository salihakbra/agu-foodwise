import os, sys, tempfile
os.environ["FOODWISE_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    import main
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client):
    import main, forecasting, rag
    main.reset_limiter(); forecasting.reset_state(); rag.GUARDRAIL_LOG.clear()
    yield
