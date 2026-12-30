"""Políticas internas y cómo se buscan."""

import re
import unicodedata
from importlib.resources import files
from typing import Protocol

from centinela.dominio import Inmutable


class Politica(Inmutable):
    id: str
    titulo: str
    texto: str


class Buscador(Protocol):
    def buscar(self, consulta: str, cantidad: int = 3) -> list[Politica]: ...


def cargar() -> list[Politica]:
    politicas = []
    for archivo in sorted(files("centinela").joinpath("politicas").iterdir(), key=lambda a: a.name):
        if archivo.name.endswith(".md"):
            titulo, _, texto = archivo.read_text(encoding="utf-8").partition("\n")
            politicas.append(
                Politica(
                    id=archivo.name.removesuffix(".md"),
                    titulo=titulo.removeprefix("# "),
                    texto=texto.strip(),
                )
            )
    return politicas


def _raices(texto: str) -> set[str]:
    plano = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return {p[:6] for p in re.findall(r"[a-z]{4,}", plano)}


class BuscadorEnMemoria:
    """Coincidencia de raíces. Sirve sin base de datos: pruebas y demo ligera."""

    def __init__(self) -> None:
        self._indice = [(p, _raices(f"{p.titulo} {p.titulo} {p.texto}")) for p in cargar()]

    def buscar(self, consulta: str, cantidad: int = 3) -> list[Politica]:
        buscadas = _raices(consulta)
        puntuadas = [(len(buscadas & raices), p) for p, raices in self._indice]
        puntuadas.sort(key=lambda x: (-x[0], x[1].id))
        return [p for puntos, p in puntuadas[:cantidad] if puntos]
