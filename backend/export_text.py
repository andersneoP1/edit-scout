"""Значения, которые редактор таблиц может принять за формулу, оставляем текстом."""

import unicodedata


def csv_field(value: str):
    probe = unicodedata.normalize("NFKC", value).replace("\ufeff", "").lstrip()
    return "'" + value if probe.startswith(("=", "+", "-", "@")) else value
