# BruinPlay — UCLA Pickup Sports

Find, host and join pickup basketball and soccer games at UCLA.

- **Backend:** FastAPI + SQLAlchemy + Alembic (`backend/`)
- **Frontend:** React + Vite + Tailwind (`frontend/`)

## Setup

You need two terminals: one for the backend, one for the frontend.

### Backend

```bash
cd backend
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
alembic upgrade head        # creates/updates the tables; rerun after every pull
fastapi dev app/main.py
```

- API: http://127.0.0.1:8000
- Interactive docs: http://127.0.0.1:8000/docs
- Tests: `pytest` (from `backend/`, with the venv on)

### Frontend

Needs [Node.js](https://nodejs.org) (LTS).

```bash
cd frontend
npm install                 # first time, and after package changes
npm run dev
```

Open http://localhost:3000. You'll see the login screen first; create an account to get in.
The frontend talks to http://127.0.0.1:8000 by default; set `VITE_API_URL` to change that.

### Settings (environment variables)

Everything has a working default for local development. Put overrides in `backend/.env` (see `backend/.env.example`), or in your host's settings page when deployed.

| Variable | What it does |
|----------|--------------|
| `DATABASE_URL` | Database to use. Defaults to a local `pickup.db` file; use a `postgresql://...` URL in production |
| `CORS_ORIGINS` | Website(s) allowed to call the API, e.g. `https://bruinplay.vercel.app`. Required once the frontend is deployed |
| `TRUSTED_PROXY_HOPS` | Set to `1` when deployed behind Render/Fly/etc. so rate limits can tell users apart (see "Rate limits"). Leave unset locally |
| `ALLOWED_EMAIL_DOMAINS` | Who can sign up. Defaults to `ucla.edu,g.ucla.edu` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | Email for verification codes. Without `SMTP_HOST` codes print in the terminal instead |

The frontend reads `VITE_API_URL` (the backend's address) when it's built.

### After pulling new changes

```bash
cd backend && source venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
pytest
```

## Accounts

Most actions need you to be logged in.

1. Sign up with `POST /auth/signup`, sending `{"username": "...", "email": "...", "password": "..."}`. The email must be a UCLA address (`@ucla.edu` or `@g.ucla.edu`).
2. We email a 6-digit code. Send it to `POST /auth/verify` with `{"email": "...", "code": "..."}`. The response includes a `token`. (Next time, `POST /auth/login` with just the username and password gives you a token.)
3. Send the token on every request that needs a login:
   ```
   Authorization: Bearer <token>
   ```

Your name in the app always comes from your login, never from something you type into a request.
So there's no `playername`, `host` or `author` to send.

- Usernames: 3–30 characters (letters, numbers, spaces, `.` `_` `-`). Capitals don't matter for uniqueness or logging in, so "Jonathan" and "jonathan" are the same account.
- Passwords: at least 8 characters. Stored only as a scrypt hash, never in plain text.
- Emails: one account per email (`+tags` don't count as a different email). Codes last 15 minutes, allow 5 wrong guesses, and a new one can be requested once a minute with `POST /auth/resend`. You can't log in until you've verified.
- **Forgot password:** `POST /auth/forgot` with `{"email": "..."}` emails a code (it always answers `204`, whether or not the email has an account). Then `POST /auth/reset` with `{"email": "...", "code": "...", "password": "..."}` sets the new password, logs out every other device, lifts any login lockout and returns a `token`. Same code rules as signup. Accounts made before emails existed have no email, so they can't use this.
- Accounts made before emails existed have no email and still work.
- A login lasts 30 days. Logging out ends that device's login only.

**Email in development:** if `SMTP_HOST` isn't set, no email is sent. The code is printed in the backend terminal instead (look for `Verification code for ...`). To send real emails, copy `backend/.env.example` to `backend/.env` and fill in the `SMTP_` lines.

### Rate limits

Too many attempts get a `429` with a `Retry-After` header.

- **Logging in:** 10 wrong passwords for one username (from anywhere) locks that username for 15 minutes. Successful logins don't count. The downside is that someone could deliberately lock out a username; it's the price of stopping password guessing.
- **Per address:** 30 signups/hour, 30 code requests/hour, 100 code guesses per 15 minutes, 100 logins per 5 minutes. These are loose on purpose, since many students share campus Wi-Fi.
- **Per logged-in user:** at most 5 upcoming hosted games at a time (`409`), 10 new games per hour, 20 chat messages per minute, and 20 crowd reports per hour (`429`).
- Counts are kept in the server's memory: they reset when it restarts and aren't shared between several server copies. Fine for one small server.
- **Important when deploying:** behind a host's load balancer every request looks like it comes from the load balancer, so all users would share one limit. Set `TRUSTED_PROXY_HOPS=1` there.

To try logged-in endpoints in the interactive docs: run `/auth/verify` or `/auth/login`, copy the `token`, then paste `Bearer <token>` into the endpoint's `authorization` field.

## Endpoints

🔒 = must be logged in (`Authorization: Bearer <token>`)

### Accounts

| Method | Path | What it does |
|--------|------|--------------|
| POST | `/auth/signup` | Start an account and email a code. Returns `{username, email, needsverification}` |
| POST | `/auth/verify` | Swap the emailed code for a login, returns `{username, token}` |
| POST | `/auth/resend` | Email a new code (once a minute) |
| POST | `/auth/forgot` | Email a password reset code (once a minute) |
| POST | `/auth/reset` | Swap the code for a new password, returns `{username, token}` |
| POST | `/auth/login` | Log in, returns `{username, token}` |
| GET | `/auth/me` 🔒 | Who am I? Returns `{username}` |
| POST | `/auth/logout` 🔒 | End this device's login |

### Games

| Method | Path | What it does |
|--------|------|--------------|
| GET | `/games` | List current games (filters: `sports`, `location`, `skilllevel`, `status`, `include_past`) |
| POST | `/games` 🔒 | Create a game. You become the host and the first player |
| GET | `/games/{gameid}` | Get one game |
| PATCH | `/games/{gameid}` 🔒 | Edit a game (host only) |
| DELETE | `/games/{gameid}` 🔒 | Cancel a game and its chat (host only) |
| POST | `/games/{gameid}/join` 🔒 | Join a game |
| DELETE | `/games/{gameid}/join` 🔒 | Leave a game (the host can't leave; cancel instead) |
| GET | `/players/{playername}/games` | Games a player is in (add `?include_past=true` for ended ones) |

### Team chat

| Method | Path | What it does |
|--------|------|--------------|
| GET | `/games/{gameid}/messages` 🔒 | A game's chat, oldest first (players in that game only) |
| POST | `/games/{gameid}/messages` 🔒 | Post `{"text": "..."}` (players in that game only) |

### Equipment ("I'll bring the ball")

| Method | Path | What it does |
|--------|------|--------------|
| POST | `/games/{gameid}/equipment/{item}` 🔒 | Say you're bringing `ball`, `pinnies` or `cones` (players in that game only) |
| DELETE | `/games/{gameid}/equipment/{item}` 🔒 | Take that back |

Both return the updated game.

### Endorsements and player cards

| Method | Path | What it does |
|--------|------|--------------|
| POST | `/games/{gameid}/endorsements` 🔒 | Endorse a teammate after the game: `{"player": "...", "label": "Great Sportsmanship" or "Match MVP"}` |
| GET | `/players/{playername}/endorsements` | `{received: [...], sent: [...]}`, newest first |
| GET | `/players/{playername}/profile` | A player's card: games played/hosted, sports played, MVPs, sportsmanship, position, class year |
| PATCH | `/players/me/profile` 🔒 | Set your own `position` and/or `classyear` (send `""` or `null` to clear) |

### Reference

| Method | Path | What it does |
|--------|------|--------------|
| GET | `/locations` | Valid locations, their sports, the latest crowd report (`crowd`, `reportedby`, `reportedat`), and `mapsquery` (what to search in Google Maps for directions) |
| POST | `/locations/{locationid}/reports` 🔒 | Report how busy it is right now: `{"crowd": "open" / "moderate" / "full"}` |
| GET | `/sports` | Sports and their max player limits |

## Game rules

- `sports`: `"basketball"` or `"soccer"` (any casing, stored lowercase).
- `location`: a location **id** from the table below, and that location must support the sport. Any casing; extra spaces are trimmed.
- `maxplayers`: at least 2; basketball max 10, soccer max 22. Can't be lowered below the number of players already joined.
- `skilllevel`: `"beginner"`, `"intermediate"`, `"advanced"` or `"all"` (default `"all"`).
- `starttime`: in the future and on a 15-minute mark (:00, :15, :30, :45). Times without a time zone are treated as Pacific.
- `duration`: minutes, default 90, 15–240 in 15-minute steps.
- `format`: `"3v3"` or `"5v5"` for basketball, `"7v7"` or `"11v11"` for soccer. Must match the sport, and `maxplayers` can't be more than the format holds (3v3 = 6). If left out, it's guessed from `maxplayers`.
- Equipment: basketball games need a `ball` and `pinnies`; soccer games also need `cones`. Each item can be claimed by one player at a time. Leaving a game releases what you claimed; claiming closes when the game ends.
- You can't join a game once it has started.
- Chat messages: 1–500 characters. Only players in the game can send or read them; anyone else gets a `403`.
- Endorsements: only after the game ends, only between players who were in it, never yourself, each label once per teammate per game, and **one Match MVP vote per player per game**.
- Crowd reports: a place shows its newest report from the **last 2 hours**; with none, `crowd` is `null` ("no recent reports"). Reporting the same place again within 10 minutes updates your report instead of adding a new one.
- Player cards only count **finished** games. Positions: `PG SG SF PF C` (basketball), `GK DEF MID FWD` (soccer). Class year: 2020–2035.

### Listing

- `GET /games` shows games until they **end** (so games in progress are still listed). Add `?include_past=true` to include ended games.
- Filtering by `skilllevel` also includes games marked `"all"`, since anyone can join those.
- `location` and `sports` filters ignore capitals and extra spaces.

### Locations

| id | Name | Sports |
|----|------|--------|
| `wooden` | John Wooden Center | basketball |
| `drake` | Drake Stadium | soccer |
| `sunset` | Sunset Canyon Rec Center | basketball, soccer |
| `hitch` | Hitch Basketball Courts | basketball |
| `sycamore` | Sycamore Park | basketball, soccer |

## What a game looks like

Every game includes `id`, `sports`, `format`, `location`, `locationname`, `starttime`, `endtime`, `duration`, `maxplayers`, `skilllevel`, `host`, `players`, `equipment`, `spotsremaining` and `status`.

`equipment` lists what the game needs and who's bringing it:
```json
[{"id": "ball", "label": "Basketball", "claimedby": "Maya Chen"}, {"id": "pinnies", "label": "Pinnies", "claimedby": null}]
```

`status` is one of:

| status | meaning |
|--------|---------|
| `"open"` | more than 3 spots left |
| `"almost full"` | 3 or fewer spots left |
| `"full"` | no spots left |
| `"in progress"` | started, not over yet |
| `"ended"` | over |

## Errors

| Code | When |
|------|------|
| **400** | Already joined, not in the game, game already started, host trying to leave, blank message, claiming after the game ended, endorsing before the game ends / yourself / someone who didn't play |
| **401** | Not logged in, login expired, or wrong username/password |
| **403** | Only the host can edit/cancel; only players can chat or claim equipment; you can't un-claim someone else's item; only players in a game can endorse |
| **404** | Game not found; that sport doesn't have that equipment item; no player with that name; unknown location |
| **409** | Game is full; max players below current player count; username taken; someone else is already bringing that item; endorsement already sent or MVP vote already used |
| **422** | Invalid input (the reason is in `detail`) |

## Directions

The app's **Directions** buttons open Google Maps with walking directions using a plain link (no API key, no billing):

```
https://www.google.com/maps/dir/?api=1&destination=<mapsquery>&travelmode=walking
```

## Data

Stored in a database through SQLAlchemy (`backend/app/db.py`): SQLite (`backend/pickup.db`) locally, or whatever `DATABASE_URL` points to. Data survives server restarts.

Table changes go through **Alembic** migrations (`backend/alembic/versions/`):

```bash
# after changing backend/app/models.py
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

Commit the new migration file along with your code.

## Deploying

Three free services: **Neon** (database), **Render** (backend), **Vercel** (frontend). About an hour the first time. Everything after that deploys itself when you merge to `main`.

1. **Database.** Create a project at [neon.tech](https://neon.tech) and copy the connection string (the normal one, not the "pooled" one). It looks like `postgresql://user:password@host/dbname?sslmode=require`.
2. **Backend.** In Render: New -> Blueprint -> pick this repo (it reads `render.yaml`). Fill in:
   - `DATABASE_URL`: the Neon string
   - `CORS_ORIGINS`: leave blank for now, you'll fill it in at step 4
   - the `SMTP_` values for sending emails (see below)

   Render runs the migrations on every start, so there's no separate step. When it's live, open its address (like `https://bruinplay-api.onrender.com`). You should see `{"message":"Pickup sports backend is running"}`.
3. **Frontend.** In Vercel: Add New -> Project -> pick this repo, set **Root Directory** to `frontend`, and add the environment variable `VITE_API_URL` = the Render address. Deploy.
4. **Connect them.** Back in Render, set `CORS_ORIGINS` to the Vercel address (e.g. `https://bruinplay.vercel.app`, no slash at the end) and let it redeploy. If the site later says it can't reach the server, check this first.
5. **Check it.** Sign up with your own `@g.ucla.edu` email, confirm the code arrives, host a game, then open the site on your phone and join it from a second account.

**Sending emails.** The simplest start is a Gmail account: turn on 2-step verification, create an [app password](https://myaccount.google.com/apppasswords), then set `SMTP_HOST=smtp.gmail.com`, `SMTP_USER` to the Gmail address, `SMTP_PASSWORD` to the app password and `MAIL_FROM` to the same address. Check that a code actually reaches a `@g.ucla.edu` inbox (and not spam) before telling anyone. If `SMTP_HOST` is empty, codes only appear in Render's logs and nobody else can sign up. Gmail limits you to about 500 emails a day; a dedicated email service (Resend, Brevo) lifts that later.

**The free backend falls asleep.** After about 15 minutes without visitors, the first request takes up to a minute while it wakes up (the app waits up to 15 seconds, so that first visitor may still see a loading screen). Two fixes: change `plan: free` to `plan: starter` in `render.yaml` ($7/month, always on), or set up a free pinger such as [UptimeRobot](https://uptimerobot.com) to request the backend's address every 5 minutes.

**Changing settings.** `VITE_API_URL` is baked in when the frontend is built, so after changing it, redeploy on Vercel. Render environment variables take effect after a restart.

## Team workflow

1. `git pull --no-edit` before starting.
2. Run `pytest` before every push.
3. Push from the main project folder (not `backend/` or `frontend/`), so `git add .` picks up everything.
