import os
from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db import Base, engine, getdb
from app.models import gameRow, playerRow, messageRow, userRow, equipmentRow, endorsementRow, crowdreportRow
from app.auth import router as authrouter, currentuser
from app.ratelimit import limiter
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator, model_validator, computed_field, ValidationError
from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4
from typing import Literal
from zoneinfo import ZoneInfo

app=FastAPI(title="UCLA Pickup Sports API")
app.include_router(authrouter)  # /auth/signup, /auth/login, /auth/me, /auth/logout

# Which websites are allowed to call this API from a browser. Locally that's the Vite dev server.
# When deployed, set CORS_ORIGINS to the frontend's address, e.g. https://bruinplay.vercel.app
# (comma separated for more than one, no trailing slash needed).
def alloworigins() -> list[str]:
    raw=os.getenv("CORS_ORIGINS")
    if raw:
        return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return ["http://localhost:5173","http://127.0.0.1:5173","http://localhost:3000"]

app.add_middleware(CORSMiddleware,
                   allow_origins=alloworigins(),
                   allow_methods=['*'],
                   allow_headers=['*'],)

maxplayers={"basketball":10,"soccer":22}

# Game formats: which sport they belong to and how many players per team
FORMATS={"3v3": ("basketball", 3), "5v5": ("basketball", 5), "7v7": ("soccer", 7), "11v11": ("soccer", 11)}

# What each sport needs someone to bring: (id, label)
EQUIPMENT={
    "basketball": [("ball", "Basketball"), ("pinnies", "Pinnies")],
    "soccer": [("ball", "Soccer ball"), ("pinnies", "Pinnies"), ("cones", "Cones")],
}

def guessformat(sports: str, players: int) -> str:
    # For games that didn't pick a format: same guess the frontend makes
    if sports=="basketball":
        return "3v3" if players<=6 else "5v5"
    return "7v7" if players<=14 else "11v11"
maxduration=240
maxmessagelength=500

pacific=ZoneInfo("America/Los_Angeles")

class creategame(BaseModel):
    sports: Literal["basketball", "soccer"]
    location: str
    starttime: datetime
    maxplayers: int=Field(gt=1)
    skilllevel: Literal["beginner","intermediate","advanced","all"] = "all"
    duration: int=Field(default=90, ge=15, le=maxduration, multiple_of=15)  # minutes
    format: Literal["3v3","5v5","7v7","11v11"] | None=None

    @field_validator("sports","skilllevel","location","format",mode="before")
    @classmethod
    def normalize(cls,value):
        if isinstance(value,str):
            return value.strip().lower()
        return value

    @model_validator(mode="after")
    def checkmaxplayers(self):
        limit=maxplayers[self.sports]
        if self.maxplayers>limit:
            raise ValueError(f"Too many players for {self.sports} game. Can have at most {limit} players")
        return self

    @model_validator(mode="after")
    def checkformat(self):
        if self.format is None:
            self.format=guessformat(self.sports, self.maxplayers)
            return self
        sport, team=FORMATS[self.format]
        if sport!=self.sports:
            raise ValueError(f"{self.format} is a {sport} format, not {self.sports}")
        if self.maxplayers>team*2:
            raise ValueError(f"{self.format} has room for at most {team*2} players")
        return self
    @field_validator("starttime", mode="after")
    @classmethod
    def normalizestarttime(cls, value):
        if value.tzinfo is None:
            value = value.replace(tzinfo=pacific)
        else:
            value = value.astimezone(pacific)
        if value.minute % 15 != 0 or value.second != 0 or value.microsecond != 0:
            raise ValueError("Start time must be on a 15-minute mark (:00, :15, :30, :45); no seconds allowed")
        return value

    @model_validator(mode="after")
    def check_starttime(self):
        if self.starttime<datetime.now(pacific):
            raise ValueError("Game start time must be in the future")
        return self

    @model_validator(mode="after")
    def checklocation(self):
        loc=None
        for l in LOCATIONS:
            if l.id==self.location:
                loc=l
                break
        if loc is None:
            raise ValueError(f"Unknown location '{self.location}'")
        if self.sports not in loc.sports:
            raise ValueError(f"{loc.name} doesn't host {self.sports} games")
        return self

