"""Métricas con su margen de error: con 60 casos, un número suelto engaña."""

from collections.abc import Sequence
from math import sqrt

from centinela.dominio import Inmutable


class Medicion(Inmutable):
    casos: int
    aciertos: int
    verdaderos_positivos: int
    falsos_positivos: int
    falsos_negativos: int
    exactitud: float
    exactitud_min: float
    exactitud_max: float
    precision: float
    cobertura: float
    f1: float


def wilson(aciertos: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalo de Wilson al 95 %. Aguanta muestras chicas y proporciones cerca de 0 o 1."""
    if total == 0:
        return 0.0, 1.0
    p = aciertos / total
    centro = p + z * z / (2 * total)
    margen = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    base = 1 + z * z / total
    return max(0.0, (centro - margen) / base), min(1.0, (centro + margen) / base)


def medir(pares: Sequence[tuple[bool, bool]]) -> Medicion:
    """Recibe pares (predicho, real), donde True es fraude."""
    vp = sum(p and r for p, r in pares)
    fp = sum(p and not r for p, r in pares)
    fn = sum(r and not p for p, r in pares)
    aciertos = sum(p == r for p, r in pares)
    precision = vp / (vp + fp) if vp + fp else 0.0
    cobertura = vp / (vp + fn) if vp + fn else 0.0
    f1 = 2 * precision * cobertura / (precision + cobertura) if precision + cobertura else 0.0
    minimo, maximo = wilson(aciertos, len(pares))
    return Medicion(
        casos=len(pares),
        aciertos=aciertos,
        verdaderos_positivos=vp,
        falsos_positivos=fp,
        falsos_negativos=fn,
        exactitud=round(aciertos / len(pares), 4) if pares else 0.0,
        exactitud_min=round(minimo, 4),
        exactitud_max=round(maximo, 4),
        precision=round(precision, 4),
        cobertura=round(cobertura, 4),
        f1=round(f1, 4),
    )
