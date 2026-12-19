# Tests for game formats (3v3, 5v5, 7v7, 11v11) and equipment claims ("I'll bring the ball")
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.models import gameRow, playerRow
from helpers import register

pacific = ZoneInfo("America/Los_Angeles")


# ---------- helpers ----------

# A start time that's always valid: tomorrow at 6:00 PM Pacific
def tomorrow_at_6pm():
    t = datetime.now(pacific) + timedelta(days=1)
    return t.replace(hour=18, minute=0, second=0, microsecond=0).isoformat()


# Log in as `name` (signing up the first time) and return the header that proves who you are
def auth(client, name):
    if not hasattr(client, "tokens"):
        client.tokens = {}
    if name not in client.tokens:
        r = register(client, name)
        assert r.status_code == 200, r.text
        client.tokens[name] = r.json()["token"]
    return {"Authorization": f"Bearer {client.tokens[name]}"}


# Create a game as `host`; pass changes like format="3v3" to override the defaults
def make_game(client, host="jonathan", **changes):
    body = {"sports": "basketball", "location": "wooden", "starttime": tomorrow_at_6pm(), "maxplayers": 10}
    body.update(changes)
    return client.post("/games", json=body, headers=auth(client, host))


def join(client, gameid, name):
    return client.post(f"/games/{gameid}/join", headers=auth(client, name))


# Claim or release a piece of equipment as `name`
def claim(client, gameid, item, name):
    return client.post(f"/games/{gameid}/equipment/{item}", headers=auth(client, name))


def release(client, gameid, item, name):
    return client.delete(f"/games/{gameid}/equipment/{item}", headers=auth(client, name))


# Who has each item, e.g. {"ball": "jonathan", "pinnies": None}
def holders(game):
    return {item["id"]: item["claimedby"] for item in game["equipment"]}


# ---------- formats ----------

# The host's chosen format is saved and sent back
def test_format_is_saved(client):
    r = make_game(client, format="3v3", maxplayers=6)
    assert r.status_code == 201
    assert r.json()["format"] == "3v3"


# No format picked: the server makes the same guess the app does (10 basketball players = 5v5)
def test_format_guessed_when_missing(client):
    assert make_game(client, maxplayers=10).json()["format"] == "5v5"
    assert make_game(client, maxplayers=6).json()["format"] == "3v3"


# Capitals and spaces in the format are cleaned up
def test_format_cleaned_up(client):
    assert make_game(client, format=" 5V5 ").json()["format"] == "5v5"


# A soccer format on a basketball game is rejected
def test_format_must_match_sport(client):
    assert make_game(client, format="7v7").status_code == 422


# 3v3 only fits 6 players, so asking for 10 is rejected
def test_format_limits_players(client):
    assert make_game(client, format="3v3", maxplayers=10).status_code == 422


# A made-up format is rejected
def test_unknown_format(client):
    assert make_game(client, format="4v4", maxplayers=8).status_code == 422


# The host can switch the format later
def test_host_can_change_format(client):
    gameid = make_game(client, format="5v5").json()["id"]
    r = client.patch(f"/games/{gameid}", headers=auth(client, "jonathan"), json={"format": "3v3", "maxplayers": 6})
    assert r.status_code == 200
    assert r.json()["format"] == "3v3"


# Games saved before formats existed still get a sensible format
def test_old_games_get_a_format(client, session_maker):
    db = session_maker()
    row = gameRow(id=uuid4(), sports="soccer", location="drake",
                  starttime=datetime.now(timezone.utc) + timedelta(days=1),
                  maxplayers=22, skilllevel="all", host="jonathan", duration=90)  # no format
    db.add(row)
    db.commit()
    gameid = str(row.id)
    db.close()
    assert client.get(f"/games/{gameid}").json()["format"] == "11v11"


# ---------- equipment list ----------

# Basketball games need a ball and pinnies; nobody has claimed them yet
def test_basketball_equipment_list(client):
    game = make_game(client).json()
    assert [(i["id"], i["label"]) for i in game["equipment"]] == [("ball", "Basketball"), ("pinnies", "Pinnies")]
    assert holders(game) == {"ball": None, "pinnies": None}


