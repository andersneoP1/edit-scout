import asyncio
import logging
from dataclasses import dataclass
from typing import Literal

import httpx2 as http

from .quota import LiveError, Mode, QuotaManager

Method = Literal["search", "channels", "videos", "i18nLanguages"]


@dataclass
class Cost:
    search: int = 0
    other: int = 0
    job: str | None = None
    cycle_limit: int | None = None

    def snapshot(self):
        return {"search": self.search, "other": self.other}


def error_status(status: int, error: dict) -> str:
    reasons = {
        str(e.get("reason", "")).lower()
        for group in ("details", "errors")
        for e in (error[group] if isinstance(error.get(group), list) else [])
        if isinstance(e, dict)
    }
    if (
        reasons & {"keyinvalid", "api_key_invalid", "api_key_expired", "api_key_not_found"}
        or status == 401
    ):
        return "invalid"
    if reasons & {"accessnotconfigured", "service_disabled"}:
        return "inactive"
    if reasons & {"quotaexceeded", "dailylimitexceeded", "quota_exceeded", "daily_limit_exceeded"}:
        return "quota"
    if status == 429 or reasons & {
        "ratelimitexceeded",
        "userratelimitexceeded",
        "rate_limit_exceeded",
    }:
        return "rate"
    if status == 403:
        return "restricted"
    if status >= 500 or status == 408:
        return "network"
    return "parameters" if status == 400 else "response"


class YouTubeApiClient:
    def __init__(self, quota: QuotaManager, transport=None, backoff: float = 0.4):
        self.quota = quota
        self.backoff = backoff
        # Don't log query parameters, headers or response bodies.
        for name in ("httpx", "httpx2", "httpcore", "httpcore2"):
            logging.getLogger(name).setLevel(logging.WARNING)
        self.http = http.AsyncClient(
            base_url="https://youtube.googleapis.com/youtube/v3/",
            timeout=http.Timeout(12, connect=5),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    async def close(self):
        await self.http.aclose()

    async def call(
        self,
        method: Method,
        params: dict,
        key: str,
        mode: Mode = "manual",
        cost: Cost | None = None,
        auto_limit: int = 45,
    ):
        if not key:
            raise LiveError("missing")
        if not key.isascii() or not all(ch.isalnum() or ch in "_-" for ch in key):
            raise LiveError("invalid")
        if method not in ("search", "videos", "channels", "i18nLanguages"):
            raise LiveError("parameters")
        for attempt in range(3):
            if (
                method == "search"
                and cost
                and cost.cycle_limit is not None
                and cost.search >= cost.cycle_limit
            ):
                raise LiveError("cycle")
            self.quota.consume(method, mode, auto_limit, cost.job if cost else None)
            if cost is not None:
                if method == "search":
                    cost.search += 1
                else:
                    cost.other += 1
            try:
                async with asyncio.timeout(18):
                    response = await self.http.get(
                        method, params=params, headers={"X-Goog-Api-Key": key}
                    )
            except (http.HTTPError, TimeoutError):
                code = "network"
            else:
                try:
                    body = response.json()
                except ValueError:
                    body = None
                if response.status_code == 200:
                    if (
                        not isinstance(body, dict)
                        or not isinstance(body.get("items"), list)
                        or not all(isinstance(i, dict) for i in body["items"])
                    ):
                        raise LiveError("response")
                    return body
                error = body.get("error") if isinstance(body, dict) else None
                code = error_status(response.status_code, error if isinstance(error, dict) else {})
                if code == "quota":
                    self.quota.block(method)
            if code not in {"network", "rate"} or attempt == 2:
                raise LiveError(code)
            await asyncio.sleep(self.backoff * 2**attempt)
        raise LiveError("network")

    async def test(self, key: str):
        response = await self.call("i18nLanguages", {"part": "id", "fields": "items(id)"}, key)
        if not response["items"] or not all(
            isinstance(i.get("id"), str) for i in response["items"]
        ):
            raise LiveError("response")
