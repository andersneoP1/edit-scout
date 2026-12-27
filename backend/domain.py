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


Availability = Literal["known", "absent", "unknown", "not_analyzed", "unavailable", "error"]
AnalysisStatus = Literal[
    "not_analyzed",
    "queued",
    "analyzing",
    "completed",
    "insufficient_data",
    "failed",
    "manual_review",
]


class PublicationAnalysis(Model):
    status: AnalysisStatus = "not_analyzed"
    origin: Literal["demo", "manual", "local_analysis"] | None = None
    editing: Percent | None = None
    filming: Percent | None = None
    completeness: Percent | None = None
    confidence: Percent | None = None
    user_rating: Quality | Literal["Отсутствует"] | None = None
    metrics: dict[str, Percent | None] = Field(default_factory=dict)


class Post(Model):
    title: str
    seconds: int | None = None
    views: int | None = None
    published: date | None = None
    analysis: PublicationAnalysis = Field(default_factory=PublicationAnalysis)


class Creator(Model):
    id: str
    name: str
    platform: Platform
    username: str | None = None
    avatar: int | None = None
    female: bool | None = None
    topic: Topic | None = None
    bio: str | None = None
    followers: int | None = None
    views: int | None = None
    last: date | None = None
    monthly: int | None = None
    format: Format | None = None
    language: Language | None = None
    product: str | None = None
    contact: str | None = None
    posts: list[Post] = Field(default_factory=list)
    filming: Percent | None = None
    subtitles: bool | None = None
    inserts: bool | None = None
    shorts: bool | None = None
    metrics: dict[str, Percent | None] = Field(default_factory=dict)
    availability: dict[str, Availability] = Field(default_factory=dict)

    def present(self, key: str) -> bool | None:
        if getattr(self, key) is not None:
            return True
        return False if self.availability.get(key) == "absent" else None


class State(Model):
    saved: bool = False
    favorite: bool = False
    excluded: bool = False
    viewed: bool = False
    status: Status = "Новый"
    note: str = Field("", max_length=4000)


class Analysis(Model):
    editing: Percent | None
    confidence: Percent | None
    status: AnalysisStatus = "not_analyzed"
    completeness: Percent | None = None
    strengths: list[str]
    weaknesses: list[str]
    services: list[str]
    verify: list[str]


class Match(Model):
    score: Percent | None
    priority: str
    factors: dict[str, Percent]
    reason: str


class Candidate(Model):
    creator: Creator
    state: State
    analysis: Analysis
    match: Match
