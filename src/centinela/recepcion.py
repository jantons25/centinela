"""Alertas que llegan de otro sistema. Cada pedido viene firmado con un secreto compartido."""

import hmac
import re
import time
from hashlib import sha256
from threading import Lock
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import ValidationError

from centinela.agente.servicio import (
    AunInvestigando,
    DecisionHumana,
    Investigacion,
    LimiteAlcanzado,
    Servicio,
    YaDecidida,
)
from centinela.dominio import Caso, Conjunto

ENCABEZADO = "X-Centinela-Firma"
TOLERANCIA_SEGUNDOS = 300
MAXIMO_BYTES = 512 * 1024
MAXIMO_MOVIMIENTOS = 500
# CASO- queda reservado para los datos propios de la demo.
_ID = re.compile(r"(?!CASO-)[A-Z]{2,6}-[A-Za-z0-9-]{1,40}")


class Buzon(Protocol):
    def guardar(self, caso: Caso) -> None:
        """Si ya estaba, conserva el primero."""
        ...

    def caso(self, caso_id: str) -> Caso | None: ...
    def enlazar(self, caso_id: str, investigacion: UUID) -> None: ...
    def investigacion(self, caso_id: str) -> UUID | None: ...


class BuzonEnMemoria:
    def __init__(self) -> None:
        self._casos: dict[str, Caso] = {}
        self._investigaciones: dict[str, UUID] = {}

    def guardar(self, caso: Caso) -> None:
        self._casos.setdefault(caso.id, caso)

    def caso(self, caso_id: str) -> Caso | None:
        return self._casos.get(caso_id)

    def enlazar(self, caso_id: str, investigacion: UUID) -> None:
        self._investigaciones[caso_id] = investigacion

    def investigacion(self, caso_id: str) -> UUID | None:
        return self._investigaciones.get(caso_id)


class TodosLosCasos:
    """Los inventados de la demo y los recibidos, en un solo lugar para el agente."""

    def __init__(self, conjunto: Conjunto, buzon: Buzon) -> None:
        self._conjunto = conjunto
        self._buzon = buzon

    def caso(self, caso_id: str) -> Caso | None:
        return self._conjunto.caso(caso_id) or self._buzon.caso(caso_id)


def firmar(secreto: str, momento: int, metodo: str, ruta: str, cuerpo: bytes) -> str:
    """Incluye método y ruta: una firma capturada no sirve para pedir otra cosa."""
    mensaje = f"{momento}.{metodo}.{ruta}.".encode() + cuerpo
    return f"t={momento},v1={hmac.new(secreto.encode(), mensaje, sha256).hexdigest()}"


def _firma_valida(secreto: str, encabezado: str, metodo: str, ruta: str, cuerpo: bytes) -> bool:
    partes = re.fullmatch(r"t=(\d{1,12}),v1=[0-9a-f]{64}", encabezado)
    if partes is None or abs(time.time() - int(partes[1])) > TOLERANCIA_SEGUNDOS:
        return False
    return hmac.compare_digest(encabezado, firmar(secreto, int(partes[1]), metodo, ruta, cuerpo))


def _leer(cuerpo: bytes) -> Caso:
    try:
        caso = Caso.model_validate_json(cuerpo)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_input=False)) from e
    fechas = [
        caso.alerta.creada_el,
        caso.cuenta.abierta_el,
        *(m.fecha for m in caso.movimientos),
        *(e.fecha for e in caso.eventos),
    ]
    if not _ID.fullmatch(caso.id):
        raise HTTPException(422, "El identificador del caso no es válido")
    if len(caso.movimientos) > MAXIMO_MOVIMIENTOS:
        raise HTTPException(422, f"Un caso admite hasta {MAXIMO_MOVIMIENTOS} movimientos")
    if caso.alerta.movimiento_id not in {m.id for m in caso.movimientos}:
        raise HTTPException(422, "El movimiento alertado no está en la lista de movimientos")
    if any(f.tzinfo is None for f in fechas):
        raise HTTPException(422, "Las fechas deben indicar su zona horaria")
    en_orden = tuple(sorted(caso.movimientos, key=lambda m: m.fecha))
    return caso.model_copy(update={"movimientos": en_orden})


def crear_rutas(servicio: Servicio, buzon: Buzon, secreto: str) -> APIRouter:
    rutas = APIRouter(prefix="/alertas", tags=["alertas"])
    cerrojo = Lock()  # Supone un solo servidor, igual que retomar_pendientes.

    async def cuerpo_firmado(request: Request) -> bytes:
        cuerpo = b""
        async for trozo in request.stream():
            cuerpo += trozo
            if len(cuerpo) > MAXIMO_BYTES:
                raise HTTPException(413, "La alerta es demasiado grande")
        firma = request.headers.get(ENCABEZADO, "")
        if not _firma_valida(secreto, firma, request.method, request.url.path, cuerpo):
            raise HTTPException(401, "La firma no es válida")
        return cuerpo

    Cuerpo = Annotated[bytes, Depends(cuerpo_firmado)]

    def buscar(caso_id: str) -> UUID:
        id_ = buzon.investigacion(caso_id)
        if id_ is None:
            raise HTTPException(404, "La alerta no existe")
        return id_

    @rutas.post("", status_code=202)
    def recibir(cuerpo: Cuerpo, tareas: BackgroundTasks) -> Investigacion:
        """Recibir dos veces la misma alerta devuelve la misma investigación."""
        caso = _leer(cuerpo)
        with cerrojo:
            previa = buzon.investigacion(caso.id)
            if previa and (investigacion := servicio.ver(previa)):
                return investigacion
            buzon.guardar(caso)
            try:
                abierta = servicio.abrir(caso.id, visitante="alertas")
            except LimiteAlcanzado as e:
                raise HTTPException(429, str(e)) from e
            buzon.enlazar(caso.id, abierta.id)
        tareas.add_task(servicio.avanzar, abierta.id)
        return abierta

    @rutas.get("/{caso_id}")
    def ver(caso_id: str, _: Cuerpo) -> Investigacion:
        investigacion = servicio.ver(buscar(caso_id))
        if investigacion is None:
            raise HTTPException(404, "La alerta no existe")
        return investigacion

    @rutas.post("/{caso_id}/decision")
    def decidir(caso_id: str, cuerpo: Cuerpo) -> Investigacion:
        try:
            decision = DecisionHumana.model_validate_json(cuerpo)
        except ValidationError as e:
            raise HTTPException(422, e.errors(include_url=False, include_input=False)) from e
        try:
            return servicio.decidir(buscar(caso_id), decision)
        except AunInvestigando as e:
            raise HTTPException(409, "El agente todavía está investigando") from e
        except YaDecidida as e:
            raise HTTPException(409, "Otra persona ya decidió este caso") from e

    return rutas
