"""Sistema de reglas: la vara contra la que se mide el agente.

Lee todos los datos estructurados, pero no el texto libre. El corte se elige solo con los casos
de desarrollo; los de reserva no se miran hasta medir.
"""

from centinela.analisis import Senales, calcular
from centinela.dominio import Caso, Inmutable

CORTE = 6


class Regla(Inmutable):
    nombre: str
    puntos: int
    explicacion: str


class ResultadoReglas(Inmutable):
    puntaje: int
    es_fraude: bool
    activadas: tuple[Regla, ...]


def _activadas(s: Senales) -> list[Regla]:
    nueva = not s.contraparte_conocida
    candidatas = [
        (not s.dispositivo_reconocido, "dispositivo_nuevo", 2, "Dispositivo no reconocido"),
        (not s.ciudad_habitual, "ciudad_distinta", 1, "Ciudad distinta a la habitual"),
        (nueva, "contraparte_nueva", 1, "Primera operación con el destino"),
        (s.veces_la_mediana >= 5, "monto_alto", 2, "Al menos 5 veces la salida mediana"),
        (
            s.prueba_previa_centimos is not None
            and s.monto_centimos >= 20 * s.prueba_previa_centimos,
            "prueba_previa",
            3,
            "Envío mínimo de prueba al mismo destino en las 24 h previas",
        ),
        (
            nueva and s.salidas_bajo_umbral_24h >= 3,
            "bajo_umbral",
            3,
            "3 o más salidas bajo el umbral en 24 h, a un destino nuevo",
        ),
        (
            nueva and s.origenes_distintos_24h >= 3 and s.porcentaje_retirado_24h >= 80,
            "entra_y_sale",
            3,
            "Sale a un destino nuevo 80 % o más de lo recibido de 3 orígenes en 24 h",
        ),
        (s.ingresos_fallidos_24h >= 2, "ingresos_fallidos", 2, "2 o más ingresos fallidos en 24 h"),
        (s.cambio_de_clave_24h, "cambio_de_clave", 1, "Cambio de clave en las 24 h previas"),
        (s.antiguedad_dias < 90, "cuenta_reciente", 1, "Cuenta con menos de 90 días"),
    ]
    return [Regla(nombre=n, puntos=p, explicacion=e) for activa, n, p, e in candidatas if activa]


def evaluar(caso: Caso, corte: int = CORTE) -> ResultadoReglas:
    activadas = _activadas(calcular(caso))
    puntaje = sum(r.puntos for r in activadas)
    return ResultadoReglas(puntaje=puntaje, es_fraude=puntaje >= corte, activadas=tuple(activadas))
