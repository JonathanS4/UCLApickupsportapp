import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, String, Integer, DateTime, ForeignKey, UniqueConstraint, Uuid, true
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base

class gameRow(Base):
    __tablename__="games"

    id: Mapped[uuid.UUID]=mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    sports: Mapped[str]=mapped_column(String(20), index=True)
    location: Mapped[str]=mapped_column(String(100), index=True)
    starttime: Mapped[datetime]=mapped_column(DateTime(timezone=True), index=True)
    maxplayers: Mapped[int]=mapped_column(Integer)
    skilllevel: Mapped[str]=mapped_column(String(20), default="all")
    host: Mapped[str]=mapped_column(String, nullable=False)
    duration: Mapped[int]=mapped_column(Integer, default=90, server_default="90")
    # "3v3", "5v5", "7v7" or "11v11" (empty for games made before formats were saved)
    format: Mapped[str | None]=mapped_column(String(10), nullable=True)

    players: Mapped[list["playerRow"]]=relationship(back_populates="game", cascade="all, delete-orphan", order_by="playerRow.id")
    messages: Mapped[list["messageRow"]]=relationship(back_populates="game", cascade="all, delete-orphan", order_by="messageRow.id")
    equipment: Mapped[list["equipmentRow"]]=relationship(back_populates="game", cascade="all, delete-orphan", order_by="equipmentRow.id")
    endorsements: Mapped[list["endorsementRow"]]=relationship(back_populates="game", cascade="all, delete-orphan", order_by="endorsementRow.id")


# Who is bringing what to a game. One row per claimed item; no row = nobody has it yet.
class equipmentRow(Base):
    __tablename__="game_equipment"
    __table_args__=(UniqueConstraint("game_id", "item"),)

    id: Mapped[int]=mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    item: Mapped[str]=mapped_column(String(20))       # "ball", "pinnies", "cones"
    claimedby: Mapped[str]=mapped_column(String(50))  # username

    game: Mapped[gameRow]=relationship(back_populates="equipment")


# A post-game shout-out from one player to a teammate ("Great Sportsmanship" or "Match MVP")
class endorsementRow(Base):
    __tablename__="endorsements"
    __table_args__=(UniqueConstraint("game_id", "giver", "receiver", "label"),)

    id: Mapped[int]=mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    giver: Mapped[str]=mapped_column(String(50), index=True)
    receiver: Mapped[str]=mapped_column(String(50), index=True)
    label: Mapped[str]=mapped_column(String(30))
    sentat: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    game: Mapped[gameRow]=relationship(back_populates="endorsements")


class playerRow(Base):
    __tablename__ = "game_participants"
    __table_args__=(UniqueConstraint("game_id", "playername"),)

    id: Mapped[int]=mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    playername: Mapped[str]=mapped_column(String(50))
    joined_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    game: Mapped[gameRow]=relationship(back_populates="players")


class messageRow(Base):
    __tablename__="game_messages"

    id: Mapped[int]=mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[uuid.UUID]=mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    author: Mapped[str]=mapped_column(String(50))
    text: Mapped[str]=mapped_column(String(500))
    sentat: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    game: Mapped[gameRow]=relationship(back_populates="messages")

class userRow(Base):
    __tablename__="users"

    id: Mapped[int]=mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str]=mapped_column(String(30))
    # lowercase copy so "Jonathan" and "jonathan" count as the same name
    usernamekey: Mapped[str]=mapped_column(String(30), unique=True, index=True)
    passwordhash: Mapped[str]=mapped_column(String(200))
    # UCLA email. Accounts made before emails existed have none and count as verified.
    email: Mapped[str | None]=mapped_column(String(120), nullable=True)
    # lowercase, with any +tag removed, so alan+2@g.ucla.edu is the same person as alan@g.ucla.edu
    emailkey: Mapped[str | None]=mapped_column(String(120), unique=True, index=True, nullable=True)
    emailverified: Mapped[bool]=mapped_column(Boolean, default=True, server_default=true())
    # the 6-digit code we emailed (only its hash is stored), when it expires, and how many guesses were used
    codehash: Mapped[str | None]=mapped_column(String(64), nullable=True)
    codeexpires: Mapped[datetime | None]=mapped_column(DateTime(timezone=True), nullable=True)
    codesentat: Mapped[datetime | None]=mapped_column(DateTime(timezone=True), nullable=True)
    # what shows on your player card (both optional, you set them yourself)
    position: Mapped[str | None]=mapped_column(String(10), nullable=True)
    classyear: Mapped[int | None]=mapped_column(Integer, nullable=True)
    codetries: Mapped[int]=mapped_column(Integer, default=0, server_default="0")
    createdat: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    sessions: Mapped[list["sessionRow"]]=relationship(back_populates="user", cascade="all, delete-orphan")


class sessionRow(Base):
    __tablename__="sessions"

    id: Mapped[int]=mapped_column(Integer, primary_key=True, autoincrement=True)
    # we only store a hash of the token, never the token itself
    tokenhash: Mapped[str]=mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int]=mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    createdat: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    user: Mapped[userRow]=relationship(back_populates="sessions")


# "How busy is it right now?" — a quick report from a student at the courts/field
class crowdreportRow(Base):
    __tablename__="crowd_reports"

    id: Mapped[int]=mapped_column(Integer, primary_key=True, autoincrement=True)
    location: Mapped[str]=mapped_column(String(20), index=True)   # location id, e.g. "wooden"
    crowd: Mapped[str]=mapped_column(String(10))                  # "open", "moderate" or "full"
    reporter: Mapped[str]=mapped_column(String(50))
    reportedat: Mapped[datetime]=mapped_column(DateTime(timezone=True), index=True, default=lambda: datetime.now(timezone.utc))

