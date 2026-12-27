from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Percent = Annotated[int, Field(ge=0, le=100)]
Count = Annotated[int, Field(ge=0, le=10**10)]
Platform = Literal["Instagram", "YouTube"]
Topic = Literal[
    "Бизнес",
    "Психология",
    "Недвижимость",
    "Маркетинг",
    "Финансы",
    "Фитнес",
    "Образование",
    "IT",
    "Автомобили",
    "Медицина",
    "Юриспруденция",
    "Другое",
]
Format = Literal["Говорящая голова", "Интервью", "Подкаст", "Образовательный ролик", "Влог"]
Language = Literal["Русский", "Английский", "Казахский"]
Quality = Literal["Низкое", "Среднее", "Высокое"]
Status = Literal["Новый", "Просмотрен", "Подходит", "Не подходит"]
View = Literal["cards", "table"]
Sort = Literal["score", "followers", "views", "recent", "editing", "name"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Weights(Model):
    potential: Percent = 35
    format: Percent = 20
    frequency: Percent = 15
    shorts: Percent = 15
    product: Percent = 10
    contact: Percent = 5

    @model_validator(mode="after")
    def total(self) -> Self:
        if sum(self.model_dump().values()) != 100:
            raise ValueError("Сумма весов должна быть равна 100")
        return self


class Filters(Model):
    query: str = Field("", max_length=150)
    platform: Platform | None = None
    instagram: Percent = 60
    min_followers: Count | None = 1000
    max_followers: Count | None = 100000
    min_views: Count | None = None
    max_views: Count | None = None
    language: Language | None = None
    topic: Topic | None = None
    days: int | None = Field(None, ge=1, le=3650)
    since: date | None = None
    monthly: int | None = Field(None, ge=1, le=100)
    format: Format | None = None
    editing: Quality | None = None
    filming: Quality | None = None
    subtitles: bool | None = None
    inserts: bool | None = None
    shorts: bool | None = None
    product: bool | None = None
    contact: bool | None = None
    min_score: Percent = 0
    limit: int = Field(30, ge=1, le=150)
    unseen: bool = False

    @model_validator(mode="after")
    def bounds(self) -> Self:
        for low, high in [
            (self.min_followers, self.max_followers),
            (self.min_views, self.max_views),
        ]:
            if low is not None and high is not None and low > high:
                raise ValueError("Минимум больше максимума")
        return self


class Settings(Model):
    filters: Filters = Field(default_factory=Filters)
    weights: Weights = Field(default_factory=Weights)
    view: View = "cards"
    sort: Sort = "score"


class Post(Model):
    title: str
    seconds: int
    views: int
    published: date


class Creator(Model):
    id: str
    name: str
    username: str
    avatar: int
    female: bool
    platform: Platform
    topic: Topic
    bio: str
    followers: int
    views: int
    last: date
    monthly: int
    format: Format
    language: Language
    product: str | None
    contact: str | None
    posts: list[Post]
    filming: Percent
    subtitles: bool
    inserts: bool
    shorts: bool
    metrics: dict[str, Percent | None]


class State(Model):
    saved: bool = False
    favorite: bool = False
    excluded: bool = False
    viewed: bool = False
    status: Status = "Новый"
    note: str = Field("", max_length=4000)


class Analysis(Model):
    editing: Percent
    confidence: Percent
    strengths: list[str]
    weaknesses: list[str]
    services: list[str]
    verify: list[str]


class Match(Model):
    score: Percent
    priority: str
    factors: dict[str, Percent]
    reason: str


class Candidate(Model):
    creator: Creator
    state: State
    analysis: Analysis
    match: Match
