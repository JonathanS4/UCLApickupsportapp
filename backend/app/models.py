import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Integer, DateTime, ForeignKey, UniqueConstraint, Uuid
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
    hosttokenhash: Mapped[str | None]=mapped_column(String(64), nullable=True)

    players: Mapped[list["playerRow"]]=relationship(back_populates="game", cascade="all, delete-orphan", order_by="playerRow.id")
    messages: Mapped[list["messageRow"]]=relationship(back_populates="game", cascade="all, delete-orphan", order_by="messageRow.id")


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