class gear(BaseModel):
    id: str
    label: str
    claimedby: str | None=None

class game(BaseModel):
    id: UUID
    sports: str
    location: str
    starttime: datetime
    maxplayers: int
    skilllevel: str
    players: list[str]=[]
    host: str
    duration: int
    format: str
    equipment: list[gear]=[]

    @computed_field
    @property
    def locationname(self)->str:
        for l in LOCATIONS:
            if l.id==self.location:
                return l.name
        return self.location 

    @computed_field
    @property
    def endtime(self)->datetime:
        return self.starttime+timedelta(minutes=self.duration)

    @computed_field
    @property
    def spotsremaining(self)->int:
        remaining=self.maxplayers-len(self.players)
        return remaining

    @computed_field
    @property
    def status(self)->str:
        now=datetime.now(pacific)
        if now>=self.endtime:
            return "ended"
        if now>=self.starttime:
            return "in progress"
        if self.spotsremaining==0:
            return "full"
        elif self.spotsremaining<=3:
            return "almost full"
        else:
            return "open"

class updategame(BaseModel):
    location: str | None=None
    starttime:datetime | None=None
    maxplayers: int | None=None
    skilllevel: str | None=None
    duration: int | None=None
    format: str | None=None


class Location(BaseModel):
    id: str
    name: str
    sports: list[str]
    # What to search in Google Maps for directions (no API key needed)
    mapsquery: str


LOCATIONS = [
    Location(id="wooden", name="John Wooden Center", sports=["basketball"],
             mapsquery="John Wooden Center, UCLA, Los Angeles, CA"),
    Location(id="drake", name="Drake Stadium", sports=["soccer"],
             mapsquery="Drake Stadium, UCLA, Los Angeles, CA"),
    Location(id="sunset", name="Sunset Canyon Rec Center", sports=["soccer", "basketball"],
             mapsquery="Sunset Canyon Recreation Center, UCLA, Los Angeles, CA"),
    Location(id="hitch", name="Hitch Basketball Courts", sports=["basketball"],
             mapsquery="Hitch Basketball Courts, De Neve Drive, UCLA, Los Angeles, CA"),
    Location(id="sycamore", name="Sycamore Park", sports=["soccer", "basketball"],
             mapsquery="Sycamore Park, UCLA, Los Angeles, CA"),
]

def timeToPacific(value: datetime) -> datetime:
    if value.tzinfo is None:
        value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(pacific)

def togame(row: gameRow) -> game:
    claims={}
    for e in row.equipment:
        claims[e.item]=e.claimedby
    gearlist=[]
    for itemid, label in EQUIPMENT.get(row.sports, []):
        gearlist.append(gear(id=itemid, label=label, claimedby=claims.get(itemid)))
    return game(id=row.id, sports=row.sports, location=row.location, 
                starttime=timeToPacific(row.starttime), maxplayers=row.maxplayers,
                skilllevel=row.skilllevel,players=[p.playername for p in row.players],
                host=row.host,duration=row.duration,
                format=row.format or guessformat(row.sports, row.maxplayers),
                equipment=gearlist,)

def findgame(db: Session, gameid: UUID, lock: bool=False) -> gameRow:
    row=db.get(gameRow, gameid, with_for_update=lock)
    if row is None:
        raise HTTPException(status_code=404, detail="Game not found")
    return row

def checkhost(row: gameRow, user: userRow):
    # The logged-in user has to be the one who created the game
    if row.host!=user.username:
        raise HTTPException(status_code=403, detail="Only host has this function")

@app.get("/")
def root():
    return {"message": "Pickup sports backend is running"}

