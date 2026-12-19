import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.db import Base, getdb
from app.ratelimit import limiter

# Every test starts with fresh rate limit counts, otherwise one test's attempts would count against the next
@pytest.fixture(autouse=True)
def clean_limits():
    limiter.clear()
    yield
    limiter.clear()

@pytest.fixture
def session_maker():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool,)
    Base.metadata.create_all(bind=engine)
    yield sessionmaker(bind=engine)
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def client(session_maker, monkeypatch):
    def test_getdb():
        db=session_maker()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[getdb]=test_getdb
    # No real emails in tests: codes that would be emailed are collected as (address, code)
    codes=[]
    monkeypatch.setattr("app.auth.sendverification", lambda to, code: codes.append((to, code)))
    monkeypatch.setattr("app.auth.sendresetcode", lambda to, code: codes.append((to, code)))
    c=TestClient(app)
    c.codes=codes
    yield c
    app.dependency_overrides.clear()