import os
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, String, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class BotRow(Base):
    __tablename__ = "bots"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    owner: Mapped[str] = mapped_column(String(40), default="")
    strategy: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "owner": self.owner,
            "strategy": self.strategy,
            "params": self.params,
            "created_at": self.created_at.isoformat(),
        }


class RoundRow(Base):
    __tablename__ = "rounds"

    id: Mapped[int] = mapped_column(primary_key=True)
    seed: Mapped[int]
    market_return_pct: Mapped[float]
    results: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    def summary(self) -> dict:
        ranked = [r for r in self.results if r["strategy"] != "buy_and_hold"]
        return {
            "id": self.id,
            "seed": self.seed,
            "market_return_pct": self.market_return_pct,
            "created_at": self.created_at.isoformat(),
            "bots": len(ranked),
            "winner": ranked[0]["name"] if ranked else None,
        }

    def to_dict(self) -> dict:
        return {**self.summary(), "results": self.results}


class DuplicateName(Exception):
    pass


engine = None


def init_db(url: str | None = None) -> None:
    global engine
    engine = create_engine(url or os.environ.get("DATABASE_URL", "sqlite:///arena.db"))
    Base.metadata.create_all(engine)


def reset_db() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def add_bot(name: str, owner: str, strategy: str, params: dict) -> dict:
    with Session(engine) as session:
        taken = session.scalar(select(BotRow).where(func.lower(BotRow.name) == name.lower()))
        if taken:
            raise DuplicateName(name)
        bot = BotRow(name=name, owner=owner, strategy=strategy, params=params)
        session.add(bot)
        session.commit()
        return bot.to_dict()


def list_bots() -> list[dict]:
    with Session(engine) as session:
        rows = session.scalars(select(BotRow).order_by(BotRow.created_at))
        return [row.to_dict() for row in rows]


def delete_bot(bot_id: int) -> bool:
    with Session(engine) as session:
        bot = session.get(BotRow, bot_id)
        if bot is None:
            return False
        session.delete(bot)
        session.commit()
        return True


def save_round(seed: int, market_return_pct: float, results: list[dict]) -> dict:
    with Session(engine) as session:
        row = RoundRow(seed=seed, market_return_pct=market_return_pct, results=results)
        session.add(row)
        session.commit()
        return row.summary()


def list_rounds(limit: int = 20) -> list[dict]:
    with Session(engine) as session:
        rows = session.scalars(select(RoundRow).order_by(RoundRow.id.desc()).limit(limit))
        return [row.summary() for row in rows]


def get_round(round_id: int) -> dict | None:
    with Session(engine) as session:
        row = session.get(RoundRow, round_id)
        return row.to_dict() if row else None