# Soccer games also need cones
def test_soccer_equipment_list(client):
    game = make_game(client, sports="soccer", location="drake", maxplayers=14).json()
    assert [i["id"] for i in game["equipment"]] == ["ball", "pinnies", "cones"]


# ---------- claiming ----------

# A player claims the ball, and everyone sees who's bringing it
def test_claim_item(client):
    gameid = make_game(client).json()["id"]
    r = claim(client, gameid, "ball", "jonathan")
    assert r.status_code == 200
    assert holders(r.json())["ball"] == "jonathan"
    assert holders(client.get(f"/games/{gameid}").json())["ball"] == "jonathan"


# Claiming something you already have is fine (nothing changes)
def test_claiming_twice_is_ok(client):
    gameid = make_game(client).json()["id"]
    claim(client, gameid, "ball", "jonathan")
    assert claim(client, gameid, "ball", "jonathan").status_code == 200


# You can't take an item someone else already claimed
def test_cant_take_someone_elses_item(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    claim(client, gameid, "ball", "jonathan")
    r = claim(client, gameid, "ball", "alan")
    assert r.status_code == 409
    assert "jonathan" in r.json()["detail"]


# Two different players can bring two different things
def test_different_people_different_items(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    claim(client, gameid, "ball", "jonathan")
    r = claim(client, gameid, "pinnies", "alan")
    assert holders(r.json()) == {"ball": "jonathan", "pinnies": "alan"}


# Only players in the game can claim things
def test_must_be_in_game_to_claim(client):
    gameid = make_game(client).json()["id"]
    assert claim(client, gameid, "ball", "bob").status_code == 403


# Claiming needs a login
def test_claim_requires_login(client):
    gameid = make_game(client).json()["id"]
    assert client.post(f"/games/{gameid}/equipment/ball").status_code == 401


# Basketball games have no cones, so you can't claim them
def test_unknown_item(client):
    gameid = make_game(client).json()["id"]
    assert claim(client, gameid, "cones", "jonathan").status_code == 404


# You can't claim things for a game that's already over
def test_cant_claim_after_game_ends(client, session_maker):
    db = session_maker()
    row = gameRow(id=uuid4(), sports="basketball", location="wooden",
                  starttime=datetime.now(timezone.utc) - timedelta(hours=3),
                  maxplayers=10, skilllevel="all", host="jonathan", duration=90)
    row.players.append(playerRow(playername="jonathan"))
    db.add(row)
    db.commit()
    gameid = str(row.id)
    db.close()
    assert claim(client, gameid, "ball", "jonathan").status_code == 400


# ---------- releasing ----------

# You can change your mind, and the item is free again
def test_release_item(client):
    gameid = make_game(client).json()["id"]
    claim(client, gameid, "ball", "jonathan")
    r = release(client, gameid, "ball", "jonathan")
    assert r.status_code == 200
    assert holders(r.json())["ball"] is None


# You can't un-claim something someone else is bringing
def test_cant_release_someone_elses_item(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    claim(client, gameid, "ball", "jonathan")
    assert release(client, gameid, "ball", "alan").status_code == 403
    assert holders(client.get(f"/games/{gameid}").json())["ball"] == "jonathan"


# Leaving the game frees up whatever you said you'd bring
def test_leaving_releases_your_items(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    claim(client, gameid, "ball", "alan")
    claim(client, gameid, "pinnies", "jonathan")
    r = client.delete(f"/games/{gameid}/join", headers=auth(client, "alan"))
    assert holders(r.json()) == {"ball": None, "pinnies": "jonathan"}


# Cancelling a game deletes its equipment claims along with it
def test_cancelling_game_removes_claims(client, session_maker):
    gameid = make_game(client).json()["id"]
    claim(client, gameid, "ball", "jonathan")
    assert client.delete(f"/games/{gameid}", headers=auth(client, "jonathan")).status_code == 204
    from sqlalchemy import select
    from app.models import equipmentRow
    db = session_maker()
    assert db.scalars(select(equipmentRow)).all() == []
    db.close()
