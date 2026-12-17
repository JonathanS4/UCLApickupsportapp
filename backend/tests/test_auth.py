# Tests for sign up, log in, log out, and protected actions
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import sessionRow, userRow


def signup(client, username="jonathan", password="password123"):
    return client.post("/auth/signup", json={"username": username, "password": password})


def login(client, username="jonathan", password="password123"):
    return client.post("/auth/login", json={"username": username, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- signing up ----------

def test_signup_gives_a_token(client):
    r = signup(client)
    assert r.status_code == 201
    assert r.json()["username"] == "jonathan"
    assert len(r.json()["token"]) > 20


def test_username_taken_ignores_capitals(client):
    signup(client, "Jonathan")
    assert signup(client, "jonathan").status_code == 409


def test_username_spaces_trimmed(client):
    assert signup(client, "  Maya Chen  ").json()["username"] == "Maya Chen"


def test_username_too_short(client):
    assert signup(client, "jo").status_code == 422


def test_username_too_long(client):
    assert signup(client, "a" * 31).status_code == 422


def test_username_bad_characters(client):
    assert signup(client, "jon<script>").status_code == 422


def test_password_too_short(client):
    assert signup(client, password="short").status_code == 422


def test_password_not_stored_as_plain_text(client, session_maker):
    signup(client, password="password123")
    db = session_maker()
    user = db.scalar(select(userRow))
    assert "password123" not in user.passwordhash
    db.close()


# ---------- logging in ----------

def test_login_works(client):
    signup(client)
    r = login(client)
    assert r.status_code == 200
    assert client.get("/auth/me", headers=bearer(r.json()["token"])).json()["username"] == "jonathan"


def test_login_ignores_capitals(client):
    signup(client, "Jonathan")
    r = login(client, "JONATHAN")
    assert r.status_code == 200
    assert r.json()["username"] == "Jonathan"  # keeps how they typed it at signup


def test_wrong_password(client):
    signup(client)
    r = login(client, password="wrongpassword")
    assert r.status_code == 401


def test_unknown_user_gets_same_message_as_wrong_password(client):
    signup(client)
    wrong_password = login(client, password="wrongpassword").json()
    unknown_user = login(client, username="nobody").json()
    assert wrong_password == unknown_user


# ---------- who am I / logging out ----------

def test_me_needs_a_token(client):
    assert client.get("/auth/me").status_code == 401


def test_me_rejects_fake_token(client):
    assert client.get("/auth/me", headers=bearer("made-up")).status_code == 401


def test_logout_ends_the_session(client):
    token = signup(client).json()["token"]
    assert client.post("/auth/logout", headers=bearer(token)).status_code == 204
    assert client.get("/auth/me", headers=bearer(token)).status_code == 401


def test_logout_only_ends_that_device(client):
    phone = signup(client).json()["token"]
    laptop = login(client).json()["token"]
    client.post("/auth/logout", headers=bearer(phone))
    assert client.get("/auth/me", headers=bearer(laptop)).status_code == 200


def test_old_sessions_expire(client, session_maker):
    token = signup(client).json()["token"]
    db = session_maker()
    session = db.scalar(select(sessionRow))
    session.createdat = datetime.now(timezone.utc) - timedelta(days=31)
    db.commit()
    db.close()
    assert client.get("/auth/me", headers=bearer(token)).status_code == 401


# ---------- your name comes from your login ----------

def test_host_is_the_logged_in_user(client):
    token = signup(client, "Maya Chen").json()["token"]
    start = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=2, minute=0, second=0, microsecond=0)
    body = {"sports": "basketball", "location": "wooden", "starttime": start.isoformat(), "maxplayers": 10,
            "host": "someone else"}  # ignored: the server uses your login
    r = client.post("/games", json=body, headers=bearer(token))
    assert r.status_code == 201
    assert r.json()["host"] == "Maya Chen"
    assert r.json()["players"] == ["Maya Chen"]


def test_chatting_requires_login(client):
    token = signup(client).json()["token"]
    start = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=2, minute=0, second=0, microsecond=0)
    body = {"sports": "basketball", "location": "wooden", "starttime": start.isoformat(), "maxplayers": 10}
    gameid = client.post("/games", json=body, headers=bearer(token)).json()["id"]
    assert client.post(f"/games/{gameid}/messages", json={"text": "hi"}).status_code == 401
