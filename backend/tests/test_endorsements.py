# Tests for post-game endorsements and player cards (real stats instead of made-up ones)
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.models import gameRow, playerRow
from helpers import register

pacific = ZoneInfo("America/Los_Angeles")


# ---------- helpers ----------

# Log in as `name` (signing up the first time) and return the header that proves who you are
def auth(client, name):
    if not hasattr(client, "tokens"):
        client.tokens = {}
    if name not in client.tokens:
        r = register(client, name)
        assert r.status_code == 200, r.text
        client.tokens[name] = r.json()["token"]
    return {"Authorization": f"Bearer {client.tokens[name]}"}


# Put a game straight into the database (the API won't create games in the past).
# hours_ago=3 means it started 3 hours ago, so a 90-minute game has already ended.
def put_game(session_maker, players, host=None, hours_ago=3, sports="basketball"):
    db = session_maker()
    row = gameRow(id=uuid4(), sports=sports, location="wooden" if sports == "basketball" else "drake",
                  starttime=datetime.now(timezone.utc) - timedelta(hours=hours_ago),
                  maxplayers=10, skilllevel="all", host=host or players[0], duration=90)
    for name in players:
        row.players.append(playerRow(playername=name))
    db.add(row)
    db.commit()
    gameid = str(row.id)
    db.close()
    return gameid


# Send an endorsement as `giver`
def endorse(client, gameid, giver, player, label="Great Sportsmanship"):
    return client.post(f"/games/{gameid}/endorsements", json={"player": player, "label": label},
                       headers=auth(client, giver))


# ---------- sending endorsements ----------

