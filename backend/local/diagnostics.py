"""Контрольные запросы без ключей, внешних адресов и пользовательских данных."""

import struct
import zlib
from functools import lru_cache
from typing import Literal

from pydantic import Field

from .ollama import LLMProvider, Structured
from .settings import AISettings


class Advice(Structured):
    advice: str = Field(min_length=8, max_length=350)


class Picture(Structured):
    left: str = Field(min_length=3, max_length=80)
    right: str = Field(min_length=3, max_length=80)


@lru_cache(maxsize=1)
def test_image(half: bool = False) -> bytes:
    """Синтетический PNG с двумя разными фигурами."""

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    scale = 2 if half else 1
    w, h = 384 // scale, 224 // scale
    rows = bytearray()
    for y in range(0, 224, scale):
        rows.append(0)
        for x in range(0, 384, scale):
            if (x - 96) ** 2 + (y - 112) ** 2 <= 60**2:
                rows.extend((36, 90, 230))
            elif 228 <= x < 348 and 52 <= y < 172:
                rows.extend((247, 120, 18))
            else:
                rows.extend((245, 246, 250))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


async def diagnose(provider: LLMProvider, settings: AISettings, kind: Literal["text", "image"]):
    if kind == "image":
        return await provider.generate(
            settings,
            "Назови по-русски цвет и форму каждой из двух фигур на картинке. В left укажи фигуру слева, в right — справа. Только цвет и форма.",
            Picture,
            image=test_image(settings.profile == "eco"),
            limit=100,
        )
    return await provider.generate(
        settings,
        "Дай один конкретный совет монтажёру о том, что уточнить у заказчика до монтажа интервью. В поле advice напиши одно короткое предложение по-русски.",
        Advice,
        limit=168,
    )