@app.get("/games", response_model=list[game])
def listgames(sports: str | None=None, location: str | None=None, status: str | None=None,
    skilllevel: str | None=None, include_past: bool=False, db: Session=Depends(getdb),):
    query=select(gameRow).order_by(gameRow.starttime)
    if sports:
        query=query.where(gameRow.sports==sports.strip().lower())
    if location:
        query=query.where(gameRow.location==location.strip().lower())
    if skilllevel:
        wanted=skilllevel.strip().lower()
        query=query.where(gameRow.skilllevel.in_([wanted,"all"]))
    if not include_past:
        earliest=datetime.now(timezone.utc)-timedelta(minutes=maxduration)
        query=query.where(gameRow.starttime>=earliest)
    results=[]
    for row in db.scalars(query):
        g=togame(row)
        if not include_past and g.status=="ended":
            continue
        results.append(g)
    if status:
        wanted=status.strip().lower()
        filtered=[]
        for g in results:
            if g.status==wanted:
                filtered.append(g)
        results=filtered
    return results

# Limits per logged-in user, so one account can't flood the lobby or chats
MAXUPCOMINGHOSTED=5       # games you're hosting that haven't ended yet
HOSTSPERHOUR=10           # new games per hour (counts games you cancel too)
MESSAGESPERMINUTE=20
REPORTSPERHOUR=20

