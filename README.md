# UCLA Pickup Sports App — Backend

FastAPI backend for organizing pickup basketball and soccer games at UCLA.

## Setup

You need two terminals: one for the backend, one for the frontend.

### Backend

```bash
cd backend
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
alembic upgrade head        # creates the tables; rerun after pulling new migrations
fastapi dev app/main.py
```

Interactive docs: http://127.0.0.1:8000/docs

Tests: `pytest` (from `backend/`)

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The frontend talks to http://127.0.0.1:8000 by default; set `VITE_API_URL` to change that.

## Endpoints

| Method | Path | What it does |
|--------|------|--------------|
| POST | `/games` | Create a game (creator becomes host) |
| GET | `/games/{gameid}` | Get one game |
| PATCH | `/games/{gameid}` | Edit a game (needs `X-Host-Token`) |
| DELETE | `/games/{gameid}` | Cancel a game (needs `X-Host-Token`) |
| POST | `/games/{gameid}/join?playername=...` | Join a game |
| DELETE | `/games/{gameid}/join?playername=...` | Leave a game |
| GET | `/players/{playername}/games` | Games a player has joined |
| GET | `/locations` | Valid locations and their sports |
| GET | `/sports` | Sports and their max player limits |
| GET | `/games` | List current games (filters: `sports`, `location`, `skilllevel`, `status`, `include_past`) |

## Rules

- `host`: required when creating a game. The host is automatically added as a player. `POST /games` returns a `hosttoken` once; send it as the `X-Host-Token` header to edit or cancel the game. Games created before this change have no token.
- `sports`: `"basketball"` or `"soccer"` (any casing, stored lowercase)
- `location`: must be a location **id** from `GET /locations`, and that location must support
- `duration`: minutes, default 90, 15–240 in 15-minute steps. Responses include `endtime`.
- `status` can also be `"in progress"` or `"ended"`. `GET /games` shows games until they end.
- Filtering by `skilllevel` also includes games marked `"all"`.
- Player and host names: 1–30 characters.
- `GET /players/{playername}/games` hides ended games. Add `?include_past=true` to include them.

## Response Extras
Every game includes `id`, `host`, `players`, `locationname`, `duration`, `endtime`, `spotsremaining`, and `status`.