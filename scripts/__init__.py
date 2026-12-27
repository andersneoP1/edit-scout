"""Tools for local operation."""

import sys


def utf8_console():
    """Корректная запись русского текста даже при перенаправлении из Windows PowerShell."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
