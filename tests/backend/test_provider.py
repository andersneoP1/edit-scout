import asyncio

import pytest
from pydantic import ValidationError

from backend.live.provider import Options, PageDetails, YouTubeProvider
from backend.live.quota import LiveError
from backend.live.youtube import Cost


class Client:
    def __init__(self, items):
        self.items = items
        self.calls = []

    async def call(self, method, params, *args):
        self.calls.append((method, params))
        if method == "search":
            return {"items": self.items, "nextPageToken": "next"}
        if method == "videos":
            return {
                "items": [
                    {
                        "id": "v2",
                        "snippet": {"title": "Детали", "channelId": "a"},
                        "statistics": {"viewCount": "0"},
                        "status": {"embeddable": False},
                    },
                    {
                        "id": "v1",
                        "snippet": {
                            "title": "Первый",
                            "channelId": "a",
                            "description": "Текст",
                            "thumbnails": {"high": {"url": "https://i.ytimg.com/one"}},
                        },
                        "contentDetails": {"duration": "PT44S"},
                    },
                ]
            }
        return {
            "items": [
                {
                    "id": "a",
                    "snippet": {
                        "title": "Автор",
                        "customUrl": "@author",
                        "thumbnails": {"default": {"url": "https://ytimg.com.example.com/test"}},
                    },
                    "statistics": {"hiddenSubscriberCount": True, "subscriberCount": "321"},
                }
            ]
        }


def run(c):
    return asyncio.run(
        YouTubeProvider(c).page(
            "разбор", Options(publishedAfter="2024-01-01"), "test", "manual", Cost(), 45, "second"
        )
    )


def test_batch_order_visibility_and_removed():
    c = Client(
        [
            {
                "id": {"videoId": v},
                "snippet": {
                    "title": "Из поиска",
                    "channelId": a,
                    "publishedAt": "2023-12-15T01:00:00Z",
                },
            }
            for v, a in (("v1", "a"), ("gone", "b"), ("v2", "a"))
        ]
    )
    out = run(c)
    assert [method for method, _ in c.calls] == ["search", "videos", "channels"]
    assert all("fields" in p for _, p in c.calls)
    params = c.calls[0][1]
    assert params["pageToken"] == "second" and params["publishedAfter"] == "2024-01-01T00:00:00Z"
    assert (
        params["relevanceLanguage"] == "ru"
        and "regionCode" not in params
        and params["type"] == "video"
    )
    assert c.calls[1][1]["id"] == "v1,gone,v2" and c.calls[2][1]["id"] == "a,b"
    a, b, d = out["items"]
    assert a["title"] == "Первый" and a["thumbnail"] == "https://i.ytimg.com/one"
    assert a["subscribers"] is None and a["hidden"] and a["avatar"] is None and a["views"] is None
    assert b["title"] == "Из поиска" and not b["available"] and b["embed"] is None
    assert d["views"] == "0" and d["embed"] is False and out["token"] == "next"


def test_empty_and_malformed():
    c = Client([])
    assert not run(c)["items"] and len(c.calls) == 1
    for bad in (
        {},
        {"id": {"videoId": "../url"}, "snippet": {"title": "ok"}},
        {"id": {"videoId": "v"}, "snippet": None},
    ):
        with pytest.raises(LiveError, match="response"):
            run(Client([bad]))


def test_partial_overlap_keeps_order_and_only_loads_missing_details():
    def hit(identifier):
        return {"id": {"videoId": identifier}, "snippet": {"title": identifier}}

    client = Client([hit("gone"), hit("v1")])
    provider = YouTubeProvider(client)
    details = PageDetails()

    async def two_pages():
        for q in ("опыт", "ошибки"):
            page = await provider.page(q, Options(), "test", "topic", Cost(), 10, details=details)
            client.items = [hit("v2"), hit("v1"), hit("gone"), hit("v2")]
        return page

    page = asyncio.run(two_pages())
    assert [i["video"] for i in page["items"]] == ["v2", "v1", "gone", "v2"]
    assert [m for m, _ in client.calls] == ["search", "videos", "channels", "search", "videos"]
    assert client.calls[-1][1]["id"] == "v2"
    assert "madeForKids" in client.calls[-1][1]["fields"]
    assert page["items"][2]["madeForKids"] is None


@pytest.mark.parametrize(
    "values",
    [
        {"regionCode": "RUS"},
        {"publishedAfter": "2026-02-03", "publishedBefore": "2026-02-01"},
        {"maxResults": 51},
        {"pageToken": "bad"},
    ],
)
def test_parameters(values):
    with pytest.raises(ValidationError):
        Options(**values)
