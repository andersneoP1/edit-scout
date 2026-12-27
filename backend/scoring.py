from statistics import mean

from .domain import Analysis, Creator, Match, Weights

FORMATS = {
    "Говорящая голова": 100,
    "Интервью": 85,
    "Подкаст": 80,
    "Образовательный ролик": 75,
    "Влог": 30,
}
IMPROVEMENTS = {
    "Динамика": ("Медленный темп", "Ускорить смену планов"),
    "Отсутствие лишних пауз": ("Затянутые паузы", "Сократить паузы в речи"),
    "Точность склеек": ("Заметные склейки", "Сгладить переходы между фразами"),
    "Оформление субтитров": ("Неравномерные субтитры", "Привести титры к единому стилю"),
    "Читаемость текста": ("Текст трудно читать", "Увеличить контраст надписей"),
    "Видеовставки": ("Вставки отвлекают от речи", "Подобрать иллюстрации к тезисам"),
    "Зумирование": ("Резкие наезды", "Смягчить движение кадра"),
    "Моушн-графика": ("Перегруженная графика", "Упростить анимацию"),
    "Работа со звуком": ("Неровная громкость", "Выровнять звук"),
    "Цветокоррекция": ("Цвет меняется между планами", "Согласовать цвет кадров"),
    "Композиция кадра": ("Неровная композиция", "Скорректировать кадрирование"),
    "Начало ролика": ("Долгое вступление", "Вынести главный тезис в начало"),
    "Визуальная последовательность": ("Стиль меняется по ходу видео", "Собрать единый шаблон"),
    "Смысловая структура": ("Сложно проследить за мыслью", "Разделить рассказ на главы"),
}


def priority(score: int) -> str:
    if score >= 85:
        return "Высокий приоритет"
    if score >= 70:
        return "Перспективный"
    return "Требует проверки" if score >= 50 else "Низкий приоритет"


class DemoAnalyzer:
    def analyze(self, creator: Creator) -> Analysis:
        # Unobserved effects do not count as zero-quality editing.
        available = {k: v for k, v in creator.metrics.items() if v is not None}
        editing = round(mean(available.values())) if available else None
        ordered = sorted(available, key=available.get)
        weak = [IMPROVEMENTS[k] for k in ordered if k in IMPROVEMENTS and available[k] < 55][:3]
        strengths = [k for k in reversed(ordered) if available[k] >= 70][:3]
        if creator.filming is not None and creator.filming >= 70:
            strengths.insert(0, "Качественная съёмка")
        if creator.monthly is not None and creator.monthly >= 5:
            strengths.append("Регулярные выпуски")
        services = [pair[1] for pair in weak]
        if creator.shorts is False:
            services.append("Собрать 3–4 коротких ролика из каждого выпуска")
        if creator.subtitles is False:
            services.append("Добавить субтитры")
        if creator.inserts is False:
            services.append("Подобрать видеовставки по смыслу")
        verify = [
            "Бюджет и интерес к сотрудничеству неизвестны",
            "Проверьте полные выпуски и права на нарезку",
        ]
        if creator.present("contact") is False:
            verify.append("Нет открытого способа связи")
        return Analysis(
            editing=editing,
            status="completed" if available else "insufficient_data",
            completeness=round(100 * len(available) / len(creator.metrics))
            if creator.metrics
            else None,
            confidence=round(100 * min(1, len(available) / 14) * min(1, len(creator.posts) / 4))
            if available and creator.posts
            else None,
            strengths=strengths,
            weaknesses=[pair[0] for pair in weak],
            services=services,
            verify=verify,
        )


class DemoScoring:
    def score(self, creator: Creator, analysis: Analysis, weights: Weights) -> Match:
        if (
            analysis.editing is None
            or creator.filming is None
            or not creator.posts
            or creator.format is None
            or creator.monthly is None
            or creator.shorts is None
            or any(p.seconds is None for p in creator.posts)
            or creator.present("product") is None
            or creator.present("contact") is None
        ):
            return Match(
                score=None,
                priority="Требуется проверка",
                factors={},
                reason="Недостаточно наблюдений для оценки.",
            )
        opportunity = round((100 - analysis.editing) * (0.4 + 0.6 * creator.filming / 100))
        factors = {
            "potential": opportunity,
            "format": FORMATS[creator.format],
            "frequency": min(100, 20 * creator.monthly),
            "shorts": 20
            if creator.shorts
            else min(100, round(mean(p.seconds for p in creator.posts) / 6)),
            "product": 100 if creator.product else 0,
            "contact": 100 if creator.contact else 0,
        }
        score = round(sum(v * factors[k] for k, v in weights.model_dump().items()) / 100)
        if opportunity >= 35 and analysis.weaknesses:
            issue = analysis.weaknesses[0]
            if issue == "Заметные склейки" and creator.filming >= 70:
                reason = "При хорошей съёмке заметны склейки."
            elif issue == "Затянутые паузы" and creator.format == "Говорящая голова":
                reason = "Длинные паузы замедляют речь в кадре."
            elif issue == "Долгое вступление":
                reason = "Во вступлении теряется главный тезис."
            elif creator.monthly >= 9 and not creator.shorts:
                reason = f"Нет нарезок при {creator.monthly} выпусках в месяц."
            else:
                reason = f"{issue}."
                if analysis.services:
                    reason += f" Можно {analysis.services[0].lower()}."
        elif analysis.editing >= 70:
            reason = "Монтаж уже на высоком уровне."
        elif creator.monthly >= 5 and not creator.shorts:
            reason = "Регулярные выпуски без коротких нарезок."
        elif creator.shorts is False:
            reason = "Длинные видео подходят для нарезки."
        else:
            reason = f"{creator.format}. Стоит проверить стиль монтажа."
        return Match(score=score, priority=priority(score), factors=factors, reason=reason)
