# Tests for crowd reports: students saying how busy a court or field is right now
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.models import crowdreportRow
from helpers import register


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


# Report how busy a place is, as `name`
def report(client, location, crowd, name="jonathan"):
    return client.post(f"/locations/{location}/reports", json={"crowd": crowd}, headers=auth(client, name))


# One place's entry from GET /locations
def place(client, location):
    return next(loc for loc in client.get("/locations").json() if loc["id"] == location)


# Move every saved report back in time (to test that old ones stop counting)
def age_reports(session_maker, minutes):
    db = session_maker()
    for row in db.scalars(select(crowdreportRow)):
        row.reportedat = row.reportedat.replace(tzinfo=row.reportedat.tzinfo or timezone.utc) - timedelta(minutes=minutes)
    db.commit()
    db.close()


def count_reports(session_maker):
    db = session_maker()
    n = db.scalar(select(func.count()).select_from(crowdreportRow))
    db.close()
    return n


# ---------- reading ----------

# With no reports, every place says "nobody knows" instead of a made-up crowd level
def test_no_reports_means_unknown(client):
    for loc in client.get("/locations").json():
        assert loc["crowd"] is None
        assert loc["reportedby"] is None
    # the normal location info is still there
    assert place(client, "wooden")["name"] == "John Wooden Center"


# ---------- reporting ----------

# A report shows up for everyone, with who sent it and when
def test_report_crowd(client):
    r = report(client, "hitch", "full")
    assert r.status_code == 201
    assert (r.json()["crowd"], r.json()["reportedby"]) == ("full", "jonathan")
    assert place(client, "hitch")["crowd"] == "full"
    assert place(client, "wooden")["crowd"] is None  # other places aren't affected


# The newest report wins
def test_latest_report_wins(client):
    report(client, "drake", "full", "jonathan")
    report(client, "drake", "open", "alan")
    loc = place(client, "drake")
    assert (loc["crowd"], loc["reportedby"]) == ("open", "alan")


# Reports older than 2 hours stop counting
def test_old_reports_expire(client, session_maker):
    report(client, "sunset", "moderate")
    age_reports(session_maker, 121)
    assert place(client, "sunset")["crowd"] is None


# ...but a 1-hour-old report still counts
def test_recent_report_still_counts(client, session_maker):
    report(client, "sunset", "moderate")
    age_reports(session_maker, 60)
    assert place(client, "sunset")["crowd"] == "moderate"


# Changing your mind within 10 minutes updates your report instead of adding another
def test_quick_change_updates_instead_of_spamming(client, session_maker):
    report(client, "wooden", "full")
    report(client, "wooden", "moderate")
    report(client, "wooden", "open")
    assert count_reports(session_maker) == 1
    assert place(client, "wooden")["crowd"] == "open"


# After 10 minutes, a new report is a new report
def test_later_report_is_new(client, session_maker):
    report(client, "wooden", "full")
    age_reports(session_maker, 11)
    report(client, "wooden", "open")
    assert count_reports(session_maker) == 2


# Different people reporting always count separately
def test_different_people_separate_reports(client, session_maker):
    report(client, "wooden", "full", "jonathan")
    report(client, "wooden", "full", "alan")
    assert count_reports(session_maker) == 2


# Location ids ignore capitals and spaces
def test_location_id_cleaned_up(client):
    assert report(client, " Wooden ", "open").status_code == 201
    assert place(client, "wooden")["crowd"] == "open"


# Unknown places give a 404
def test_unknown_location(client):
    assert report(client, "pauley", "full").status_code == 404


# Only "open", "moderate" and "full" are allowed
def test_bad_crowd_value(client):
    assert report(client, "wooden", "packed").status_code == 422


# Reporting needs a login
def test_report_requires_login(client):
    assert client.post("/locations/wooden/reports", json={"crowd": "full"}).status_code == 401


# Every place comes with something to search in Google Maps for directions
def test_locations_have_directions_search(client):
    for loc in client.get("/locations").json():
        assert "UCLA" in loc["mapsquery"]
    assert place(client, "drake")["mapsquery"].startswith("Drake Stadium")
