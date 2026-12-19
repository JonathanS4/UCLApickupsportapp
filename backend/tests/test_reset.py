# Tests for "forgot my password": emailing a code and choosing a new password with it

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import userRow
from helpers import email_for, last_code, register

EMAIL = "jonathan@g.ucla.edu"


def login(client, username="jonathan", password="password123"):
    return client.post("/auth/login", json={"username": username, "password": password})


def forgot(client, email=EMAIL):
    return client.post("/auth/forgot", json={"email": email})


def reset(client, code, password="newpassword456", email=EMAIL):
    return client.post("/auth/reset", json={"email": email, "code": code, "password": password})


def wrong_code(client):
    right = last_code(client, EMAIL)
    return "000000" if right != "000000" else "111111"


def backdate_code_email(session_maker):
    db = session_maker()
    db.scalar(select(userRow)).codesentat = datetime.now(timezone.utc) - timedelta(minutes=2)
    db.commit()
    db.close()


# ---------- asking for the code ----------

def test_forgot_emails_a_code(client):
    register(client, "jonathan")
    client.codes.clear()
    assert forgot(client).status_code == 204
    assert [to for to, _ in client.codes] == [EMAIL]
    assert len(client.codes[0][1]) == 6


def test_forgot_looks_the_same_for_unknown_emails(client):
    register(client, "jonathan")
    client.codes.clear()
    assert forgot(client, "nobody@g.ucla.edu").status_code == 204
    assert client.codes == []


def test_forgot_does_nothing_for_unverified_accounts(client):
    client.post("/auth/signup", json={"username": "jonathan", "email": EMAIL, "password": "password123"})
    client.codes.clear()
    assert forgot(client).status_code == 204
    assert client.codes == []


def test_forgot_only_takes_ucla_emails(client):
    assert forgot(client, "jonathan@gmail.com").status_code == 422


def test_forgot_cant_be_used_to_spam_an_inbox(client):
    register(client, "jonathan")
    client.codes.clear()
    forgot(client)
    forgot(client)
    assert len(client.codes) == 1


def test_a_failed_email_looks_like_a_success(client, monkeypatch):
    register(client, "jonathan")

    def boom(to, code):
        raise OSError("smtp down")

    monkeypatch.setattr("app.auth.sendresetcode", boom)
    assert forgot(client).status_code == 204


def test_code_is_not_stored_in_plain_text(client, session_maker):
    register(client, "jonathan")
    forgot(client)
    db = session_maker()
    assert last_code(client, EMAIL) not in db.scalar(select(userRow)).codehash
    db.close()


# ---------- choosing a new password ----------

def test_right_code_changes_the_password(client):
    register(client, "jonathan")
    forgot(client)
    r = reset(client, last_code(client, EMAIL))
    assert r.status_code == 200
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()["username"] == "jonathan"
    assert login(client, password="password123").status_code == 401
    assert login(client, password="newpassword456").status_code == 200


def test_resetting_logs_out_every_other_device(client):
    old = register(client, "jonathan").json()["token"]
    forgot(client)
    reset(client, last_code(client, EMAIL))
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401


def test_wrong_code_changes_nothing(client):
    register(client, "jonathan")
    forgot(client)
    assert reset(client, wrong_code(client)).status_code == 400
    assert login(client).status_code == 200


def test_code_dies_after_five_wrong_guesses(client):
    register(client, "jonathan")
    forgot(client)
    right, wrong = last_code(client, EMAIL), wrong_code(client)
    for _ in range(5):
        reset(client, wrong)
    assert reset(client, right).status_code == 400


def test_code_expires(client, session_maker):
    register(client, "jonathan")
    forgot(client)
    db = session_maker()
    db.scalar(select(userRow)).codeexpires = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()
    assert reset(client, last_code(client, EMAIL)).status_code == 400


def test_code_only_works_once(client):
    register(client, "jonathan")
    forgot(client)
    code = last_code(client, EMAIL)
    assert reset(client, code).status_code == 200
    assert reset(client, code, password="anotherpass789").status_code == 400
    assert login(client, password="newpassword456").status_code == 200


def test_new_password_must_be_long_enough_and_doesnt_use_up_the_code(client):
    register(client, "jonathan")
    forgot(client)
    code = last_code(client, EMAIL)
    assert reset(client, code, password="short").status_code == 422
    assert reset(client, code).status_code == 200


def test_new_password_is_stored_hashed(client, session_maker):
    register(client, "jonathan")
    forgot(client)
    reset(client, last_code(client, EMAIL), password="newpassword456")
    db = session_maker()
    assert "newpassword456" not in db.scalar(select(userRow)).passwordhash
    db.close()


def test_unknown_email_cant_reset(client):
    assert reset(client, "123456", email="nobody@g.ucla.edu").status_code == 400


def test_unfinished_signup_code_cant_set_a_password(client):
    client.post("/auth/signup", json={"username": "jonathan", "email": EMAIL, "password": "password123"})
    r = reset(client, last_code(client, EMAIL))
    assert r.status_code == 400
    assert login(client).status_code == 403  # still unverified


def test_reset_code_cant_be_used_to_verify_an_email(client):
    register(client, "jonathan")
    forgot(client)
    r = client.post("/auth/verify", json={"email": EMAIL, "code": last_code(client, EMAIL)})
    assert r.status_code == 400


def test_a_new_code_replaces_the_old_one(client, session_maker):
    register(client, "jonathan")
    forgot(client)
    first = last_code(client, EMAIL)
    backdate_code_email(session_maker)
    forgot(client)
    second = last_code(client, EMAIL)
    if first != second:
        assert reset(client, first).status_code == 400
    assert reset(client, second).status_code == 200


# ---------- locked-out users ----------

def test_resetting_lifts_a_login_lockout(client):
    register(client, "jonathan")
    for _ in range(10):
        login(client, password="wrongpassword")
    assert login(client, password="password123").status_code == 429
    forgot(client)
    assert reset(client, last_code(client, EMAIL)).status_code == 200
    assert login(client, password="newpassword456").status_code == 200


def test_signing_up_and_resetting_right_away_works(client):
    register(client, "jonathan")
    client.codes.clear()
    assert forgot(client).status_code == 204
    assert len(client.codes) == 1
