from datetime import date, timedelta
from random import Random
from statistics import mean
from typing import get_args

from ..domain import Creator, Format, Post, PublicationAnalysis
from .topics import TOPICS

SEED = 914023
NAMES = [
    [
        "Артём",
        "Максим",
        "Илья",
        "Кирилл",
        "Никита",
        "Алексей",
        "Андрей",
        "Даниил",
        "Виктор",
        "Дмитрий",
        "Егор",
        "Павел",
        "Денис",
        "Иван",
        "Роман",
    ],
    [
        "София",
        "Алина",
        "Мария",
        "Елена",
        "Дарья",
        "Анна",
        "Ирина",
        "Полина",
        "Вера",
        "Ксения",
        "Ольга",
        "Валерия",
        "Юлия",
        "Диана",
        "Алиса",
    ],
]
SURNAMES = [
    "Ветров",
    "Орлов",
    "Лавров",
    "Волков",
    "Миронов",
    "Фомин",
    "Зотов",
    "Корнев",
    "Беляев",
    "Савельев",
    "Королёв",
    "Громов",
    "Белов",
    "Лебедев",
    "Рощин",
    "Соколов",
    "Озеров",
    "Серов",
    "Крылов",
    "Зуев",
]
SIGNALS = [
    "Динамика",
    "Отсутствие лишних пауз",
    "Точность склеек",
    "Оформление субтитров",
    "Читаемость текста",
    "Видеовставки",
    "Зумирование",
    "Моушн-графика",
    "Работа со звуком",
    "Цветокоррекция",
    "Композиция кадра",
    "Начало ролика",
    "Визуальная последовательность",
    "Смысловая структура",
]


class DemoProvider:
    def creators(self, today: date) -> list[Creator]:
        rng = Random(SEED)
        identities = [
            (bool(sex), given + " " + family + "а" * sex)
            for sex in (0, 1)
            for given in NAMES[sex]
            for family in SURNAMES
        ]
        platforms = ["Instagram"] * 90 + ["YouTube"] * 60
        rng.shuffle(platforms)
        topics = list(TOPICS) * 13
        rng.shuffle(topics)
        creators = []
        for index, (female, name) in enumerate(rng.sample(identities, 150)):
            topic = topics[index]
            description, offer, titles = TOPICS[topic]
            # Several editorial archetypes, including well-produced and inactive accounts.
            promising = index % 8 == 0
            format_ = (
                "Говорящая голова"
                if promising
                else rng.choice([*get_args(Format), "Говорящая голова"])
            )
            product = offer if promising or rng.random() < 0.56 else None
            username = (
                f"demo_{('studio', 'blog', 'talk', 'notes', 'focus')[index % 5]}_{index + 1:03}"
            )
            followers = rng.randint(1800, 97000)
            if index % 7 == 1:
                followers = rng.choice([rng.randint(200, 980), rng.randint(100001, 450000)])
            monthly = rng.randint(5, 12) if promising else rng.randint(1, 18)
            last = today - timedelta(
                days=rng.randint(0, 8 if promising else (90 if index % 5 == 4 else 28))
            )
            posts = [
                Post(
                    title=title,
                    seconds=rng.randint(200, 1700),
                    views=int(followers * rng.uniform(0.08, 0.96)),
                    published=last - timedelta(days=round(i * 30 / monthly)),
                )
                for i, title in enumerate(rng.sample(titles, 3))
            ]
            base = rng.randint(18, 48) if promising else rng.randint(24, 96)
            camera = rng.randint(73, 99) if promising else rng.randint(24, 97)
            subs = rng.randrange(100) < base
            inserts = rng.randrange(110) < base
            metrics = {}
            for i, label in enumerate(SIGNALS):
                missing = (
                    (i in (3, 4) and not subs)
                    or (i == 5 and not inserts)
                    or (i in (6, 7) and rng.random() < 0.46)
                )
                value = (
                    camera if i == 10 else rng.randint(62, 96) if i == 13 and promising else base
                )
                metrics[label] = None if missing else max(5, min(100, value + rng.randint(-19, 19)))
            creators.append(
                Creator(
                    id=f"demo-{index + 1:03}",
                    name=name,
                    username=username,
                    avatar=index,
                    female=female,
                    platform=platforms[index],
                    topic=topic,
                    bio=description
                    + ". "
                    + rng.choice(
                        [
                            "Отвечаю на вопросы подписчиков.",
                            "Делюсь наблюдениями из практики.",
                            "Обсуждаю реальные ситуации с гостями.",
                            "Записываю разборы и личные истории.",
                        ]
                    ),
                    followers=followers,
                    views=round(mean(p.views for p in posts)),
                    last=last,
                    monthly=monthly,
                    format=format_,
                    language="Русский"
                    if promising or index % 10
                    else rng.choice(["Казахский", "Английский"]),
                    product=product,
                    contact=f"{username}@example.com" if promising or rng.random() < 0.7 else None,
                    posts=posts,
                    filming=camera,
                    subtitles=subs,
                    inserts=inserts,
                    shorts=not promising and rng.random() < 0.41,
                    metrics=metrics,
                )
            )
        for creator in creators:
            enrich_demo(creator)
        return creators


def enrich_demo(creator: Creator):
    """Use an independent stream so adding evidence never shifts old identities."""
    for key in ("product", "contact"):
        creator.availability.setdefault(key, "known" if getattr(creator, key) else "absent")
    for index, post in enumerate(creator.posts):
        if post.analysis.origin or post.analysis.status != "not_analyzed":
            continue
        rng = Random(f"{SEED}-{creator.id}-{index}")
        metrics = {
            key: max(0, min(100, v + rng.randint(-12, 12))) if v is not None else None
            for key, v in creator.metrics.items()
        }
        evidence = [v for v in metrics.values() if v is not None]
        if not evidence:
            continue
        coverage = round(100 * len(evidence) / len(metrics))
        post.analysis = PublicationAnalysis(
            status="completed",
            origin="demo",
            metrics=metrics,
            editing=round(mean(evidence)),
            filming=max(0, min(100, creator.filming + rng.randint(-8, 8)))
            if creator.filming is not None
            else None,
            completeness=coverage,
            confidence=round(coverage * 0.75),
        )
