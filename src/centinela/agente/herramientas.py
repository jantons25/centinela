"""Herramientas del agente. Todas leen y todas están atadas a un solo caso.

No existe una para bloquear, liberar ni ver otros casos: lo que no está no se puede pedir.
"""

import json
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from centinela.agente.modelo import Herramienta
from centinela.agente.politicas import Buscador
from centinela.analisis import calcular
from centinela.dominio import Caso, Movimiento, Sentido
from centinela.generador import UMBRAL_REPORTE


def soles(centimos: int) -> str:
    return f"S/ {centimos / 100:,.2f}"


class _Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SinDatos(_Pedido):
    pass


class PedidoMovimientos(_Pedido):
    dias: int = Field(ge=1, le=90, description="Cuántos días antes de la alerta mirar")


class PedidoPoliticas(_Pedido):
    consulta: str = Field(
        min_length=3, max_length=300, description="Situación, en palabras simples"
    )


CATALOGO: dict[str, tuple[type[_Pedido], str]] = {
    "ver_alerta": (
        SinDatos,
        "Devuelve la operación que disparó la alerta y los datos de la cuenta. Empieza por aquí.",
    ),
    "calcular_senales": (
        SinDatos,
        "Devuelve comparaciones ya calculadas: veces la mediana, equipo reconocido, destino "
        "conocido, porcentaje retirado. Úsala en vez de hacer cuentas.",
    ),
    "ver_eventos": (
        SinDatos,
        "Devuelve cambios de clave, ingresos fallidos, verificaciones y notas de atención al "
        "cliente. Las notas suelen explicar lo que los números no muestran.",
    ),
    "listar_movimientos": (
        PedidoMovimientos,
        "Lista los movimientos de los días previos a la alerta, del más reciente al más antiguo.",
    ),
    "buscar_politicas": (
        PedidoPoliticas,
        "Busca en las políticas internas la que se aplica a una situación.",
    ),
}


def _esquema(pedido: type[BaseModel]) -> dict[str, Any]:
    esquema = pedido.model_json_schema()
    esquema.pop("title", None)
    esquema.setdefault("required", [])
    return esquema


def definiciones() -> list[Herramienta]:
    return [
        {"name": nombre, "description": descripcion, "input_schema": _esquema(pedido)}
        for nombre, (pedido, descripcion) in CATALOGO.items()
    ]


class Resultado(BaseModel):
    texto: str
    es_error: bool = False
    ids: list[str] = []


class Caja:
    def __init__(self, caso: Caso, buscador: Buscador) -> None:
        self._caso = caso
        self._buscador = buscador

    def usar(self, nombre: str, datos: object) -> Resultado:
        if nombre not in CATALOGO:
            return Resultado(texto=f"No existe la herramienta {nombre}", es_error=True)
        try:
            pedido = CATALOGO[nombre][0].model_validate(datos)
        except ValidationError as e:
            fallas = "; ".join(f"{'.'.join(map(str, f['loc']))}: {f['msg']}" for f in e.errors())
            return Resultado(texto=f"Datos inválidos. {fallas}", es_error=True)
        contenido, ids = getattr(self, f"_{nombre}")(pedido)
        return Resultado(texto=json.dumps(contenido, ensure_ascii=False), ids=ids)

    def _fila(self, m: Movimiento) -> dict[str, Any]:
        return {
            "id": m.id,
            "fecha": m.fecha.isoformat(timespec="minutes"),
            "sentido": m.sentido,
            "monto": soles(m.monto_centimos),
            "contraparte": f"{m.contraparte} ({m.contraparte_id})",
            "canal": m.canal,
            "ciudad": m.ciudad,
            "dispositivo": m.dispositivo,
            "concepto_escrito_por_el_cliente": m.concepto,
        }

    def _ver_alerta(self, _: SinDatos) -> tuple[Any, list[str]]:
        c, m = self._caso, self._caso.movimiento_alertado
        cuenta = {
            "id": c.cuenta.id,
            "segmento": c.cuenta.segmento,
            "ciudad_habitual": c.cuenta.ciudad,
            "abierta_el": c.cuenta.abierta_el.date().isoformat(),
            "dispositivos_registrados": list(c.cuenta.dispositivos),
        }
        return {"motivo": c.alerta.motivo, "operacion": self._fila(m), "cuenta": cuenta}, [m.id]

    def _calcular_senales(self, _: SinDatos) -> tuple[Any, list[str]]:
        s = calcular(self._caso).model_dump()
        for campo in ("monto", "mediana_salidas", "prueba_previa"):
            valor = s.pop(f"{campo}_centimos")
            s[campo] = soles(valor) if valor is not None else None
        s["umbral_de_reporte"] = soles(UMBRAL_REPORTE)
        return s, []

    def _ver_eventos(self, _: SinDatos) -> tuple[Any, list[str]]:
        eventos = [
            {
                "id": e.id,
                "fecha": e.fecha.isoformat(timespec="minutes"),
                "tipo": e.tipo,
                "detalle": e.detalle,
                "dispositivo": e.dispositivo,
            }
            for e in self._caso.eventos
        ]
        return {"eventos": eventos}, [e.id for e in self._caso.eventos]

    def _listar_movimientos(self, pedido: PedidoMovimientos) -> tuple[Any, list[str]]:
        desde = self._caso.alerta.creada_el - timedelta(days=pedido.dias)
        lista = [m for m in reversed(self._caso.movimientos) if m.fecha >= desde]
        entradas = sum(m.sentido == Sentido.ENTRADA for m in lista)
        resumen = {"total": len(lista), "entradas": entradas, "salidas": len(lista) - entradas}
        return {**resumen, "movimientos": [self._fila(m) for m in lista]}, [m.id for m in lista]

    def _buscar_politicas(self, pedido: PedidoPoliticas) -> tuple[Any, list[str]]:
        halladas = self._buscador.buscar(pedido.consulta)
        return {"politicas": [p.model_dump() for p in halladas]}, [p.id for p in halladas]
