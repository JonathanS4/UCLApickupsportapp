# Tests for games: creating, joining, leaving, hosting, listing, end times and team chat.
# Run from the backend folder with:  pytest
#
# Each test gets its own empty database (see conftest.py), and the helpers below
# sign up fake players (jonathan, alan, bob...) so the tests can act as them.

from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.models import gameRow, playerRow
from helpers import register

pacific = ZoneInfo("America/Los_Angeles")


# ---------- helpers ----------

# A start time that's always valid: tomorrow at 6:00 PM Pacific (future, on a 15-minute mark)
def tomorrow_at_6pm():
    t = datetime.now(pacific) + timedelta(days=1)
    t = t.replace(hour=18, minute=0, second=0, microsecond=0)
    return t.isoformat()


# Log in as `name` (signing up the first time) and return the header that proves who you are
def auth(client, name):
    if not hasattr(client, "tokens"):
        client.tokens = {}
    if name not in client.tokens:
        r = register(client, name)
        assert r.status_code == 200, r.text
        client.tokens[name] = r.json()["token"]
    return {"Authorization": f"Bearer {client.tokens[name]}"}


# Create a game as `host` (jonathan by default). Pass changes like sports="soccer" to override the defaults
def make_game(client, host="jonathan", **changes):
    body = {
        "sports": "basketball",
        "location": "wooden",
        "starttime": tomorrow_at_6pm(),
        "maxplayers": 10,
    }
    body.update(changes)
    return client.post("/games", json=body, headers=auth(client, host))


# Join a game as `name`
def join(client, gameid, name):
    return client.post(f"/games/{gameid}/join", headers=auth(client, name))


# Leave a game as `name`
def leave(client, gameid, name):
    return client.delete(f"/games/{gameid}/join", headers=auth(client, name))


# ---------- creating games ----------

# A normal game gets created, the host is the logged-in user, and they're automatically the first player
def test_create_game_works(client):
    r = make_game(client)
    assert r.status_code == 201
    data = r.json()
    assert data["host"] == "jonathan"
    assert data["players"] == ["jonathan"]
    assert data["spotsremaining"] == 9
    assert data["status"] == "open"


# Extra spaces and capitals in the location ("  Drake ") are cleaned up to the id ("drake")
def test_location_is_cleaned_up(client):
    r = make_game(client, sports="soccer", location="  Drake ", maxplayers=22)
    assert r.status_code == 201
    assert r.json()["location"] == "drake"


# A location that isn't on the list gets rejected
def test_unknown_location_rejected(client):
    r = make_game(client, location="asdf")
    assert r.status_code == 422


# You can't host soccer at a basketball-only place (Wooden)
def test_wrong_sport_for_location_rejected(client):
    r = make_game(client, sports="soccer", location="wooden")
    assert r.status_code == 422


# Start times like 6:07 are rejected; only :00, :15, :30 and :45 are allowed
def test_start_time_must_be_on_15_minute_mark(client):
    t = datetime.now(pacific) + timedelta(days=1)
    t = t.replace(hour=18, minute=7, second=0, microsecond=0)
    r = make_game(client, starttime=t.isoformat())
    assert r.status_code == 422


# You can't create a game that starts in the past
def test_start_time_must_be_in_future(client):
    t = datetime.now(pacific) - timedelta(days=1)
    t = t.replace(hour=18, minute=0, second=0, microsecond=0)
    r = make_game(client, starttime=t.isoformat())
    assert r.status_code == 422


# Basketball allows at most 10 players, so 11 is rejected
def test_too_many_players_rejected(client):
    r = make_game(client, maxplayers=11)  # basketball max is 10
    assert r.status_code == 422


# Creating a game without being logged in gives a 401
def test_creating_game_requires_login(client):
    body = {"sports": "basketball", "location": "wooden", "starttime": tomorrow_at_6pm(), "maxplayers": 10}
    r = client.post("/games", json=body)
    assert r.status_code == 401


# ---------- joining and leaving ----------

