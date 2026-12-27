"""Отдельный добровольный прогон с локальными моделями и синтетическим YouTube."""

from .stand import build

app = build(local_models=True)
