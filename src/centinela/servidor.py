"""Arma la aplicación a partir de variables de entorno. Es el único lugar que las lee."""

import logging
import os
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from threading import Thread

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from centinela.agente.grafo import construir
from centinela.agente.modelo import Modelo, ModeloClaude
from centinela.agente.politicas import BuscadorEnMemoria
from centinela.agente.postgres import BuzonPostgres, RegistroPostgres, abrir, preparar
from centinela.agente.servicio import RESERVA_USD, Limites, Servicio
from centinela.agente.simulado import NOMBRE, ModeloSimulado
from centinela.agente.trazas import activar
from centinela.api import crear_app
from centinela.generador import generar
from centinela.recepcion import TodosLosCasos

log = logging.getLogger("centinela")


def elegir_modelo(nombre: str) -> Modelo:
    return ModeloSimulado() if nombre == NOMBRE else ModeloClaude(nombre)


def crear() -> FastAPI:
    """Para uvicorn --factory. La API en /api y, si está compilada, la interfaz en /."""
    api, vida = _crear_api()
    raiz = FastAPI(lifespan=vida, openapi_url=None)
    raiz.mount("/api", api)
    web = Path(os.environ.get("CENTINELA_WEB", "web/dist"))
    if web.is_dir():
        raiz.mount("/", StaticFiles(directory=web, html=True))
    return raiz


Vida = Callable[[FastAPI], AbstractAsyncContextManager[None]]


def _crear_api() -> tuple[FastAPI, Vida | None]:
    """Sin CENTINELA_BD todo queda en memoria."""
    url = os.environ.get("CENTINELA_BD")
    modelo = elegir_modelo(os.environ.get("CENTINELA_MODELO", NOMBRE))
    secreto = os.environ.get("CENTINELA_SECRETO") or None
    if secreto and len(secreto) < 32:
        raise RuntimeError("CENTINELA_SECRETO debe tener al menos 32 caracteres")
    activar()
    conjunto = generar()
    if url is None:
        if modelo.nombre != NOMBRE:
            raise RuntimeError("Un modelo de pago necesita CENTINELA_BD para no perder lo gastado")
        return crear_app(conjunto, secreto=secreto), None

    contexto = abrir(url)
    fondo = contexto.__enter__()
    guardado = preparar(fondo)
    buzon = BuzonPostgres(fondo)
    casos = TodosLosCasos(conjunto, buzon)
    servicio = Servicio(
        construir(casos, modelo, BuscadorEnMemoria(), guardado),
        RegistroPostgres(fondo),
        modelo.nombre,
        limites=Limites(
            por_visitante=int(os.environ.get("CENTINELA_POR_VISITANTE", "20")),
            usd_por_dia=float(os.environ.get("CENTINELA_USD_POR_DIA", "2")),
        ),
        reserva_usd=0.0 if modelo.nombre == NOMBRE else RESERVA_USD,
    )

    def retomar() -> None:
        try:
            if n := servicio.retomar_pendientes():
                log.warning("Se retomaron %d investigaciones cortadas", n)
        except Exception:
            log.exception("No se pudieron retomar las investigaciones cortadas")

    @asynccontextmanager
    async def vida(_: FastAPI) -> AsyncIterator[None]:
        Thread(target=retomar, daemon=True).start()
        yield
        contexto.__exit__(None, None, None)

    return crear_app(conjunto, servicio, buzon, secreto), vida