# Another player can join, and shows up in the players list
def test_join_game(client):
    gameid = make_game(client).json()["id"]
    r = join(client, gameid, "alan")
    assert r.status_code == 200
    assert sorted(r.json()["players"]) == ["alan", "jonathan"]


# Joining the same game twice is rejected
def test_cant_join_twice(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    r = join(client, gameid, "alan")
    assert r.status_code == 400


# Joining without being logged in gives a 401
def test_joining_requires_login(client):
    gameid = make_game(client).json()["id"]
    r = client.post(f"/games/{gameid}/join")
    assert r.status_code == 401


# Once a game is full, the next person who tries to join gets a 409
def test_full_game_rejects_join(client):
    gameid = make_game(client, maxplayers=2).json()["id"]  # host takes 1 spot
    join(client, gameid, "alan")
    r = join(client, gameid, "bob")
    assert r.status_code == 409


# A player can leave, and they're removed from the players list
def test_leave_game(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    r = leave(client, gameid, "alan")
    assert r.status_code == 200
    assert r.json()["players"] == ["jonathan"]


# You can't leave a game you never joined
def test_cant_leave_if_not_in_game(client):
    gameid = make_game(client).json()["id"]
    r = leave(client, gameid, "bob")
    assert r.status_code == 400


# The host can't leave their own game (they should cancel it instead)
def test_host_cant_leave(client):
    gameid = make_game(client).json()["id"]
    r = leave(client, gameid, "jonathan")
    assert r.status_code == 400


# ---------- host-only actions (cancel and edit) ----------

# Create a game as jonathan and return (game id, jonathan's login header)
def host_game(client, **changes):
    data = make_game(client, **changes).json()
    return data["id"], auth(client, "jonathan")


# A different logged-in player (alan) can't cancel jonathan's game
def test_only_host_can_cancel(client):
    gameid, _ = host_game(client)
    r = client.delete(f"/games/{gameid}", headers=auth(client, "alan"))
    assert r.status_code == 403


# Typing the host's name without logging in doesn't work, and the game is still there afterward
def test_knowing_host_name_is_not_enough(client):
    gameid, _ = host_game(client)
    r = client.delete(f"/games/{gameid}", params={"playername": "jonathan"})  # not logged in
    assert r.status_code == 401
    assert client.get(f"/games/{gameid}").status_code == 200


# A made-up login token is rejected
def test_fake_token_rejected(client):
    gameid, _ = host_game(client)
    r = client.delete(f"/games/{gameid}", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401


# Being the host of your OWN game doesn't let you cancel someone else's
def test_host_of_another_game_cant_cancel_mine(client):
    gameid, _ = host_game(client)
    make_game(client, host="bob")  # bob hosts his own game
    assert client.delete(f"/games/{gameid}", headers=auth(client, "bob")).status_code == 403


# Login tokens never leak into game data that anyone can see
def test_tokens_never_listed(client):
    gameid, _ = host_game(client)
    one = client.get(f"/games/{gameid}").json()
    listed = client.get("/games").json()[0]
    for data in (one, listed):
        assert "token" not in str(data)


# The host can cancel their game, and afterward it's gone (404)
def test_host_can_cancel(client):
    gameid, auth = host_game(client)
    r = client.delete(f"/games/{gameid}", headers=auth)
    assert r.status_code == 204
    assert client.get(f"/games/{gameid}").status_code == 404


# A non-host can't edit the game
def test_only_host_can_edit(client):
    gameid, _ = host_game(client)
    r = client.patch(f"/games/{gameid}", headers=auth(client, "alan"), json={"maxplayers": 8})
    assert r.status_code == 403


# The host can change the game (here: max players from 10 to 8)
def test_host_can_edit(client):
    gameid, auth = host_game(client)
    r = client.patch(f"/games/{gameid}", headers=auth, json={"maxplayers": 8})
    assert r.status_code == 200
    assert r.json()["maxplayers"] == 8


# The host can't set max players below how many people already joined
def test_cant_lower_max_below_current_players(client):
    gameid, auth = host_game(client, maxplayers=3)
    join(client, gameid, "alan")
    join(client, gameid, "bob")  # now 3 players
    r = client.patch(f"/games/{gameid}", headers=auth, json={"maxplayers": 2})
    assert r.status_code == 409


# Edits follow the same rules as creating, e.g. you can't move a basketball game to Drake
def test_edit_runs_same_checks_as_create(client):
    gameid, auth = host_game(client)
    r = client.patch(f"/games/{gameid}", headers=auth, json={"location": "drake"})
    assert r.status_code == 422  # Drake has no basketball


# ---------- listing and filtering games ----------

# Filtering by location ignores capitals and extra spaces (" Wooden " finds wooden)
def test_filter_by_location_any_casing(client):
    make_game(client)
    r = client.get("/games", params={"location": " Wooden "})
    assert len(r.json()) == 1


# Filtering by sport only returns games of that sport
def test_filter_by_sport(client):
    make_game(client)
    make_game(client, sports="soccer", location="drake", maxplayers=22)
    r = client.get("/games", params={"sports": "soccer"})
    games = r.json()
    assert len(games) == 1
    assert games[0]["sports"] == "soccer"


# Old games are hidden from the list unless you ask with include_past=true
def test_past_games_hidden_unless_asked(client, session_maker):
    # The API won't let us create a past game, so put one straight into the database
    db = session_maker()
    old = gameRow(
        id=uuid4(), sports="basketball", location="wooden",
        starttime=datetime.now(timezone.utc) - timedelta(days=1),
        maxplayers=10, skilllevel="all", host="jonathan",
    )
    old.players.append(playerRow(playername="jonathan"))
    db.add(old)
    db.commit()
    db.close()

    assert client.get("/games").json() == []
    assert len(client.get("/games", params={"include_past": True}).json()) == 1


# You can't join a game once it has started
def test_cant_join_game_that_started(client, session_maker):
    db = session_maker()
    old = gameRow(
        id=uuid4(), sports="basketball", location="wooden",
        starttime=datetime.now(timezone.utc) - timedelta(hours=1),
        maxplayers=10, skilllevel="all", host="jonathan",
    )
    db.add(old)
    db.commit()
    gameid = str(old.id)
    db.close()

    r = join(client, gameid, "alan")
    assert r.status_code == 400


# Asking for a game id that doesn't exist gives a 404
def test_missing_game_is_404(client):
    r = client.get(f"/games/{uuid4()}")
    assert r.status_code == 404


# /players/{name}/games only shows the games that player is in
def test_player_games_list(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    make_game(client, host="bob")
    r = client.get("/players/alan/games")
    assert len(r.json()) == 1


# ---------- game end times ----------

# Put a game straight into the database that started `started_minutes_ago` minutes ago (the API won't create past games)
def put_game_in_db(session_maker, started_minutes_ago, duration=90):
    # The API won't let us create a game in the past, so put one straight into the database
    db = session_maker()
    row = gameRow(
        id=uuid4(), sports="basketball", location="wooden",
        starttime=datetime.now(timezone.utc) - timedelta(minutes=started_minutes_ago),
        maxplayers=10, skilllevel="all", host="jonathan", duration=duration,
    )
    row.players.append(playerRow(playername="jonathan"))
    db.add(row)
    db.commit()
    gameid = str(row.id)
    db.close()
    return gameid


# Games last 90 minutes unless you say otherwise, and endtime = starttime + 90 minutes
def test_default_duration_is_90(client):
    data = make_game(client).json()
    assert data["duration"] == 90
    start = datetime.fromisoformat(data["starttime"])
    end = datetime.fromisoformat(data["endtime"])
    assert end - start == timedelta(minutes=90)


# You can pick your own duration, like 120 minutes
def test_custom_duration(client):
    r = make_game(client, duration=120)
    assert r.status_code == 201
    assert r.json()["duration"] == 120


# Durations have to be in 15-minute steps, so 50 minutes is rejected
def test_duration_must_be_15_minute_steps(client):
    assert make_game(client, duration=50).status_code == 422


# Games can be at most 240 minutes (4 hours)
def test_duration_too_long_rejected(client):
    assert make_game(client, duration=300).status_code == 422  # max is 240


# A game that's happening right now still shows in the list, with status "in progress"
def test_game_in_progress_still_listed(client, session_maker):
    put_game_in_db(session_maker, started_minutes_ago=30)  # 90-min game, 30 min in
    games = client.get("/games").json()
    assert len(games) == 1
    assert games[0]["status"] == "in progress"


# A game that's over is hidden from the list, but shows with status "ended" if you ask for past games
def test_ended_game_hidden(client, session_maker):
    put_game_in_db(session_maker, started_minutes_ago=120)  # 90-min game, ended 30 min ago
    assert client.get("/games").json() == []
    games = client.get("/games", params={"include_past": True}).json()
    assert games[0]["status"] == "ended"


# The host can change how long the game lasts
def test_host_can_change_duration(client):
    gameid, auth = host_game(client)
    r = client.patch(f"/games/{gameid}", headers=auth, json={"duration": 60})
    assert r.status_code == 200
    assert r.json()["duration"] == 60


# Games include the full place name ("John Wooden Center"), not just the id
def test_location_name_included(client):
    data = make_game(client).json()
    assert data["locationname"] == "John Wooden Center"


# Filtering by skill level also includes "all" games, since anyone can join those
def test_filter_by_skill_level(client):
    make_game(client, skilllevel="beginner")
    make_game(client, skilllevel="advanced")
    make_game(client)  # skill level "all"
    games = client.get("/games", params={"skilllevel": "Beginner"}).json()
    levels = sorted(g["skilllevel"] for g in games)
    assert levels == ["all", "beginner"]


# Usernames ignore capitals, so looking someone up by name should too
def test_my_games_lookup_ignores_capitals(client):
    gameid = make_game(client, host="Alan").json()["id"]
    for name in ["Alan", "alan", "ALAN", " alan "]:
        assert [g["id"] for g in client.get(f"/players/{name}/games").json()] == [gameid], name


# A player's game list hides ended games unless include_past=true
def test_my_games_hides_ended_games(client, session_maker):
    put_game_in_db(session_maker, started_minutes_ago=120)  # ended
    make_game(client)  # tomorrow
    assert len(client.get("/players/jonathan/games").json()) == 1
    r = client.get("/players/jonathan/games", params={"include_past": True})
    assert len(r.json()) == 2


# ---------- team chat ----------

# Post a chat message to a game as `author`
def send(client, gameid, author, text):
    return client.post(f"/games/{gameid}/messages", json={"text": text}, headers=auth(client, author))


# A brand-new game has no chat messages
def test_chat_starts_empty(client):
    gameid = make_game(client).json()["id"]
    assert client.get(f"/games/{gameid}/messages", headers=auth(client, "jonathan")).json() == []


# Players can post messages, they come back oldest first, and extra spaces are trimmed
def test_send_and_read_messages(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    assert send(client, gameid, "jonathan", "bringing a ball").status_code == 201
    assert send(client, gameid, "alan", "  see you there ").status_code == 201
    msgs = client.get(f"/games/{gameid}/messages", headers=auth(client, "alan")).json()
    assert [(m["author"], m["text"]) for m in msgs] == [
        ("jonathan", "bringing a ball"),
        ("alan", "see you there"),  # extra spaces trimmed
    ]


# Chat is private to the players: you have to be logged in and in the game to read it
def test_only_players_can_read_the_chat(client):
    gameid = make_game(client).json()["id"]
    send(client, gameid, "jonathan", "meet at the north entrance")
    assert client.get(f"/games/{gameid}/messages").status_code == 401
    outsider = client.get(f"/games/{gameid}/messages", headers=auth(client, "bob"))
    assert outsider.status_code == 403
    assert "north entrance" not in outsider.text
    join(client, gameid, "bob")
    assert len(client.get(f"/games/{gameid}/messages", headers=auth(client, "bob")).json()) == 1


# Leaving the game takes the chat away again
def test_leaving_a_game_closes_its_chat(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "bob")
    leave(client, gameid, "bob")
    assert client.get(f"/games/{gameid}/messages", headers=auth(client, "bob")).status_code == 403


# Someone who isn't in the game can't post in its chat
def test_only_players_can_chat(client):
    gameid = make_game(client).json()["id"]
    assert send(client, gameid, "bob", "hi").status_code == 403


# A message that's only spaces is rejected
def test_blank_message_rejected(client):
    gameid = make_game(client).json()["id"]
    assert send(client, gameid, "jonathan", "   ").status_code == 400


# Messages can be at most 500 characters
def test_message_too_long_rejected(client):
    gameid = make_game(client).json()["id"]
    assert send(client, gameid, "jonathan", "a" * 501).status_code == 422


# Asking for the chat of a game that doesn't exist gives a 404
def test_chat_for_missing_game_is_404(client):
    assert client.get(f"/games/{uuid4()}/messages", headers=auth(client, "jonathan")).status_code == 404


# When the host cancels a game, its chat is deleted too
def test_cancelling_game_deletes_its_chat(client):
    gameid, headers = host_game(client)
    send(client, gameid, "jonathan", "hi")
    assert client.delete(f"/games/{gameid}", headers=headers).status_code == 204
    assert client.get(f"/games/{gameid}/messages", headers=headers).status_code == 404

# ---------- editing a game (the "Edit game" button) ----------

# The host can move a game to another place and time and change the skill level, all at once
def test_host_can_move_game(client):
    gameid = make_game(client).json()["id"]
    later = (datetime.now(pacific) + timedelta(days=2)).replace(hour=17, minute=30, second=0, microsecond=0)
    r = client.patch(f"/games/{gameid}", headers=auth(client, "jonathan"),
                     json={"location": "sunset", "starttime": later.isoformat(), "skilllevel": "beginner"})
    assert r.status_code == 200
    data = r.json()
    assert data["location"] == "sunset"
    assert datetime.fromisoformat(data["starttime"]) == later
    assert data["skilllevel"] == "beginner"


# Editing keeps everyone who already joined, plus what they said they'd bring
def test_edit_keeps_players_and_equipment(client):
    gameid = make_game(client).json()["id"]
    join(client, gameid, "alan")
    client.post(f"/games/{gameid}/equipment/ball", headers=auth(client, "alan"))
    r = client.patch(f"/games/{gameid}", headers=auth(client, "jonathan"), json={"duration": 120})
    assert r.json()["players"] == ["jonathan", "alan"]
    assert {i["id"]: i["claimedby"] for i in r.json()["equipment"]}["ball"] == "alan"


# Edits follow the same time rules: no start times in the past
def test_cant_move_game_into_the_past(client):
    gameid = make_game(client).json()["id"]
    yesterday = (datetime.now(pacific) - timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)
    r = client.patch(f"/games/{gameid}", headers=auth(client, "jonathan"), json={"starttime": yesterday.isoformat()})
    assert r.status_code == 422


# Once a game has started it can't be edited anymore
def test_cant_edit_game_that_started(client, session_maker):
    gameid = put_game_in_db(session_maker, started_minutes_ago=30)
    r = client.patch(f"/games/{gameid}", headers=auth(client, "jonathan"), json={"skilllevel": "advanced"})
    assert r.status_code == 422


# The sport can't be changed by editing (there's no "sports" field to edit)
def test_edit_ignores_sport(client):
    gameid = make_game(client).json()["id"]
    r = client.patch(f"/games/{gameid}", headers=auth(client, "jonathan"), json={"sports": "soccer"})
    assert r.status_code == 200
    assert r.json()["sports"] == "basketball"
