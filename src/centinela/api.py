"""API HTTP. No expone etiquetas ni escenarios: quien investiga no puede ver la respuesta."""

import os
from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from langgraph.checkpoint.memory import InMemorySaver

from centinela.agente.grafo import construir
from centinela.agente.politicas import BuscadorEnMemoria
from centinela.agente.servicio import (
    AunInvestigando,
    DecisionHumana,
    Investigacion,
    LimiteAlcanzado,
    RegistroEnMemoria,
    Servicio,
    YaDecidida,
)
from centinela.agente.simulado import ModeloSimulado
from centinela.analisis import Senales, calcular
from centinela.dominio import Caso, Casos, Conjunto, Inmutable
from centinela.generador import generar
from centinela.recepcion import Buzon, BuzonEnMemoria, TodosLosCasos, crear_rutas
from centinela.reglas import ResultadoReglas, evaluar

SAL = os.environ.get("CENTINELA_SAL", "")


class ResumenCaso(Inmutable):
    id: str
    titular: str
    ciudad: str
    monto_centimos: int
    motivo: str
    creada_el: datetime


class PaginaCasos(Inmutable):
    total: int
    casos: list[ResumenCaso]


class PedidoInvestigacion(Inmutable):
    caso_id: str


def _visitante(request: Request) -> str:
    """Un resumen que cambia cada día. Sirve para contar, no para reconocer a nadie después."""
    ip = request.client.host if request.client else ""
    return sha256(f"{SAL}{datetime.now(UTC).date()}{ip}".encode()).hexdigest()[:16]


def servicio_en_memoria(casos: Casos) -> Servicio:
    modelo = ModeloSimulado()
    grafo = construir(casos, modelo, BuscadorEnMemoria(), InMemorySaver())
    return Servicio(grafo, RegistroEnMemoria(), modelo.nombre)


def crear_app(
    conjunto: Conjunto | None = None,
    servicio: Servicio | None = None,
    buzon: Buzon | None = None,
    secreto: str | None = None,
) -> FastAPI:
    """Sin secreto no hay rutas para recibir alertas de otros sistemas."""
    datos = conjunto or generar()
    recibidas = buzon or BuzonEnMemoria()
    agente = servicio or servicio_en_memoria(TodosLosCasos(datos, recibidas))
    app = FastAPI(title="Centinela", version="0.1.0")

    if secreto:
        app.include_router(crear_rutas(agente, recibidas, secreto))

    def buscar(caso_id: str) -> Caso:
        caso = datos.caso(caso_id)
        if caso is None:
            raise HTTPException(404, "El caso no existe")
        return caso

    CasoPedido = Annotated[Caso, Depends(buscar)]

    @app.get("/salud")
    def salud() -> dict[str, str]:
        return {"estado": "ok"}

    @app.get("/casos")
    def listar(
        limite: Annotated[int, Query(ge=1, le=200)] = 20,
        desde: Annotated[int, Query(ge=0)] = 0,
    ) -> PaginaCasos:
        return PaginaCasos(
            total=len(datos.casos),
            casos=[
                ResumenCaso(
                    id=c.id,
                    titular=c.cuenta.titular,
                    ciudad=c.cuenta.ciudad,
                    monto_centimos=c.movimiento_alertado.monto_centimos,
                    motivo=c.alerta.motivo,
                    creada_el=c.alerta.creada_el,
                )
                for c in datos.casos[desde : desde + limite]
            ],
        )

    @app.get("/casos/{caso_id}")
    def detalle(caso: CasoPedido) -> Caso:
        return caso

    @app.get("/casos/{caso_id}/senales")
    def senales(caso: CasoPedido) -> Senales:
        return calcular(caso)

    @app.get("/casos/{caso_id}/reglas")
    def reglas(caso: CasoPedido) -> ResultadoReglas:
        return evaluar(caso)

    @app.post("/investigaciones", status_code=202)
    def investigar(
        pedido: PedidoInvestigacion, tareas: BackgroundTasks, request: Request
    ) -> Investigacion:
        buscar(pedido.caso_id)
        try:
            abierta = agente.abrir(pedido.caso_id, _visitante(request))
        except LimiteAlcanzado as e:
            raise HTTPException(429, str(e)) from e
        tareas.add_task(agente.avanzar, abierta.id)
        return abierta

    @app.get("/investigaciones/{id_}")
    def ver_investigacion(id_: UUID) -> Investigacion:
        investigacion = agente.ver(id_)
        if investigacion is None:
            raise HTTPException(404, "La investigación no existe")
        return investigacion

    @app.post("/investigaciones/{id_}/decision")
    def decidir(id_: UUID, decision: DecisionHumana) -> Investigacion:
        try:
            return agente.decidir(id_, decision)
        except LookupError as e:
            raise HTTPException(404, "La investigación no existe") from e
        except AunInvestigando as e:
            raise HTTPException(409, "El agente todavía está investigando") from e
        except YaDecidida as e:
            raise HTTPException(409, "Otra persona ya decidió este caso") from e

    return app
