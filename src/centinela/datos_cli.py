"""Escribe los casos y, aparte, las respuestas. Nunca van en el mismo archivo."""

import argparse
import json
from pathlib import Path

from centinela.consola import usar_utf8
from centinela.generador import SEMILLA, generar


def main() -> None:
    usar_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--semilla", type=int, default=SEMILLA)
    parser.add_argument("--salida", type=Path, default=Path("datos"))
    opciones = parser.parse_args()
    conjunto = generar(opciones.semilla)
    opciones.salida.mkdir(parents=True, exist_ok=True)
    for nombre, filas in (("casos", conjunto.casos), ("etiquetas", conjunto.etiquetas)):
        texto = json.dumps([f.model_dump(mode="json") for f in filas], ensure_ascii=False, indent=1)
        (opciones.salida / f"{nombre}.json").write_text(texto + "\n", encoding="utf-8")
    print(f"{len(conjunto.casos)} casos en {opciones.salida}")
