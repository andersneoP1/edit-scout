"""Воспроизводимые испытательные видео. Создаются только в новом каталоге под .runtime/samples."""

import argparse
import json
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path

from backend.media.tools import ROOT, RUNTIME, executable
from scripts import utf8_console

CHAPTERS = [
    ("Первая<br>кофейня", "Выбор<br>места", "Поток<br>прохожих", "Считаем<br>покупателей"),
    ("Что в меню", "Список<br>напитков", "Один сорт<br>кофе", "Смотрим<br>на спрос"),
    ("Команда", "Первый<br>сотрудник", "График<br>смен", "Время на<br>обучение"),
    ("Расходы", "Цена<br>стаканчика", "Фиксируем<br>списания", "Сводим<br>бюджет"),
    ("Очередь", "Минута<br>ожидания", "Работа<br>за стойкой", "Тестируем<br>изменения"),
    ("Обратная<br>связь", "Вопрос<br>гостю", "Записи<br>бариста", "Меняем<br>привычки"),
]
LINES = [
    "Почему кофейня возле метро может пустовать? Мы чуть не сняли помещение у выхода, но решили сначала проверить поток людей.",
    "Мой совет, считайте не всех прохожих, а тех, кто может остановиться. Утром на нашей стороне улицы люди спешили на поезд.",
    "Как выбрать напитки для маленькой кофейни? В первый месяц мы предлагали десять сортов кофе, и посетители долго не могли решить, что заказать.",
    "Мы оставили один сорт для молочных напитков и один для чёрного кофе. Теперь мы вводим новый вкус только после пробной дегустации.",
    "Когда стоит нанять второго сотрудника? Раньше я начинала поиск, когда в зале уже стояла очередь, и времени на обучение не оставалось.",
    "Теперь новичок приходит на тихую смену. Мой совет, заранее оставьте в графике две смены для обучения, тогда не придётся спешить.",
    "Сколько стоит один стакан кофе? Мы считали только зерно и молоко, а про крышки, стаканчики и списания совсем забыли.",
    "Составьте список всех расходов за неделю и разделите сумму на число проданных чашек. Мы так заметили, что часто выбрасываем молоко.",
    "Почему очередь не стала короче после покупки второй кофейной машины? Оказалось, что сотрудники теряли время совсем в другом месте.",
    "Ну, мы, мы засекли время каждого действия за стойкой. Стоило переставить стаканчики ближе к кассе, и люди стали получать кофе гораздо быстрее.",
    "Как узнать, что гостям не хватает места за столом? Сначала я просто спрашивала, всё ли понравилось, и получала вежливый ответ.",
    "Попробуйте спросить, что было неудобно сегодня. Гости подсказали убрать большие салфетницы. Иногда один точный вопрос меняет всю работу кофейни.",
]
CAPTIONS = [
    "Почему кофейня может пустовать?",
    "Что заказать?",
    "Когда нанимать сотрудника?",
    "Сколько стоит один стакан?",
    "Где теряется время?",
    "Что было неудобно сегодня?",
]
FPS = 25
RATE = 16000
CUTS = (0, 5, 14, 21)