# After a game, a player can endorse a teammate
def test_endorse_teammate(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    r = endorse(client, gameid, "jonathan", "alan")
    assert r.status_code == 201
    data = r.json()
    assert (data["giver"], data["player"], data["label"]) == ("jonathan", "alan", "Great Sportsmanship")
    assert data["locationname"] == "John Wooden Center"


# You can't endorse anyone until the game is over
def test_cant_endorse_before_game_ends(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"], hours_ago=-24)  # tomorrow
    assert endorse(client, gameid, "jonathan", "alan").status_code == 400


# A game that's still being played doesn't count as over
def test_cant_endorse_during_game(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"], hours_ago=0.5)
    assert endorse(client, gameid, "jonathan", "alan").status_code == 400


# Only people who played can send endorsements
def test_outsider_cant_endorse(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    assert endorse(client, gameid, "bob", "alan").status_code == 403


# You can only endorse people who were actually in the game
def test_cant_endorse_someone_who_didnt_play(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    r = endorse(client, gameid, "jonathan", "bob")
    assert r.status_code == 400
    assert "bob" in r.json()["detail"]


# No endorsing yourself
def test_cant_endorse_yourself(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    assert endorse(client, gameid, "jonathan", "jonathan").status_code == 400


# The same endorsement can't be sent twice
def test_no_duplicates(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    endorse(client, gameid, "jonathan", "alan")
    assert endorse(client, gameid, "jonathan", "alan").status_code == 409


# One person can get both kinds from you
def test_both_labels_to_same_person(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    assert endorse(client, gameid, "jonathan", "alan", "Great Sportsmanship").status_code == 201
    assert endorse(client, gameid, "jonathan", "alan", "Match MVP").status_code == 201


# Everyone gets one MVP vote per game
def test_one_mvp_vote_per_game(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan", "bob"])
    assert endorse(client, gameid, "jonathan", "alan", "Match MVP").status_code == 201
    r = endorse(client, gameid, "jonathan", "bob", "Match MVP")
    assert r.status_code == 409
    assert "alan" in r.json()["detail"]


# ...but sportsmanship can go to as many teammates as you want
def test_sportsmanship_to_several_people(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan", "bob"])
    assert endorse(client, gameid, "jonathan", "alan").status_code == 201
    assert endorse(client, gameid, "jonathan", "bob").status_code == 201


# Only the two real labels are allowed
def test_made_up_label_rejected(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    assert endorse(client, gameid, "jonathan", "alan", "Best Hair").status_code == 422


# Sending needs a login
def test_endorsing_requires_login(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    r = client.post(f"/games/{gameid}/endorsements", json={"player": "alan", "label": "Match MVP"})
    assert r.status_code == 401


# ---------- reading endorsements ----------

# A player's page shows what they received and what they sent, newest first
def test_received_and_sent_lists(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan", "bob"])
    endorse(client, gameid, "jonathan", "alan", "Match MVP")
    endorse(client, gameid, "bob", "alan")
    endorse(client, gameid, "alan", "jonathan")
    data = client.get("/players/alan/endorsements").json()
    assert [(e["giver"], e["label"]) for e in data["received"]] == [("bob", "Great Sportsmanship"), ("jonathan", "Match MVP")]
    assert [(e["player"], e["label"]) for e in data["sent"]] == [("jonathan", "Great Sportsmanship")]


# Cancelling (deleting) a game removes its endorsements too
def test_deleting_game_removes_endorsements(client, session_maker):
    gameid = put_game(session_maker, ["jonathan", "alan"])
    endorse(client, gameid, "alan", "jonathan")
    assert client.delete(f"/games/{gameid}", headers=auth(client, "jonathan")).status_code == 204
    assert client.get("/players/jonathan/endorsements").json()["received"] == []


# ---------- player cards ----------

# A brand-new player has an empty card (no made-up numbers)
def test_new_player_card(client):
    auth(client, "jonathan")
    card = client.get("/players/jonathan/profile").json()
    assert card["gamesplayed"] == 0 and card["gameshosted"] == 0
    assert card["mvps"] == 0 and card["sportsmanship"] == 0
    assert card["position"] is None and card["classyear"] is None


# Finished games, hosting, sports and endorsements all show up on the card
def test_card_counts_real_stats(client, session_maker):
    auth(client, "jonathan")
    auth(client, "alan")
    one = put_game(session_maker, ["jonathan", "alan"], host="jonathan")
    two = put_game(session_maker, ["alan", "jonathan"], host="alan", sports="soccer")
    put_game(session_maker, ["jonathan"], hours_ago=-24)  # tomorrow: doesn't count yet
    endorse(client, one, "alan", "jonathan", "Match MVP")
    endorse(client, two, "alan", "jonathan", "Great Sportsmanship")
    card = client.get("/players/jonathan/profile").json()
    assert card["gamesplayed"] == 2
    assert card["gameshosted"] == 1
    assert card["sportsplayed"] == {"basketball": 1, "soccer": 1}
    assert card["mvps"] == 1
    assert card["sportsmanship"] == 1


# Looking someone up ignores capitals
def test_card_lookup_ignores_capitals(client):
    auth(client, "Maya Chen")
    assert client.get("/players/maya chen/profile").json()["username"] == "Maya Chen"


# Unknown players give a 404
def test_unknown_player_card(client):
    assert client.get("/players/nobody/profile").status_code == 404


# You can set your own position and class year
def test_edit_my_card(client):
    r = client.patch("/players/me/profile", json={"position": "pg", "classyear": 2029}, headers=auth(client, "jonathan"))
    assert r.status_code == 200
    assert (r.json()["position"], r.json()["classyear"]) == ("PG", 2029)
    assert client.get("/players/jonathan/profile").json()["position"] == "PG"


# Sending an empty position clears it; leaving a field out keeps it
def test_clear_position_keep_year(client):
    headers = auth(client, "jonathan")
    client.patch("/players/me/profile", json={"position": "C", "classyear": 2028}, headers=headers)
    r = client.patch("/players/me/profile", json={"position": ""}, headers=headers)
    assert (r.json()["position"], r.json()["classyear"]) == (None, 2028)


# Made-up positions and silly class years are rejected
def test_bad_card_values(client):
    headers = auth(client, "jonathan")
    assert client.patch("/players/me/profile", json={"position": "QB"}, headers=headers).status_code == 422
    assert client.patch("/players/me/profile", json={"classyear": 1999}, headers=headers).status_code == 422


# Editing your card needs a login
def test_edit_card_requires_login(client):
    assert client.patch("/players/me/profile", json={"position": "PG"}).status_code == 401


# Usernames ignore capitals, so looking someone up by name should too
def test_endorsement_lookup_ignores_capitals(client, session_maker):
    auth(client, "Alan")  # everyone who plays has an account
    gameid = put_game(session_maker, ["Jonathan", "Alan"])
    assert endorse(client, gameid, "Jonathan", "Alan").status_code == 201
    for name in ["Alan", "alan", "ALAN"]:
        data = client.get(f"/players/{name}/endorsements").json()
        assert [e["giver"] for e in data["received"]] == ["Jonathan"], name
    for name in ["Jonathan", "jonathan"]:
        assert len(client.get(f"/players/{name}/endorsements").json()["sent"]) == 1, name
