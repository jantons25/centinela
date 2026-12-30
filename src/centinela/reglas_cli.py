"""Mide las reglas. `--elegir-corte` compara cortes solo con los casos de desarrollo."""

import argparse
from collections import defaultdict

from centinela.consola import usar_utf8
from centinela.dominio import Particion
from centinela.generador import generar
from centinela.metricas import Medicion, medir
from centinela.reglas import CORTE, evaluar


def medir_reglas(particion: Particion, corte: int = CORTE) -> Medicion:
    casos = generar().de(particion)
    return medir([(evaluar(c, corte).es_fraude, e.es_fraude) for c, e in casos])


def mejor_corte() -> int:
    """El corte con mejor F1 en desarrollo; si empatan, el más bajo (deja pasar menos fraude)."""
    return max(range(1, 11), key=lambda c: (medir_reglas(Particion.DESARROLLO, c).f1, -c))


def main() -> None:
    usar_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elegir-corte", action="store_true")
    if parser.parse_args().elegir_corte:
        for corte in range(1, 11):
            m = medir_reglas(Particion.DESARROLLO, corte)
            print(f"corte {corte:2}: F1 {m.f1:.3f}  exactitud {m.exactitud:.3f}")
        print("elegido:", mejor_corte())
        return
    for particion in Particion:
        m = medir_reglas(particion)
        print(
            f"{particion}: {m.aciertos}/{m.casos} exactitud {m.exactitud:.1%} "
            f"[{m.exactitud_min:.1%}, {m.exactitud_max:.1%}] "
            f"precisión {m.precision:.1%} cobertura {m.cobertura:.1%} F1 {m.f1:.3f}"
        )
        fallos: dict[str, int] = defaultdict(int)
        for caso, etiqueta in generar().de(particion):
            fallos[etiqueta.escenario] += evaluar(caso).es_fraude != etiqueta.es_fraude
        print("  fallos:", {k: v for k, v in sorted(fallos.items()) if v})