def run(args, cwd):
    subprocess.run(
        args,
        check=True,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        timeout=300,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def cards():
    frames = []
    for i, titles in enumerate([*CHAPTERS, CHAPTERS[0]]):
        for j, title in enumerate(titles):
            frames.append(
                {
                    "title": title,
                    "icon": (i + j) % 6,
                    "color": (i + j) % 4,
                    "portrait": i == 6,
                    "chapter": i % 6 + 1,
                    "caption": CAPTIONS[i % 6] if j == 1 else None,
                }
            )
    return frames


def ff(directory, *args):
    binary = executable("ffmpeg")
    if not binary:
        raise SystemExit("Сначала установите FFmpeg.")
    run(
        [binary, "-nostdin", "-hide_banner", "-loglevel", "error", "-n", *map(str, args)], directory
    )


def speech(directory):
    if os.name != "nt":
        raise SystemExit("Для синтеза требуется Windows с локальным русским голосом.")
    (directory / "sample.json").write_text(json.dumps(LINES, ensure_ascii=False), "utf8")
    run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            ROOT / "scripts/sample_voice.ps1",
            directory,
        ],
        directory,
    )
    # Двенадцать независимых реплик с заранее известными пропусками.
    output = bytearray(180 * RATE * 2)
    timing = []
    for i, line in enumerate(LINES):
        path = directory / f"speech-{i}.wav"
        with wave.open(str(path), "rb") as f:
            seconds = f.getnframes() / f.getframerate()
        duration = 11.5 if i % 2 == 0 else 11.9
        tempo = seconds / duration
        gain = (-1, -11, -3, -2, -1, -4)[i % 6]
        raw = directory / f"speech-{i}.raw"
        ff(
            directory,
            "-i",
            path,
            "-af",
            f"atempo={tempo:.5f},volume={gain}dB",
            "-ar",
            RATE,
            "-ac",
            1,
            "-f",
            "s16le",
            raw,
        )
        data = raw.read_bytes()
        start = (i // 2) * 30 + (0.4 if i % 2 == 0 else 15.0)
        offset = round(start * RATE) * 2
        output[offset : offset + len(data)] = data
        timing.append(
            {
                "start": start,
                "end": round(start + len(data) / (2 * RATE), 3),
                "gain_db": gain,
                "text": line,
            }
        )
    with wave.open(str(directory / "voice.wav"), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(output)
    return timing


def video(directory, target, duration, indices, times, audio=True):
    sequence = directory / "sequence.txt"
    entries = [
        f"file card-{index}.png\nduration {end - start}"
        for index, start, end in zip(indices, times, [*times[1:], duration])
    ]
    sequence.write_text("\n".join(entries) + f"\nfile card-{indices[-1]}.png\n", "ascii")
    sound = (
        ["-i", "voice.wav", "-c:a", "libopus" if target.suffix == ".webm" else "aac", "-b:a", "72k"]
        if audio
        else ["-an"]
    )
    codec = (
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", 21]
        if target.suffix != ".webm"
        else ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", 7, "-crf", 34, "-b:v", 0]
    )
    ff(
        directory,
        "-f",
        "concat",
        "-safe",
        1,
        "-i",
        sequence,
        *sound,
        "-t",
        duration,
        "-vf",
        f"fps={FPS},format=yuv420p",
        *codec,
        "-threads",
        4,
        "-g",
        50,
        target,
    )


def build(group):
    if not re.fullmatch("[a-z0-9][a-z0-9-]{0,39}", group):
        raise SystemExit("Нужно короткое имя из строчных латинских букв, цифр и дефисов.")
    output = RUNTIME / "samples" / group
    output.parent.mkdir(exist_ok=True, parents=True)
    if output.exists():
        raise SystemExit("Этот набор уже существует. Укажите другое имя через --set.")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        directory = Path(tmp)
        result = directory / "samples"
        result.mkdir()
        (directory / "cards.json").write_text(json.dumps(cards(), ensure_ascii=False), "utf8")
        run(["node", ROOT / "scripts/sample_frames.mjs", directory], directory)
        timing = speech(directory)
        for length in (30, 60, 180):
            times = [float(start + cut) for start in range(0, length, 30) for cut in CUTS]
            video(
                directory, result / f"coffee-{length}.mp4", length, list(range(len(times))), times
            )
        video(directory, result / "portrait.webm", 30, [24, 25, 26, 27], CUTS)
        video(directory, result / "static.mov", 18, [0], [0], audio=False)
        video(directory, result / "cuts.mkv", 12, [1, 2, 3, 0], [0, 3, 6, 9], audio=False)
        video(directory, result / "tiny.mp4", 0.48, [2], [0], audio=False)
        ff(
            directory,
            "-f",
            "lavfi",
            "-i",
            "color=c=0x233433:s=640x360:r=25:d=12",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=12",
            "-af",
            "volume='if(lt(t,3),1,if(lt(t,5),0,if(lt(t,8),0.1,if(lt(t,10),0,12))))':eval=frame",
            "-c:v",
            "libx264",
            "-threads",
            2,
            "-c:a",
            "pcm_s16le",
            result / "levels.mkv",
        )
        (result / "broken.mp4").write_bytes(b"broken sample - not a video")
        (result / "empty.mp4").touch()
        (result / "expected.json").write_text(
            json.dumps(
                {
                    "speech": timing,
                    "cuts_per_30s": CUTS,
                    "fps": FPS,
                    "levels_silence": [[3, 5], [8, 10]],
                    "cuts_mkv": [3, 6, 9],
                },
                ensure_ascii=False,
                indent=2,
            ),
            "utf8",
        )
        if output.exists():
            raise SystemExit("Имя набора занято.")
        result.rename(output)
    print("Подготовлены тестовые материалы", group)


if __name__ == "__main__":
    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", default="coffee")
    build(parser.parse_args().set)
