import hashlib
import secrets
from fastapi import FastAPI, HTTPException, Depends, Header
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db import Base, engine, getdb
from app.models import gameRow, playerRow, messageRow
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator, model_validator, computed_field, ValidationError
from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4
from typing import Literal
from zoneinfo import ZoneInfo

app=FastAPI(title="UCLA Pickup Sports API")

app.add_middleware(CORSMiddleware,
                   allow_origins=["http://localhost:5173","http://127.0.0.1:5173","http://localhost:3000"],
                   allow_methods=['*'],
                   allow_headers=['*'],)

maxplayers={"basketball":10,"soccer":22}
maxduration=240
maxnamelength=30
maxmessagelength=500

pacific=ZoneInfo("America/Los_Angeles")

class creategame(BaseModel):
    sports: Literal["basketball", "soccer"]
    location: str
    starttime: datetime
    maxplayers: int=Field(gt=1)
    skilllevel: Literal["beginner","intermediate","advanced","all"] = "all"
    host: str=Field(min_length=1, max_length=maxnamelength)
    duration: int=Field(default=90, ge=15, le=maxduration, multiple_of=15)  # minutes

    @field_validator("sports","skilllevel","location",mode="before")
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

class createdgame(game):
    # Only returned once, to whoever created the game
    hosttoken: str

class updategame(BaseModel):
    location: str | None=None
    starttime:datetime | None=None
    maxplayers: int | None=None
    skilllevel: str | None=None
    duration: int | None=None


class Location(BaseModel):
    id: str
    name: str
    sports: list[str]


LOCATIONS = [
    Location(id="wooden", name="John Wooden Center", sports=["basketball"]),
    Location(id="drake", name="Drake Stadium", sports=["soccer"]),
    Location(id="sunset", name="Sunset Canyon Rec Center", sports=["soccer", "basketball"]),
    Location(id="hitch", name="Hitch Basketball Courts", sports=["basketball"]),
    Location(id="sycamore", name="Sycamore Park", sports=["soccer", "basketball"]),
]

def timeToPacific(value: datetime) -> datetime:
    if value.tzinfo is None:
        value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(pacific)

def togame(row: gameRow) -> game:
    return game(id=row.id, sports=row.sports, location=row.location, 
                starttime=timeToPacific(row.starttime), maxplayers=row.maxplayers,
                skilllevel=row.skilllevel,players=[p.playername for p in row.players],
                host=row.host,duration=row.duration,)

def findgame(db: Session, gameid: UUID, lock: bool=False) -> gameRow:
    row=db.get(gameRow, gameid, with_for_update=lock)
    if row is None:
        raise HTTPException(status_code=404, detail="Game not found")
    return row

def hashtoken(token: str)->str:
    return hashlib.sha256(token.encode()).hexdigest()

def checkhost(row: gameRow, token: str | None):
    # Player names are public, so they can't prove who the host is. The token can.
    if not token or not row.hosttokenhash or not secrets.compare_digest(hashtoken(token), row.hosttokenhash):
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

@app.post("/games",response_model=createdgame,status_code=201)
def makegame(gamein: creategame, db: Session=Depends(getdb)):
    host=gamein.host.strip()
    token=secrets.token_urlsafe(32)
    row=gameRow(sports=gamein.sports, location=gamein.location,
        starttime=gamein.starttime.astimezone(timezone.utc), 
        maxplayers=gamein.maxplayers, skilllevel=gamein.skilllevel,
        host=host, duration=gamein.duration, hosttokenhash=hashtoken(token),)
    row.players.append(playerRow(playername=host))
    db.add(row)
    db.commit()
    return createdgame(**togame(row).model_dump(include=set(game.model_fields)), hosttoken=token)
    

@app.get("/games/{gameid}",response_model=game)
def getgame(gameid: UUID, db: Session=Depends(getdb)):
    return togame(findgame(db, gameid))

@app.post("/games/{gameid}/join",response_model=game)
def joingame(gameid: UUID, playername: str, db: Session=Depends(getdb)):
    playername=playername.strip()
    if not playername:
        raise HTTPException(status_code=400, detail="Player name cannot be blank")
    if len(playername)>maxnamelength:
        raise HTTPException(status_code=400, detail=f"Player name can be at most {maxnamelength} characters")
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
def leavegame(gameid: UUID, playername: str, db: Session=Depends(getdb)):
    row=findgame(db, gameid, lock=True)
    name=playername.strip()
    if name == row.host:
        raise HTTPException(status_code=400, detail="Host can't leave their own game; cancel it instead")
    for p in row.players:
        if p.playername==playername.strip():
            row.players.remove(p)
            db.commit()
            return togame(row)
    raise HTTPException(status_code=400,detail="Player is not in this game")

@app.delete("/games/{gameid}",status_code=204)
def cancelgame(gameid: UUID, x_host_token: str | None=Header(default=None), db: Session=Depends(getdb)):
    row=findgame(db, gameid)
    checkhost(row, x_host_token)
    db.delete(row)
    db.commit()

@app.patch("/games/{gameid}",response_model=game)
def editgame(gameid: UUID, changes: updategame, x_host_token: str | None=Header(default=None), db: Session=Depends(getdb)):
    row=findgame(db, gameid, lock=True)
    checkhost(row, x_host_token)
    current=togame(row).model_dump(
        include={"sports","location","starttime","maxplayers","skilllevel","host","duration"})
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
    db.commit()
    return togame(row)

class sendmessage(BaseModel):
    author: str=Field(min_length=1, max_length=maxnamelength)
    text: str=Field(min_length=1, max_length=maxmessagelength)

class message(BaseModel):
    id: int
    author: str
    text: str
    sentat: datetime

def tomessage(row: messageRow) -> message:
    return message(id=row.id, author=row.author, text=row.text, sentat=timeToPacific(row.sentat))

@app.get("/games/{gameid}/messages", response_model=list[message])
def listmessages(gameid: UUID, db: Session=Depends(getdb)):
    row=findgame(db, gameid)
    results=[]
    for m in row.messages:
        results.append(tomessage(m))
    return results

@app.post("/games/{gameid}/messages", response_model=message, status_code=201)
def postmessage(gameid: UUID, body: sendmessage, db: Session=Depends(getdb)):
    row=findgame(db, gameid)
    author=body.author.strip()
    text=body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message cannot be blank")
    if author not in [p.playername for p in row.players]:
        raise HTTPException(status_code=403, detail="Only players in this game can chat")
    newmessage=messageRow(author=author, text=text)
    row.messages.append(newmessage)
    db.commit()
    return tomessage(newmessage)

@app.get("/locations",response_model=list[Location])
def listoflocations():
    return LOCATIONS

@app.get("/sports")
def sportsallowed():
    return maxplayers

@app.get("/players/{playername}/games", response_model=list[game])
def findplayer(playername: str, include_past: bool=False, db: Session=Depends(getdb)):
    query=(select(gameRow)
           .join(playerRow)
           .where(playerRow.playername==playername.strip())
           .order_by(gameRow.starttime))
    results=[]
    for row in db.scalars(query):
        g=togame(row)
        if not include_past and g.status=="ended":
            continue  # hide games that are over
        results.append(g)
    return results



