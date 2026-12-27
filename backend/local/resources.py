"""Ограниченный опрос системных показателей. Значения GPU относятся ко всему устройству."""

import asyncio
import csv
import shutil
import subprocess
import time
from dataclasses import dataclass

import psutil

from .settings import AISettings, Profile

MIB = 1024**2


@dataclass(frozen=True)
class Limits:
    context: int
    frames: int
    edge: int
    scene_fps: int
    speech_model: str
    threads: int
    beam: int


PROFILES: dict[Profile, Limits] = {
    "eco": Limits(2048, 3, 384, 2, "base", 3, 1),
    "balanced": Limits(4096, 7, 576, 4, "small", 6, 2),
    "maximum": Limits(6144, 14, 768, 6, "small", 8, 4),
}


def bounded(settings: AISettings):
    return settings.model_copy(
        update={"context": min(settings.context, PROFILES[settings.profile].context)}
    )


def nvidia():
    binary = shutil.which("nvidia-smi")
    if not binary:
        return None
    try:
        content = subprocess.check_output(
            [
                binary,
                "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        row = next(
            csv.reader(
                content.decode("utf-8", errors="replace").splitlines(), skipinitialspace=True
            )
        )
        if len(row) != 6:
            return None
        total, used, free, load, temperature = [int(v) if v.isdigit() else None for v in row[1:]]
        return {
            "name": row[0][:120],
            "total_mib": total,
            "used_mib": used,
            "free_mib": free,
            "percent": load,
            "temperature": temperature,
        }
    except (ValueError, OSError, csv.Error, StopIteration, subprocess.SubprocessError):
        return None


def measure(with_gpu: bool):
    cpu = used = total = rss = None
    try:
        cpu = psutil.cpu_percent(interval=0.1)
        ram = psutil.virtual_memory()
        total, used = ram.total, ram.total - ram.available
        rss = psutil.Process().memory_info().rss
    except (OSError, psutil.Error, NotImplementedError):
        pass
    return {
        "cpu": cpu,
        "ram_used": used,
        "ram_total": total,
        "rss": rss,
        "gpu": nvidia() if with_gpu else None,
    }


class ResourceMonitor:
    def __init__(self, with_gpu=True):
        self.with_gpu = with_gpu
        self.lock = asyncio.Lock()
        self.last = None
        self.expires = 0.0

    async def read(self):
        async with self.lock:
            if self.last is None or self.expires <= time.monotonic():
                self.last = await asyncio.to_thread(measure, self.with_gpu)
                self.expires = time.monotonic() + 4
            return self.last
