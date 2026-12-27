"""Проекция публичных полей. Место и принадлежность ролика определяет search.list."""

from datetime import date
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, Field, ValidationError, model_validator

from ..domain import Model
from .quota import LiveError, Mode
from .youtube import Cost, YouTubeApiClient


class Options(Model):
    order: Literal["relevance", "date", "rating", "title", "viewCount"] = "relevance"
    publishedAfter: date | None = None
    publishedBefore: date | None = None
    relevanceLanguage: str = Field("ru", pattern=r"^(?:[a-z]{2}|zh-(?:Hans|Hant))$")
    regionCode: str | None = Field(None, pattern="^[A-Z]{2}$")
    videoDuration: Literal["any", "short", "medium", "long"] = "any"
    maxResults: int = Field(10, ge=1, le=50)

    @model_validator(mode="after")
    def dates(self) -> Self:
        if (
            self.publishedBefore
            and self.publishedAfter
            and self.publishedBefore <= self.publishedAfter
        ):
            raise ValueError("Некорректный период")
        return self

    def params(self):
        data = self.model_dump(mode="json", exclude_none=True)
        for name in ("publishedAfter", "publishedBefore"):
            if name in data:
                data[name] += "T00:00:00Z"
        return data


Id = Annotated[str, Field(pattern="^[A-Za-z0-9_-]{1,128}$")]
Metric = Annotated[str, Field(pattern=r"^[0-9]{1,20}$")]


class Thumb(BaseModel):
    url: str


class Snippet(BaseModel):
    title: str
    description: str | None = None
    publishedAt: AwareDatetime | None = None
    channelTitle: str | None = None
    channelId: Id | None = None
    customUrl: str | None = None
    thumbnails: dict[str, Thumb] = Field(default_factory=dict)

    def image(self):
        for size in ("medium", "high", "default", "standard", "maxres"):
            if size in self.thumbnails:
                url = self.thumbnails[size].url
                parts = urlsplit(url)
                if (
                    parts.scheme == "https"
                    and parts.netloc.endswith(
                        (".ytimg.com", ".ggpht.com", ".googleusercontent.com")
                    )
                    and not parts.username
                ):
                    return url
        return None


class VideoId(BaseModel):
    videoId: Id


class Hit(BaseModel):
    id: VideoId
    snippet: Snippet


class Page(BaseModel):
    items: list[Hit] = Field(max_length=50)
    nextPageToken: str | None = Field(None, max_length=4096)


class Statistics(BaseModel):
    viewCount: Metric | None = None
    subscriberCount: Metric | None = None
    hiddenSubscriberCount: bool | None = None


class Status(BaseModel):
    embeddable: bool | None = None


class Details(BaseModel):
    duration: str | None = None


class Video(BaseModel):
    id: Id
    snippet: Snippet
    status: Status = Field(default_factory=Status)
    statistics: Statistics = Field(default_factory=Statistics)
    contentDetails: Details = Field(default_factory=Details)


class Channel(BaseModel):
    id: Id
    snippet: Snippet
    statistics: Statistics = Field(default_factory=Statistics)


def present(hit: Hit, video: Video | None, channels: dict[str, Channel]):
    original = hit.snippet
    snippet = video.snippet if video else original
    cid = snippet.channelId or original.channelId
    channel = channels.get(cid) if cid else None
    hidden = channel.statistics.hiddenSubscriberCount if channel else None
    published = snippet.publishedAt or original.publishedAt
    return {
        "video": hit.id.videoId,
        "title": snippet.title,
        "description": snippet.description,
        "published": published.isoformat() if published else None,
        "thumbnail": snippet.image() or original.image(),
        "available": video is not None,
        "views": video.statistics.viewCount if video else None,
        "duration": video.contentDetails.duration if video else None,
        "embed": video.status.embeddable if video else None,
        "channel": cid,
        "name": channel.snippet.title if channel else snippet.channelTitle or original.channelTitle,
        "handle": channel.snippet.customUrl if channel else None,
        "avatar": channel.snippet.image() if channel else None,
        "subscribers": channel.statistics.subscriberCount if channel and not hidden else None,
        "hidden": hidden,
    }


SNIPPET = "snippet(title,description,publishedAt,channelId,channelTitle,thumbnails)"


class YouTubeProvider:
    def __init__(self, client: YouTubeApiClient):
        self.client = client

    async def page(
        self,
        query: str,
        options: Options,
        key: str,
        mode: Mode,
        cost: Cost,
        auto_limit: int,
        token: str | None = None,
    ):
        async def fetch(method, **params):
            return await self.client.call(method, params, key, mode, cost, auto_limit)

        try:
            params = {
                "part": "snippet",
                "q": query,
                "type": "video",
                "fields": f"nextPageToken,items(id/videoId,{SNIPPET})",
                **options.params(),
            }
            if token:
                params["pageToken"] = token
            page = Page.model_validate(await fetch("search", **params))
            ids = list(dict.fromkeys(hit.id.videoId for hit in page.items))
            videos = {}
            channels = {}
            if ids:
                data = await fetch(
                    "videos",
                    part="snippet,statistics,status,contentDetails",
                    id=",".join(ids),
                    fields=f"items(id,{SNIPPET},statistics/viewCount,status/embeddable,contentDetails/duration)",
                )
                videos = {v.id: v for v in map(Video.model_validate, data["items"]) if v.id in ids}
            authors = dict.fromkeys(
                (videos[h.id.videoId].snippet.channelId if h.id.videoId in videos else None)
                or h.snippet.channelId
                for h in page.items
            )
            authors.pop(None, None)
            if authors:
                data = await fetch(
                    "channels",
                    part="snippet,statistics",
                    id=",".join(authors),
                    fields="items(id,snippet(title,customUrl,thumbnails),statistics(subscriberCount,hiddenSubscriberCount))",
                )
                channels = {
                    c.id: c for c in map(Channel.model_validate, data["items"]) if c.id in authors
                }
            return {
                "query": query,
                "items": [present(h, videos.get(h.id.videoId), channels) for h in page.items],
                "token": page.nextPageToken,
            }
        except (ValidationError, ValueError):
            raise LiveError("response") from None
