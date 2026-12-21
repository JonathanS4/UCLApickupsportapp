# Tests for the limits on logging in, signing up and asking for codes

from starlette.requests import Request

from app.ratelimit import clientip
from helpers import email_for, register


def login(client, username="jonathan", password="password123", **kwargs):
    return client.post("/auth/login", json={"username": username, "password": password}, **kwargs)


# ---------- guessing passwords ----------

def test_ten_wrong_passwords_lock_that_username_for_a_while(client):
    register(client, "jonathan")
    for _ in range(10):
        assert login(client, password="wrongpassword").status_code == 401
    r = login(client, password="wrongpassword")
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0
    assert "Too many attempts" in r.json()["detail"]
    # even the right password has to wait, otherwise guessing could just continue
    assert login(client).status_code == 429


def test_other_usernames_are_not_affected(client):
    register(client, "jonathan")
    register(client, "alan")
    for _ in range(11):
        login(client, password="wrongpassword")
    assert login(client, "alan").status_code == 200


def test_guessing_at_a_username_that_doesnt_exist_is_limited_too(client):
    # otherwise the limit would give away which usernames exist
    for _ in range(10):
        assert login(client, "nobody", "wrongpassword").status_code == 401
    assert login(client, "nobody", "wrongpassword").status_code == 429


def test_capitals_dont_dodge_the_limit(client):
    register(client, "jonathan")
    for name in ["jonathan", "JONATHAN", "Jonathan", " jonathan "] * 3:
        login(client, name, "wrongpassword")
    assert login(client, "JoNaThAn").status_code == 429


def test_logging_in_successfully_doesnt_use_up_the_limit(client):
    register(client, "jonathan")
    for _ in range(25):
        assert login(client).status_code == 200


# ---------- signup and codes ----------

def test_signup_is_limited_per_address(client):
    for i in range(30):
        r = client.post("/auth/signup", json={"username": f"player{i:02d}", "email": email_for(f"player{i:02d}"), "password": "password123"})
        assert r.status_code == 201
    r = client.post("/auth/signup", json={"username": "player99", "email": email_for("player99"), "password": "password123"})
    assert r.status_code == 429


def test_asking_for_codes_is_limited_per_address(client):
    for _ in range(30):
        assert client.post("/auth/resend", json={"email": "nobody@g.ucla.edu"}).status_code == 204
    assert client.post("/auth/resend", json={"email": "nobody@g.ucla.edu"}).status_code == 429


def test_guessing_codes_is_limited_per_address(client):
    for _ in range(100):
        client.post("/auth/verify", json={"email": "nobody@g.ucla.edu", "code": "123456"})
    assert client.post("/auth/verify", json={"email": "nobody@g.ucla.edu", "code": "123456"}).status_code == 429


# ---------- who is calling ----------

def fake_request(forwarded=None, host="10.0.0.1"):
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": (host, 1234)})


def test_forwarded_header_is_ignored_by_default(monkeypatch):
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    assert clientip(fake_request("6.6.6.6")) == "10.0.0.1"


def test_behind_one_proxy_use_the_address_it_added(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    # the user can fake the first entries, but the proxy always adds the real address last
    assert clientip(fake_request("6.6.6.6, 203.0.113.9")) == "203.0.113.9"


def test_missing_or_bad_settings_fall_back_safely(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert clientip(fake_request(None)) == "10.0.0.1"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "lots")
    assert clientip(fake_request("6.6.6.6")) == "10.0.0.1"


def test_faking_the_header_cant_dodge_the_limit_by_default(client, monkeypatch):
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    for i in range(100):
        login(client, f"user{i}", "wrongpassword", headers={"X-Forwarded-For": f"9.9.9.{i}"})
    assert login(client, "someoneelse", "wrongpassword", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 429


def test_behind_a_proxy_users_get_separate_limits(client, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    for i in range(100):
        login(client, f"user{i}", "wrongpassword", headers={"X-Forwarded-For": "203.0.113.1"})
    assert login(client, "x1", "wrongpassword", headers={"X-Forwarded-For": "203.0.113.1"}).status_code == 429
    assert login(client, "x2", "wrongpassword", headers={"X-Forwarded-For": "203.0.113.2"}).status_code == 401


# ---------- limits for logged-in users ----------

from datetime import datetime, timedelta

from test_game import auth, join, make_game


def test_cant_host_more_than_five_upcoming_games(client):
    for _ in range(5):
        assert make_game(client).status_code == 201
    r = make_game(client)
    assert r.status_code == 409
    assert "already hosting 5" in r.json()["detail"]


def test_the_cap_is_per_host(client):
    for _ in range(5):
        make_game(client)
    assert make_game(client, host="alan").status_code == 201


def test_cancelling_a_game_makes_room(client):
    ids = [make_game(client).json()["id"] for _ in range(5)]
    assert client.delete(f"/games/{ids[0]}", headers=auth(client, "jonathan")).status_code == 204
    assert make_game(client).status_code == 201


def test_games_that_have_ended_dont_count(client, session_maker):
    from uuid import uuid4
    from datetime import timezone
    from app.models import gameRow, playerRow
    db = session_maker()
    for _ in range(6):
        row = gameRow(id=uuid4(), sports="basketball", location="wooden", maxplayers=10, skilllevel="all",
                      starttime=datetime.now(timezone.utc) - timedelta(hours=5), host="jonathan", duration=90)
        row.players.append(playerRow(playername="jonathan"))
        db.add(row)
    db.commit()
    db.close()
    assert make_game(client).status_code == 201


def test_creating_and_cancelling_over_and_over_is_limited(client):
    for _ in range(10):
        gameid = make_game(client).json()["id"]
        client.delete(f"/games/{gameid}", headers=auth(client, "jonathan"))
    r = make_game(client)
    assert r.status_code == 429
    assert "Retry-After" in r.headers
    assert make_game(client, host="alan").status_code == 201


def test_chat_is_limited_per_user(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    headers = auth(client, "alan")
    for i in range(20):
        assert client.post(f"/games/{gameid}/messages", json={"text": f"hi {i}"}, headers=headers).status_code == 201
    assert client.post(f"/games/{gameid}/messages", json={"text": "spam"}, headers=headers).status_code == 429
    # other players can still talk
    assert client.post(f"/games/{gameid}/messages", json={"text": "hello"}, headers=auth(client, "jonathan")).status_code == 201


def test_crowd_reports_are_limited_per_user(client):
    headers = auth(client, "jonathan")
    for i in range(20):
        r = client.post("/locations/wooden/reports", json={"crowd": ["open", "full"][i % 2]}, headers=headers)
        assert r.status_code == 201
    assert client.post("/locations/wooden/reports", json={"crowd": "open"}, headers=headers).status_code == 429
    assert client.post("/locations/wooden/reports", json={"crowd": "open"}, headers=auth(client, "alan")).status_code == 201
