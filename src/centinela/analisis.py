"""Señales calculadas en código. Las usan las reglas y el agente: el modelo nunca hace cuentas."""

from datetime import datetime, timedelta
from statistics import median

from centinela.dominio import Caso, Inmutable, Sentido, TipoEvento
from centinela.generador import UMBRAL_REPORTE

DIA = timedelta(hours=24)


class Senales(Inmutable):
    monto_centimos: int
    mediana_salidas_centimos: int
    veces_la_mediana: float
    dispositivo_reconocido: bool
    ciudad_habitual: bool
    contraparte_conocida: bool
    operaciones_previas_con_contraparte: int
    prueba_previa_centimos: int | None
    antiguedad_dias: int
    ingresos_fallidos_24h: int
    cambio_de_clave_24h: bool
    salidas_bajo_umbral_24h: int
    origenes_distintos_24h: int
    porcentaje_retirado_24h: float


def dispositivos_reconocidos(caso: Caso, hasta: datetime) -> set[str]:
    verificados = {
        e.dispositivo
        for e in caso.eventos
        if e.tipo == TipoEvento.DISPOSITIVO_VERIFICADO and e.dispositivo and e.fecha <= hasta
    }
    return set(caso.cuenta.dispositivos) | verificados


def calcular(caso: Caso) -> Senales:
    m = caso.movimiento_alertado
    previos = [x for x in caso.movimientos if x.fecha < m.fecha]
    salidas = [x.monto_centimos for x in previos if x.sentido == Sentido.SALIDA]
    mediana = int(median(salidas)) if salidas else 0
    con_ella = [x for x in previos if x.contraparte_id == m.contraparte_id]
    antiguas = [x for x in con_ella if x.fecha < m.fecha - DIA]
    pruebas = [x.monto_centimos for x in con_ella if x.fecha >= m.fecha - DIA]
    ventana = [x for x in caso.movimientos if m.fecha - DIA <= x.fecha <= m.fecha]
    entradas = [x for x in ventana if x.sentido == Sentido.ENTRADA]
    entro = sum(x.monto_centimos for x in entradas)
    recientes = [e for e in caso.eventos if m.fecha - DIA <= e.fecha <= m.fecha]
    return Senales(
        monto_centimos=m.monto_centimos,
        mediana_salidas_centimos=mediana,
        veces_la_mediana=round(m.monto_centimos / mediana, 1) if mediana else 0.0,
        dispositivo_reconocido=m.dispositivo in dispositivos_reconocidos(caso, m.fecha),
        ciudad_habitual=m.ciudad == caso.cuenta.ciudad,
        contraparte_conocida=len(antiguas) > 0,
        operaciones_previas_con_contraparte=len(con_ella),
        prueba_previa_centimos=min(pruebas) if pruebas and not antiguas else None,
        antiguedad_dias=(m.fecha - caso.cuenta.abierta_el).days,
        ingresos_fallidos_24h=sum(e.tipo == TipoEvento.INGRESO_FALLIDO for e in recientes),
        cambio_de_clave_24h=any(e.tipo == TipoEvento.CAMBIO_CLAVE for e in recientes),
        salidas_bajo_umbral_24h=sum(
            x.sentido == Sentido.SALIDA
            and 0.9 * UMBRAL_REPORTE <= x.monto_centimos < UMBRAL_REPORTE
            for x in ventana
        ),
        origenes_distintos_24h=len({x.contraparte_id for x in entradas}),
        porcentaje_retirado_24h=round(100 * m.monto_centimos / entro, 1) if entro else 0.0,
    )
