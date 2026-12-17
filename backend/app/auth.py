# Sign up, log in, log out, and "who is making this request?"
#
# How it works:
# 1. Sign up / log in -> the server makes a long random token and gives it to the browser.
# 2. The browser sends it back on every request in a header:  Authorization: Bearer <token>
# 3. currentuser() looks the token up and returns the user, or a 401 if it's missing/wrong.
# Passwords and tokens are only ever stored as hashes, so a leaked database doesn't leak them.

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import getdb
from app.models import sessionRow, userRow

router = APIRouter(prefix="/auth", tags=["auth"])

SESSIONDAYS = 30  # how long a login lasts
USERNAMEPATTERN = re.compile(r"^[A-Za-z0-9 ._-]{3,30}$")


# ---------- passwords ----------

def hashpassword(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def checkpassword(password: str, stored: str) -> bool:
    try:
        _, salthex, digesthex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salthex), n=2**14, r=8, p=1)
    return secrets.compare_digest(digest.hex(), digesthex)


# ---------- sessions ----------

def hashtoken(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def startsession(db: Session, user: userRow) -> str:
    token = secrets.token_urlsafe(32)
    user.sessions.append(sessionRow(tokenhash=hashtoken(token)))
    db.commit()
    return token


def tokenfromheader(authorization: str | None) -> str | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return authorization.removeprefix("Bearer ").strip() or None


def currentuser(authorization: str | None = Header(default=None), db: Session = Depends(getdb)) -> userRow:
    token = tokenfromheader(authorization)
    if token is None:
        raise HTTPException(status_code=401, detail="Please log in")
    session = db.scalar(select(sessionRow).where(sessionRow.tokenhash == hashtoken(token)))
    if session is None:
        raise HTTPException(status_code=401, detail="Please log in again")
    created = session.createdat
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - created > timedelta(days=SESSIONDAYS):
        db.delete(session)
        db.commit()
        raise HTTPException(status_code=401, detail="Your login expired, please log in again")
    return session.user


# ---------- endpoints ----------

class credentials(BaseModel):
    username: str = Field(min_length=1, max_length=30)
    password: str = Field(min_length=1, max_length=128)


class loggedin(BaseModel):
    username: str
    token: str


class me(BaseModel):
    username: str


@router.post("/signup", response_model=loggedin, status_code=201)
def signup(body: credentials, db: Session = Depends(getdb)):
    username = body.username.strip()
    if not USERNAMEPATTERN.match(username):
        raise HTTPException(status_code=422, detail="Username must be 3-30 characters: letters, numbers, spaces, . _ -")
    if len(body.password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")
    key = username.lower()
    if db.scalar(select(userRow).where(userRow.usernamekey == key)) is not None:
        raise HTTPException(status_code=409, detail="That username is taken")
    user = userRow(username=username, usernamekey=key, passwordhash=hashpassword(body.password))
    db.add(user)
    db.commit()
    return loggedin(username=user.username, token=startsession(db, user))


@router.post("/login", response_model=loggedin)
def login(body: credentials, db: Session = Depends(getdb)):
    user = db.scalar(select(userRow).where(userRow.usernamekey == body.username.strip().lower()))
    # Same message either way, so nobody can find out which usernames exist
    if user is None or not checkpassword(body.password, user.passwordhash):
        raise HTTPException(status_code=401, detail="Wrong username or password")
    return loggedin(username=user.username, token=startsession(db, user))


@router.get("/me", response_model=me)
def whoami(user: userRow = Depends(currentuser)):
    return me(username=user.username)


@router.post("/logout", status_code=204)
def logout(authorization: str | None = Header(default=None), db: Session = Depends(getdb)):
    token = tokenfromheader(authorization)
    if token:
        session = db.scalar(select(sessionRow).where(sessionRow.tokenhash == hashtoken(token)))
        if session is not None:
            db.delete(session)
            db.commit()
