from datetime import date
from pathlib import Path

from sqlalchemy import JSON, String, create_engine, delete, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .domain import Creator, Settings, State
from .fixtures.provider import enrich_demo
from .ports import SocialProvider


class Base(DeclarativeBase):
    pass


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[str] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    state: Mapped[dict] = mapped_column(JSON)


class Preferences(Base):
    __tablename__ = "preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)


class Preset(Base):
    __tablename__ = "presets"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    filters: Mapped[dict] = mapped_column(JSON)


class History(Base):
    __tablename__ = "history"
    id: Mapped[int] = mapped_column(primary_key=True)
    created: Mapped[str]
    filters: Mapped[dict] = mapped_column(JSON)
    count: Mapped[int]
    duration: Mapped[int]


class SqlCandidates:
    def __init__(self, session: Session):
        self.session = session

    def all(self) -> list[tuple[Creator, State]]:
        return [
            (Creator.model_validate(p.data), State.model_validate(p.state))
            for p in self.session.scalars(select(Profile).order_by(Profile.id))
        ]

    def save(self, updates: dict[str, State]) -> None:
        for key, state in updates.items():
            row = self.session.get(Profile, key)
            if row is None:
                raise KeyError(key)
            row.state = state.model_dump()


def seed(session: Session, provider: SocialProvider):
    session.add(Preferences(id=1, data=Settings().model_dump(mode="json")))
    session.add_all(
        Profile(id=c.id, data=c.model_dump(mode="json"), state=State().model_dump())
        for c in provider.creators(date.today())
    )


def reset(session: Session, provider: SocialProvider):
    for table in [Profile, Preferences, Preset, History]:
        session.execute(delete(table))
    seed(session, provider)


def initialize(path: Path, provider: SocialProvider):
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        "sqlite:///" + path.as_posix(), connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        if not session.get(Preferences, 1):
            seed(session, provider)
        if session.connection().exec_driver_sql("PRAGMA user_version").scalar_one() == 0:
            for profile in session.scalars(select(Profile)):
                if profile.id.startswith("demo-"):
                    creator = Creator.model_validate(profile.data)
                    enrich_demo(creator)
                    profile.data = creator.model_dump(mode="json")
            session.connection().exec_driver_sql("PRAGMA user_version=1")
    return engine