@app.post("/games",response_model=game,status_code=201)
def makegame(gamein: creategame, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    host=user.username
    hosting=[g for g in db.scalars(select(gameRow).where(gameRow.host==host)) if togame(g).status!="ended"]
    if len(hosting)>=MAXUPCOMINGHOSTED:
        raise HTTPException(status_code=409, detail=f"You're already hosting {MAXUPCOMINGHOSTED} upcoming games. Cancel one before hosting another")
    limiter.hit(f"host:{user.id}", HOSTSPERHOUR, 3600)
    row=gameRow(sports=gamein.sports, location=gamein.location,
        starttime=gamein.starttime.astimezone(timezone.utc), 
        maxplayers=gamein.maxplayers, skilllevel=gamein.skilllevel,
        host=host, duration=gamein.duration, format=gamein.format,)
    row.players.append(playerRow(playername=host))
    db.add(row)
    db.commit()
    return togame(row)
    

@app.get("/games/{gameid}",response_model=game)
def getgame(gameid: UUID, db: Session=Depends(getdb)):
    return togame(findgame(db, gameid))

@app.post("/games/{gameid}/join",response_model=game)
def joingame(gameid: UUID, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    playername=user.username
    row=findgame(db, gameid, lock=True)
    if timeToPacific(row.starttime)<=datetime.now(pacific):
        raise HTTPException(status_code=400, detail="Game already started")
    if playername in [p.playername for p in row.players]:
        raise HTTPException(status_code=400, detail="Already joined")
    if len(row.players)>=row.maxplayers:
        raise HTTPException(status_code=409, detail="Game is full")
    row.players.append(playerRow(playername=playername))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Already joined")
    return togame(row)

@app.delete("/games/{gameid}/join",response_model=game)
def leavegame(gameid: UUID, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    row=findgame(db, gameid, lock=True)
    name=user.username
    if name == row.host:
        raise HTTPException(status_code=400, detail="Host can't leave their own game; cancel it instead")
    for p in row.players:
        if p.playername==name:
            row.players.remove(p)
            # Anything you said you'd bring is up for grabs again
            for e in list(row.equipment):
                if e.claimedby==name:
                    row.equipment.remove(e)
            db.commit()
            return togame(row)
    raise HTTPException(status_code=400,detail="Player is not in this game")

@app.delete("/games/{gameid}",status_code=204)
def cancelgame(gameid: UUID, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    row=findgame(db, gameid)
    checkhost(row, user)
    db.delete(row)
    db.commit()

@app.patch("/games/{gameid}",response_model=game)
def editgame(gameid: UUID, changes: updategame, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    row=findgame(db, gameid, lock=True)
    checkhost(row, user)
    current=togame(row).model_dump(
        include={"sports","location","starttime","maxplayers","skilllevel","duration","format"})
    current.update(changes.model_dump(exclude_unset=True))
    try:
        checked=creategame(**current)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=[err["msg"] for err in e.errors()])
    if checked.maxplayers<len(row.players):
        raise HTTPException(status_code=409, detail="Can't set max players below the number of players already joined")
    row.location=checked.location
    row.starttime=checked.starttime.astimezone(timezone.utc)
    row.maxplayers=checked.maxplayers
    row.skilllevel=checked.skilllevel
    row.duration=checked.duration
    row.format=checked.format
    db.commit()
    return togame(row)

# ---------- equipment: "I'll bring the ball" ----------

def findgear(row: gameRow, item: str) -> str:
    for itemid, label in EQUIPMENT.get(row.sports, []):
        if itemid==item:
            return label
    raise HTTPException(status_code=404, detail=f"{row.sports.capitalize()} games don't have '{item}'")

@app.post("/games/{gameid}/equipment/{item}", response_model=game)
def claimequipment(gameid: UUID, item: str, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    row=findgame(db, gameid, lock=True)
    label=findgear(row, item)
    name=user.username
    if name not in [p.playername for p in row.players]:
        raise HTTPException(status_code=403, detail="Join the game first")
    if togame(row).status=="ended":
        raise HTTPException(status_code=400, detail="This game is over")
    for e in row.equipment:
        if e.item==item:
            if e.claimedby==name:
                return togame(row)  # already yours, nothing to do
            raise HTTPException(status_code=409, detail=f"{e.claimedby} is bringing the {label.lower()}")
    row.equipment.append(equipmentRow(item=item, claimedby=name))
    try:
        db.commit()
    except IntegrityError:
        # someone else claimed it at the exact same moment
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Someone just claimed the {label.lower()}")
    return togame(row)

@app.delete("/games/{gameid}/equipment/{item}", response_model=game)
def releaseequipment(gameid: UUID, item: str, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    row=findgame(db, gameid, lock=True)
    label=findgear(row, item)
    for e in row.equipment:
        if e.item==item:
            if e.claimedby!=user.username:
                raise HTTPException(status_code=403, detail=f"{e.claimedby} is bringing the {label.lower()}, not you")
            row.equipment.remove(e)
            db.commit()
            break
    return togame(row)

class sendmessage(BaseModel):
    text: str=Field(min_length=1, max_length=maxmessagelength)

class message(BaseModel):
    id: int
    author: str
    text: str
    sentat: datetime

def tomessage(row: messageRow) -> message:
    return message(id=row.id, author=row.author, text=row.text, sentat=timeToPacific(row.sentat))

@app.get("/games/{gameid}/messages", response_model=list[message])
def listmessages(gameid: UUID, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    row=findgame(db, gameid)
    # Chats can have phone numbers and meeting spots in them, so only the players can read them
    if user.username not in [p.playername for p in row.players]:
        raise HTTPException(status_code=403, detail="Join the game to see its chat")
    results=[]
    for m in row.messages:
        results.append(tomessage(m))
    return results

@app.post("/games/{gameid}/messages", response_model=message, status_code=201)
def postmessage(gameid: UUID, body: sendmessage, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    row=findgame(db, gameid)
    author=user.username
    limiter.hit(f"chat:{user.id}", MESSAGESPERMINUTE, 60)
    text=body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message cannot be blank")
    if author not in [p.playername for p in row.players]:
        raise HTTPException(status_code=403, detail="Only players in this game can chat")
    newmessage=messageRow(author=author, text=text)
    row.messages.append(newmessage)
    db.commit()
    return tomessage(newmessage)

# Usernames ignore capitals ("Alan" and "alan" are one account), so look-ups by name should too.
# Returns the name as the account spelled it, or the name as typed if there's no such account.
def canonicalname(db: Session, playername: str) -> str:
    name=playername.strip()
    account=db.scalar(select(userRow).where(userRow.usernamekey==name.lower()))
    return account.username if account else name

# ---------- endorsements: post-game shout-outs ----------

ENDORSEMENTLABELS=["Great Sportsmanship", "Match MVP"]

class sendendorsement(BaseModel):
    player: str=Field(min_length=1, max_length=50)
    label: Literal["Great Sportsmanship", "Match MVP"]

class endorsement(BaseModel):
    id: int
    gameid: UUID
    giver: str
    player: str   # who received it
    label: str
    locationname: str
    sentat: datetime

class endorsementlists(BaseModel):
    received: list[endorsement]
    sent: list[endorsement]

def toendorsement(row: endorsementRow) -> endorsement:
    return endorsement(id=row.id, gameid=row.game_id, giver=row.giver, player=row.receiver, label=row.label,
                       locationname=togame(row.game).locationname, sentat=timeToPacific(row.sentat))

@app.post("/games/{gameid}/endorsements", response_model=endorsement, status_code=201)
def endorse(gameid: UUID, body: sendendorsement, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    row=findgame(db, gameid, lock=True)
    giver=user.username
    player=body.player.strip()
    names=[p.playername for p in row.players]
    if togame(row).status!="ended":
        raise HTTPException(status_code=400, detail="You can endorse teammates once the game is over")
    if giver not in names:
        raise HTTPException(status_code=403, detail="Only players in this game can endorse")
    if player==giver:
        raise HTTPException(status_code=400, detail="You can't endorse yourself")
    if player not in names:
        raise HTTPException(status_code=400, detail=f"{player} didn't play in this game")
    for e in row.endorsements:
        if e.giver==giver and e.receiver==player and e.label==body.label:
            raise HTTPException(status_code=409, detail="Already sent")
        # Everyone gets one MVP vote per game
        if body.label=="Match MVP" and e.giver==giver and e.label=="Match MVP":
            raise HTTPException(status_code=409, detail=f"You already picked {e.receiver} as MVP for this game")
    newrow=endorsementRow(giver=giver, receiver=player, label=body.label)
    row.endorsements.append(newrow)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Already sent")
    return toendorsement(newrow)

@app.get("/players/{playername}/endorsements", response_model=endorsementlists)
def playerendorsements(playername: str, db: Session=Depends(getdb)):
    name=canonicalname(db, playername)
    received=db.scalars(select(endorsementRow).where(endorsementRow.receiver==name).order_by(endorsementRow.id.desc()))
    sent=db.scalars(select(endorsementRow).where(endorsementRow.giver==name).order_by(endorsementRow.id.desc()))
    return endorsementlists(received=[toendorsement(e) for e in received], sent=[toendorsement(e) for e in sent])


# ---------- player cards: real stats ----------

POSITIONS=["PG", "SG", "SF", "PF", "C", "GK", "DEF", "MID", "FWD"]
OLDESTCLASS=2020
NEWESTCLASS=2035

class playerprofile(BaseModel):
    username: str
    position: str | None
    classyear: int | None
    gamesplayed: int             # finished games you were in
    gameshosted: int             # finished games you hosted
    sportsplayed: dict[str, int] # e.g. {"basketball": 12, "soccer": 3}
    mvps: int                    # "Match MVP" endorsements received
    sportsmanship: int           # "Great Sportsmanship" endorsements received
    joined: datetime

class updateprofile(BaseModel):
    position: str | None=None
    classyear: int | None=None

def findaccount(db: Session, playername: str) -> userRow:
    user=db.scalar(select(userRow).where(userRow.usernamekey==playername.strip().lower()))
    if user is None:
        raise HTTPException(status_code=404, detail=f"No player named {playername.strip()}")
    return user

def buildprofile(db: Session, user: userRow) -> playerprofile:
    name=user.username
    query=select(gameRow).join(playerRow).where(playerRow.playername==name)
    played=0
    hosted=0
    sports={}
    for row in db.scalars(query):
        if togame(row).status!="ended":
            continue  # only finished games count
        played+=1
        sports[row.sports]=sports.get(row.sports, 0)+1
        if row.host==name:
            hosted+=1
    mvps=0
    good=0
    for e in db.scalars(select(endorsementRow).where(endorsementRow.receiver==name)):
        if e.label=="Match MVP":
            mvps+=1
        elif e.label=="Great Sportsmanship":
            good+=1
    return playerprofile(username=name, position=user.position, classyear=user.classyear,
                         gamesplayed=played, gameshosted=hosted, sportsplayed=sports,
                         mvps=mvps, sportsmanship=good, joined=timeToPacific(user.createdat))

@app.get("/players/{playername}/profile", response_model=playerprofile)
def getprofile(playername: str, db: Session=Depends(getdb)):
    return buildprofile(db, findaccount(db, playername))

@app.patch("/players/me/profile", response_model=playerprofile)
def editprofile(changes: updateprofile, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    fields=changes.model_dump(exclude_unset=True)
    if "position" in fields:
        position=(fields["position"] or "").strip().upper() or None  # empty clears it
        if position is not None and position not in POSITIONS:
            raise HTTPException(status_code=422, detail=f"Position must be one of: {', '.join(POSITIONS)}")
        user.position=position
    if "classyear" in fields:
        year=fields["classyear"]
        if year is not None and not (OLDESTCLASS<=year<=NEWESTCLASS):
            raise HTTPException(status_code=422, detail=f"Class year must be between {OLDESTCLASS} and {NEWESTCLASS}")
        user.classyear=year
    db.commit()
    return buildprofile(db, user)

# ---------- crowd reports: "how busy is it right now?" ----------

CROWDWINDOW=timedelta(hours=2)      # reports older than this don't count anymore
CHANGEWINDOW=timedelta(minutes=10)  # reporting the same place again this soon updates your last report

class locationstatus(Location):
    crowd: str | None=None          # "open", "moderate", "full", or None if nobody reported recently
    reportedby: str | None=None
    reportedat: datetime | None=None

class sendreport(BaseModel):
    crowd: Literal["open", "moderate", "full"]

def findlocation(locationid: str) -> Location:
    for l in LOCATIONS:
        if l.id==locationid.strip().lower():
            return l
    raise HTTPException(status_code=404, detail=f"Unknown location '{locationid}'")

def withcrowd(db: Session, loc: Location) -> locationstatus:
    since=datetime.now(timezone.utc)-CROWDWINDOW
    latest=db.scalar(select(crowdreportRow)
                     .where(crowdreportRow.location==loc.id, crowdreportRow.reportedat>=since)
                     .order_by(crowdreportRow.reportedat.desc(), crowdreportRow.id.desc())
                     .limit(1))
    status=locationstatus(**loc.model_dump())
    if latest is not None:
        status.crowd=latest.crowd
        status.reportedby=latest.reporter
        status.reportedat=timeToPacific(latest.reportedat)
    return status

@app.get("/locations",response_model=list[locationstatus])
def listoflocations(db: Session=Depends(getdb)):
    results=[]
    for loc in LOCATIONS:
        results.append(withcrowd(db, loc))
    return results

@app.post("/locations/{locationid}/reports", response_model=locationstatus, status_code=201)
def reportcrowd(locationid: str, body: sendreport, user: userRow=Depends(currentuser), db: Session=Depends(getdb)):
    loc=findlocation(locationid)
    limiter.hit(f"report:{user.id}", REPORTSPERHOUR, 3600)
    now=datetime.now(timezone.utc)
    mine=db.scalar(select(crowdreportRow)
                   .where(crowdreportRow.location==loc.id, crowdreportRow.reporter==user.username,
                          crowdreportRow.reportedat>=now-CHANGEWINDOW)
                   .order_by(crowdreportRow.reportedat.desc())
                   .limit(1))
    if mine is not None:
        # changed your mind a few minutes later: update instead of piling up reports
        mine.crowd=body.crowd
        mine.reportedat=now
    else:
        db.add(crowdreportRow(location=loc.id, crowd=body.crowd, reporter=user.username, reportedat=now))
    db.commit()
    return withcrowd(db, loc)

@app.get("/sports")
def sportsallowed():
    return maxplayers

@app.get("/players/{playername}/games", response_model=list[game])
def findplayer(playername: str, include_past: bool=False, db: Session=Depends(getdb)):
    query=(select(gameRow)
           .join(playerRow)
           .where(playerRow.playername==canonicalname(db, playername))
           .order_by(gameRow.starttime))
    results=[]
    for row in db.scalars(query):
        g=togame(row)
        if not include_past and g.status=="ended":
            continue  # hide games that are over
        results.append(g)
    return results



