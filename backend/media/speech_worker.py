"""Изолированный процесс Faster-Whisper. Единственный выход — JSON-строки в локальный pipe."""

import argparse
import json
import os
import sysconfig
from pathlib import Path

from .tools import model_path

RATE = 16000
CHUNK = 300 * RATE


def emit(**values):
    print(json.dumps(values, ensure_ascii=False, allow_nan=False), flush=True)


def runtime(device, threads):
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        OMP_NUM_THREADS=str(threads),
        OPENBLAS_NUM_THREADS="1",
    )
    if os.name != "nt" or device != "cuda":
        return []
    root = Path(sysconfig.get_path("platlib")) / "nvidia"
    paths = [str(p.resolve()) for p in root.glob("*/bin") if p.is_dir()]
    os.environ["PATH"] = os.pathsep.join([*paths, os.environ.get("PATH", "")])
    return [os.add_dll_directory(p) for p in paths]


def chunks(path):
    import numpy as np

    with path.open("rb") as stream:
        while True:
            start = stream.tell() // 2
            samples = np.fromfile(stream, dtype="<i2", count=CHUNK)
            if not len(samples):
                break
            audio = samples.astype(np.float32) / 32768
            if len(audio) == CHUNK and stream.tell() < path.stat().st_size:
                # Для длинной записи ищем тихое место в последних 15 с вместо
                # жёсткого разреза ровно на пятой минуте. Перекрытия нет.
                window = RATE // 5
                energy = np.mean(np.square(audio[-15 * RATE :]).reshape(-1, window), axis=1)
                end = CHUNK - 15 * RATE + int(energy.argmin()) * window + window // 2
                stream.seek((start + end) * 2)
                audio = audio[:end]
            yield start / RATE, audio


def run(args):
    handles = runtime(args.device, args.threads)
    from faster_whisper import WhisperModel

    model = WhisperModel(
        str(model_path(args.model)),
        device=args.device,
        compute_type="int8_float16" if args.device == "cuda" else "int8",
        cpu_threads=args.threads,
        local_files_only=True,
        num_workers=1,
    )
    for offset, data in chunks(args.path):
        segments, info = model.transcribe(
            data,
            word_timestamps=True,
            beam_size=args.beam,
            temperature=0.0,
            condition_on_previous_text=False,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 650, "speech_pad_ms": 240},
        )
        for s in segments:
            emit(
                start=round(offset + s.start, 3),
                end=round(offset + s.end, 3),
                text=s.text,
                language=info.language,
                language_probability=round(info.language_probability, 4),
                avg_logprob=round(s.avg_logprob, 4),
                no_speech_probability=round(s.no_speech_prob, 4),
                words=[
                    {
                        "start": round(offset + w.start, 3),
                        "end": round(offset + w.end, 3),
                        "text": w.word,
                        "probability": round(w.probability, 4),
                    }
                    for w in (s.words or [])
                ],
            )
        emit(processed=round(offset + len(data) / RATE, 3))
    for handle in handles:
        handle.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("model", choices=["base", "small"])
    parser.add_argument("device", choices=["cpu", "cuda"])
    parser.add_argument("threads", type=int)
    parser.add_argument("beam", type=int)
    try:
        run(parser.parse_args())
    except (ImportError, RuntimeError, ValueError, OSError, MemoryError, TypeError):
        raise SystemExit(1) from None
