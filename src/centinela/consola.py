import io
import sys


def usar_utf8() -> None:
    """En Windows la consola puede venir en cp1252 y romper las tildes."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
