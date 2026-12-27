"""Реальная локальная проверка на шести темах без обращения к YouTube."""

import argparse
import asyncio

from backend.local.ollama import LocalError, OllamaProvider
from backend.local.queries import QueryRequest, generate_queries
from backend.local.settings import AISettings
from scripts.check_ollama import gpu

TOPICS = [
    (
        "Предпринимательство",
        "Хочу найти предпринимателей, которые рассказывают о своём небольшом бизнесе и делятся собственным опытом.",
    ),
    ("Недвижимость", "Риелтор разбирает ошибки при покупке квартиры."),
    ("Психология", "Практикующий психолог объясняет, как отстаивать свои границы."),
    ("Фитнес", "Тренер показывает домашние тренировки для новичков."),
    ("Маркетплейсы", "Продавцы обсуждают первый запуск товара и возвраты."),
    ("Образование", "Педагоги делятся опытом создания онлайн-уроков."),
]


async def main(count, context):
    service = OllamaProvider()
    settings = AISettings(enabled=True, context=context)
    try:
        for index, (topic, description) in enumerate(TOPICS):
            spec = QueryRequest(
                topic=topic,
                count=count,
                description=description,
                exclude=["купить курс", "вебинар"],
                intent="Объяснение" if index in (1, 2, 3) else "Личный опыт",
            )
            reading = await asyncio.to_thread(gpu)
            if reading and reading[2] >= 80:
                raise LocalError("Тест остановлен по температуре.")
            result = await generate_queries(service, settings, spec)
            print(
                topic,
                len(result.items),
                "rejected",
                result.rejected,
                "ms",
                result.duration_ms,
                "gpu",
                gpu(),
            )
            for item in result.items:
                print(" · ".join(item.model_dump().values()), flush=True)
    except LocalError as exc:
        raise SystemExit(str(exc)) from None
    finally:
        await service.close()


if __name__ == "__main__":
    from scripts import utf8_console

    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, choices=range(1, 26), default=10)
    parser.add_argument("--context", type=int, choices=(2048, 4096, 6144), default=4096)
    args = parser.parse_args()
    asyncio.run(main(args.count, args.context))
