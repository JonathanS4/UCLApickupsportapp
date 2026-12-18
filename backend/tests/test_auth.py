# Tests for sign up, log in, log out, and protected actions
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import sessionRow, userRow
from helpers import email_for, last_code, register


# Signs up and verifies the email in one go, like a real person finishing signup. Returns the verify response.
def signup(client, username="jonathan", password="password123"):
    return register(client, username, password)


# Just the signup step, with no code entered yet
def start_signup(client, username="jonathan", email=None, password="password123"):
    return client.post("/auth/signup", json={"username": username, "email": email or email_for(username), "password": password})


def login(client, username="jonathan", password="password123"):
    return client.post("/auth/login", json={"username": username, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- signing up ----------

def test_signup_gives_a_token(client):
    r = signup(client)
    assert r.status_code == 200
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


# ---------- UCLA emails ----------

def test_signup_emails_a_code_and_gives_no_token(client):
    r = start_signup(client)
    assert r.status_code == 201
    assert "token" not in r.json()
    assert r.json()["needsverification"] is True
    assert len(client.codes) == 1
    to, code = client.codes[0]
    assert to == "jonathan@g.ucla.edu"
    assert len(code) == 6 and code.isdigit()


def test_only_ucla_emails_allowed(client):
    for bad in ["jonathan@gmail.com", "jonathan@ucla.edu.evil.com", "jonathan@fakeucla.edu", "jonathan@ucla", "jonathan", "@ucla.edu"]:
        assert start_signup(client, email=bad).status_code == 422, bad
    assert client.codes == []


def test_ucla_emails_ignore_capitals_and_spaces(client):
    assert start_signup(client, email="  Jonathan@UCLA.EDU ").status_code == 201
    assert client.codes[0][0] == "jonathan@ucla.edu"


def test_cant_log_in_before_verifying(client):
    start_signup(client)
    r = login(client)
    assert r.status_code == 403
    assert r.json()["detail"]["email"] == "jonathan@g.ucla.edu"


def test_wrong_password_still_looks_the_same_before_verifying(client):
    start_signup(client)
    assert login(client, password="wrongpassword").status_code == 401


def test_right_code_logs_you_in(client):
    start_signup(client)
    r = client.post("/auth/verify", json={"email": "jonathan@g.ucla.edu", "code": last_code(client, "jonathan@g.ucla.edu")})
    assert r.status_code == 200
    assert client.get("/auth/me", headers=bearer(r.json()["token"])).json()["username"] == "jonathan"
    assert login(client).status_code == 200


def test_wrong_code_rejected(client):
    start_signup(client)
    right = last_code(client, "jonathan@g.ucla.edu")
    wrong = "000000" if right != "000000" else "111111"
    assert client.post("/auth/verify", json={"email": "jonathan@g.ucla.edu", "code": wrong}).status_code == 400
    assert login(client).status_code == 403


def test_code_dies_after_five_wrong_guesses(client):
    start_signup(client)
    right = last_code(client, "jonathan@g.ucla.edu")
    wrong = "000000" if right != "000000" else "111111"
    for _ in range(5):
        client.post("/auth/verify", json={"email": "jonathan@g.ucla.edu", "code": wrong})
    assert client.post("/auth/verify", json={"email": "jonathan@g.ucla.edu", "code": right}).status_code == 400


def test_code_expires(client, session_maker):
    start_signup(client)
    db = session_maker()
    db.scalar(select(userRow)).codeexpires = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()
    r = client.post("/auth/verify", json={"email": "jonathan@g.ucla.edu", "code": last_code(client, "jonathan@g.ucla.edu")})
    assert r.status_code == 400


def test_code_only_works_once(client):
    start_signup(client)
    body = {"email": "jonathan@g.ucla.edu", "code": last_code(client, "jonathan@g.ucla.edu")}
    assert client.post("/auth/verify", json=body).status_code == 200
    assert client.post("/auth/verify", json=body).status_code == 400


def test_code_is_not_stored_in_plain_text(client, session_maker):
    start_signup(client)
    db = session_maker()
    assert last_code(client, "jonathan@g.ucla.edu") not in db.scalar(select(userRow)).codehash
    db.close()


def test_one_account_per_email(client):
    signup(client, "jonathan")
    r = start_signup(client, "someoneelse", email="jonathan@g.ucla.edu")
    assert r.status_code == 409


def test_plus_tags_dont_make_new_accounts(client):
    signup(client, "jonathan")
    assert start_signup(client, "second", email="jonathan+2@g.ucla.edu").status_code == 409


def test_unfinished_signup_doesnt_block_the_username(client):
    start_signup(client, "jonathan", email="first@g.ucla.edu")
    assert start_signup(client, "jonathan", email="second@g.ucla.edu").status_code == 201
    # the abandoned one is gone and the new one works
    assert client.post("/auth/verify", json={"email": "first@g.ucla.edu", "code": last_code(client, "first@g.ucla.edu")}).status_code == 400
    assert client.post("/auth/verify", json={"email": "second@g.ucla.edu", "code": last_code(client, "second@g.ucla.edu")}).status_code == 200


def test_cant_spam_an_inbox_through_signup(client, session_maker):
    start_signup(client)
    r = start_signup(client)
    assert r.status_code == 429
    assert len(client.codes) == 1
    db = session_maker()
    db.scalar(select(userRow)).codesentat = datetime.now(timezone.utc) - timedelta(minutes=2)
    db.commit()
    db.close()
    assert start_signup(client).status_code == 201


def test_resend_sends_a_new_code_and_kills_the_old_one(client, session_maker):
    start_signup(client)
    old = last_code(client, "jonathan@g.ucla.edu")
    db = session_maker()
    db.scalar(select(userRow)).codesentat = datetime.now(timezone.utc) - timedelta(minutes=2)
    db.commit()
    db.close()
    assert client.post("/auth/resend", json={"email": "jonathan@g.ucla.edu"}).status_code == 204
    new = last_code(client, "jonathan@g.ucla.edu")
    assert len(client.codes) == 2
    if new != old:
        assert client.post("/auth/verify", json={"email": "jonathan@g.ucla.edu", "code": old}).status_code == 400
    assert client.post("/auth/verify", json={"email": "jonathan@g.ucla.edu", "code": new}).status_code == 200


def test_resend_is_rate_limited(client):
    start_signup(client)
    client.post("/auth/resend", json={"email": "jonathan@g.ucla.edu"})
    assert len(client.codes) == 1


def test_resend_doesnt_reveal_who_has_an_account(client):
    signup(client, "jonathan")
    for email in ["jonathan@g.ucla.edu", "nobody@g.ucla.edu"]:
        assert client.post("/auth/resend", json={"email": email}).status_code == 204
    assert len(client.codes) == 1  # only the original signup


def test_old_accounts_without_an_email_can_still_log_in(client, session_maker):
    from app.auth import hashpassword
    db = session_maker()
    db.add(userRow(username="oldtimer", usernamekey="oldtimer", passwordhash=hashpassword("password123")))
    db.commit()
    db.close()
    assert login(client, "oldtimer").status_code == 200


def test_failed_email_send_gives_503(client, monkeypatch):
    def boom(to, code):
        raise OSError("smtp down")
    monkeypatch.setattr("app.auth.sendverification", boom)
    assert start_signup(client).status_code == 503
