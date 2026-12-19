# Sign up, log in, log out, and "who is making this request?"
#
# How it works:
# 1. Sign up / log in -> the server makes a long random token and gives it to the browser.
# 2. The browser sends it back on every request in a header:  Authorization: Bearer <token>
# 3. currentuser() looks the token up and returns the user, or a 401 if it's missing/wrong.
# Passwords and tokens are only ever stored as hashes, so a leaked database doesn't leak them.
#
# Forgot your password? /auth/forgot emails a code and /auth/reset swaps it for a new password.
#
# Signing up needs a UCLA email: signup emails a 6-digit code, and /auth/verify swaps the code for the
# token. Nobody gets a token (or can log in) before verifying.

import hashlib
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import getdb
from app.mailer import sendresetcode, sendverification
from app.models import sessionRow, userRow
from app.ratelimit import clientip, limiter

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("uvicorn.error")

SESSIONDAYS = 30  # how long a login lasts
USERNAMEPATTERN = re.compile(r"^[A-Za-z0-9 ._-]{3,30}$")
ALLOWEDDOMAINS = [d.strip().lower() for d in os.getenv("ALLOWED_EMAIL_DOMAINS", "ucla.edu,g.ucla.edu").split(",") if d.strip()]
EMAILPATTERN = re.compile(r"^[a-z0-9._%+-]+@([a-z0-9-]+(?:\.[a-z0-9-]+)+)$")
CODEMINUTES = 15  # how long an emailed code works
MAXCODETRIES = 5  # wrong guesses allowed before the code is dead
RESENDSECONDS = 60  # minimum time between emails to the same address

# Rate limits. The per-address ones are generous on purpose: a whole dorm or lecture hall can share
# one campus Wi-Fi address. The real protection against guessing passwords is the per-username limit.
SIGNUPSPERHOUR = 30
CODEREQUESTSPERHOUR = 30
VERIFIESPER15MIN = 100
LOGINSPER5MIN = 100
FAILEDLOGINSPER15MIN = 10  # wrong passwords for one username, from anywhere


# ---------- emails and codes ----------

def cleanemail(raw: str) -> tuple[str, str]:
    """Returns (email, emailkey), or a 422 if it isn't a UCLA address."""
    email = raw.strip().lower()
    match = EMAILPATTERN.match(email)
    if not match or match.group(1) not in ALLOWEDDOMAINS:
        raise HTTPException(status_code=422, detail="Use your UCLA email (ending in @ucla.edu or @g.ucla.edu)")
    local, domain = email.split("@")
    return email, f"{local.split('+')[0]}@{domain}"


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def hashcode(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def clearcode(user: userRow) -> None:
    user.codehash = user.codeexpires = user.codesentat = None
    user.codetries = 0


# Raises 400 unless `code` is the user's current, unexpired code and they still have guesses left.
# Every guess is counted, right or wrong.
def checkcode(db: Session, user: userRow, code: str) -> None:
    bad = HTTPException(status_code=400, detail="That code is wrong or expired. Ask for a new one")
    if user.codehash is None or user.codeexpires is None:
        raise bad
    if datetime.now(timezone.utc) > aware(user.codeexpires) or user.codetries >= MAXCODETRIES:
        raise bad
    user.codetries += 1
    if not secrets.compare_digest(hashcode(code.strip()), user.codehash):
        db.commit()
        raise bad


def issuecode(user: userRow) -> str:
    code = f"{secrets.randbelow(10**6):06d}"
    now = datetime.now(timezone.utc)
    user.codehash = hashcode(code)
    user.codesentat = now
    user.codeexpires = now + timedelta(minutes=CODEMINUTES)
    user.codetries = 0
    return code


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


class signupbody(credentials):
    email: str = Field(min_length=3, max_length=120)


class verifybody(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    code: str = Field(min_length=1, max_length=10)


class resendbody(BaseModel):
    email: str = Field(min_length=3, max_length=120)


class forgotbody(BaseModel):
    email: str = Field(min_length=3, max_length=120)


class resetbody(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    code: str = Field(min_length=1, max_length=10)
    password: str = Field(min_length=1, max_length=128)


class loggedin(BaseModel):
    username: str
    token: str


class codesent(BaseModel):
    username: str
    email: str
    needsverification: bool = True


class me(BaseModel):
    username: str


@router.post("/signup", response_model=codesent, status_code=201)
def signup(body: signupbody, request: Request, db: Session = Depends(getdb)):
    limiter.hit(f"signup:{clientip(request)}", SIGNUPSPERHOUR, 3600)
    username = body.username.strip()
    if not USERNAMEPATTERN.match(username):
        raise HTTPException(status_code=422, detail="Username must be 3-30 characters: letters, numbers, spaces, . _ -")
    if len(body.password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")
    email, emailkey = cleanemail(body.email)
    usernamekey = username.lower()
    clashes = db.scalars(select(userRow).where(or_(userRow.usernamekey == usernamekey, userRow.emailkey == emailkey))).all()
    for other in clashes:
        if other.emailverified:
            if other.usernamekey == usernamekey:
                raise HTTPException(status_code=409, detail="That username is taken")
            raise HTTPException(status_code=409, detail="There's already an account with that email")
    # Anything left is a signup nobody finished. It never had a login, so it's safe to replace,
    # but not too fast: otherwise this endpoint could be used to spam someone's inbox.
    now = datetime.now(timezone.utc)
    for other in clashes:
        if other.emailkey == emailkey and other.codesentat and now - aware(other.codesentat) < timedelta(seconds=RESENDSECONDS):
            raise HTTPException(status_code=429, detail="We just emailed that address. Wait a minute, then try again")
    for other in clashes:
        db.delete(other)
    db.flush()
    user = userRow(username=username, usernamekey=usernamekey, passwordhash=hashpassword(body.password),
                   email=email, emailkey=emailkey, emailverified=False)
    code = issuecode(user)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="That username or email was just taken")
    try:
        sendverification(email, code)
    except Exception:
        raise HTTPException(status_code=503, detail="Couldn't send the email. Try again in a minute")
    return codesent(username=user.username, email=email)


@router.post("/verify", response_model=loggedin)
def verify(body: verifybody, request: Request, db: Session = Depends(getdb)):
    limiter.hit(f"verify:{clientip(request)}", VERIFIESPER15MIN, 900)
    _, emailkey = cleanemail(body.email)
    user = db.scalar(select(userRow).where(userRow.emailkey == emailkey))
    if user is None or user.emailverified:
        raise HTTPException(status_code=400, detail="That code is wrong or expired. Ask for a new one")
    checkcode(db, user, body.code)
    user.emailverified = True
    clearcode(user)
    db.commit()
    return loggedin(username=user.username, token=startsession(db, user))


@router.post("/resend", status_code=204)
def resend(body: resendbody, request: Request, db: Session = Depends(getdb)):
    limiter.hit(f"codes:{clientip(request)}", CODEREQUESTSPERHOUR, 3600)
    _, emailkey = cleanemail(body.email)
    user = db.scalar(select(userRow).where(userRow.emailkey == emailkey))
    # Always answers the same way, so this can't be used to find out who has an account
    if user is None or user.emailverified:
        return
    if user.codesentat and datetime.now(timezone.utc) - aware(user.codesentat) < timedelta(seconds=RESENDSECONDS):
        return
    code = issuecode(user)
    db.commit()
    try:
        sendverification(user.email, code)
    except Exception:
        raise HTTPException(status_code=503, detail="Couldn't send the email. Try again in a minute")


@router.post("/forgot", status_code=204)
def forgot(body: forgotbody, request: Request, db: Session = Depends(getdb)):
    limiter.hit(f"codes:{clientip(request)}", CODEREQUESTSPERHOUR, 3600)
    _, emailkey = cleanemail(body.email)
    user = db.scalar(select(userRow).where(userRow.emailkey == emailkey))
    # Always answers the same way, so this can't be used to find out who has an account
    if user is None or not user.emailverified:
        return
    if user.codesentat and datetime.now(timezone.utc) - aware(user.codesentat) < timedelta(seconds=RESENDSECONDS):
        return
    code = issuecode(user)
    db.commit()
    try:
        sendresetcode(user.email, code)
    except Exception:
        # Not reported to the caller (that would reveal the account exists), so leave a trace for us
        log.exception("Couldn't send a password reset email")


@router.post("/reset", response_model=loggedin)
def reset(body: resetbody, request: Request, db: Session = Depends(getdb)):
    limiter.hit(f"verify:{clientip(request)}", VERIFIESPER15MIN, 900)
    _, emailkey = cleanemail(body.email)
    if len(body.password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")
    user = db.scalar(select(userRow).where(userRow.emailkey == emailkey))
    if user is None or not user.emailverified:
        raise HTTPException(status_code=400, detail="That code is wrong or expired. Ask for a new one")
    checkcode(db, user, body.code)
    user.passwordhash = hashpassword(body.password)
    clearcode(user)
    user.sessions.clear()  # log out every device, in case someone else had the old password
    db.commit()
    limiter.forget(f"failedlogin:{user.usernamekey}")  # they've proven who they are, so lift any lockout
    return loggedin(username=user.username, token=startsession(db, user))


@router.post("/login", response_model=loggedin)
def login(body: credentials, request: Request, db: Session = Depends(getdb)):
    limiter.hit(f"login:{clientip(request)}", LOGINSPER5MIN, 300)
    usernamekey = body.username.strip().lower()
    failures = f"failedlogin:{usernamekey}"
    limiter.check(failures, FAILEDLOGINSPER15MIN, 900)
    user = db.scalar(select(userRow).where(userRow.usernamekey == usernamekey))
    # Same message either way, so nobody can find out which usernames exist
    if user is None or not checkpassword(body.password, user.passwordhash):
        limiter.record(failures, 900)  # counted even for usernames that don't exist
        raise HTTPException(status_code=401, detail="Wrong username or password")
    if not user.emailverified:
        # They proved the password, so it's fine to say which email to check
        raise HTTPException(status_code=403, detail={"message": "Verify your email first", "email": user.email})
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
