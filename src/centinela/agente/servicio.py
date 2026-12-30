"""Abre investigaciones, las recupera y registra la decisión de una persona, una sola vez."""

from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from threading import Lock
from typing import Any, Protocol
from uuid import UUID, uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from pydantic import Field

from centinela.agente.grafo import Estado, inicio, uso_total
from centinela.agente.modelo import Uso
from centinela.agente.trazas import trazador
from centinela.agente.veredicto import Decision, Veredicto
from centinela.dominio import Inmutable


class Situacion(StrEnum):
    INVESTIGANDO = "investigando"
    ESPERANDO = "esperando_decision"
    CERRADA = "cerrada"


class DecisionHumana(Inmutable):
    decision: Decision
    persona: str = Field(min_length=2, max_length=80)
    comentario: str = Field(default="", max_length=500)


class Paso(Inmutable):
    herramienta: str
    datos: dict[str, Any]
    resultado: str
    es_error: bool


class Investigacion(Inmutable):
    id: UUID
    caso_id: str
    modelo: str
    abierta_el: datetime
    situacion: Situacion
    veredicto: Veredicto | None
    sin_veredicto_porque: str | None
    pasos: list[Paso]
    uso: Uso
    decision: DecisionHumana | None


class Ficha(Inmutable):
    id: UUID
    caso_id: str
    modelo: str
    abierta_el: datetime


class YaDecidida(Exception):
    pass


class AunInvestigando(Exception):
    pass


class LimiteAlcanzado(Exception):
    """El mensaje se muestra tal cual a quien usa la demo."""


# Lo que se aparta al abrir un caso: su tope más una última llamada que pueda pasarse.
RESERVA_USD = 0.75


class Limites(Inmutable):
    por_visitante: int = 20
    usd_por_dia: float = 2.0

    def revisar(self, abiertas_hoy: int, usd_hoy: float, reserva: float) -> None:
        if abiertas_hoy >= self.por_visitante:
            raise LimiteAlcanzado("Llegaste al máximo de investigaciones por hoy")
        if reserva and usd_hoy + reserva > self.usd_por_dia:
            raise LimiteAlcanzado("Se agotó el presupuesto de hoy; vuelve mañana")


class Registro(Protocol):
    def abrir(self, ficha: Ficha, visitante: str, reserva_usd: float, limites: Limites) -> None:
        """Revisa los límites y aparta el gasto en un solo paso."""
        ...

    def anotar_gasto(self, id_: UUID, usd: float) -> None: ...
    def leer(self, id_: UUID) -> Ficha | None: ...
    def sin_decidir(self) -> list[Ficha]: ...
    def decidir(self, id_: UUID, decision: DecisionHumana) -> DecisionHumana:
        """Guarda la decisión si no había otra. Devuelve siempre la que quedó guardada."""
        ...

    def decision(self, id_: UUID) -> DecisionHumana | None: ...


class RegistroEnMemoria:
    def __init__(self) -> None:
        self._fichas: dict[UUID, Ficha] = {}
        self._decisiones: dict[UUID, DecisionHumana] = {}
        self._gastos: dict[UUID, float] = {}
        self._visitantes: dict[UUID, str] = {}
        self._cerrojo = Lock()

    def abrir(self, ficha: Ficha, visitante: str, reserva_usd: float, limites: Limites) -> None:
        with self._cerrojo:
            hoy = [
                i for i, f in self._fichas.items() if f.abierta_el.date() == ficha.abierta_el.date()
            ]
            abiertas = sum(self._visitantes[i] == visitante for i in hoy)
            limites.revisar(abiertas, sum(self._gastos[i] for i in hoy), reserva_usd)
            self._fichas[ficha.id] = ficha
            self._gastos[ficha.id] = reserva_usd
            self._visitantes[ficha.id] = visitante

    def anotar_gasto(self, id_: UUID, usd: float) -> None:
        self._gastos[id_] = usd

    def leer(self, id_: UUID) -> Ficha | None:
        return self._fichas.get(id_)

    def sin_decidir(self) -> list[Ficha]:
        return [f for f in self._fichas.values() if f.id not in self._decisiones]

    def decidir(self, id_: UUID, decision: DecisionHumana) -> DecisionHumana:
        with self._cerrojo:
            return self._decisiones.setdefault(id_, decision)

    def decision(self, id_: UUID) -> DecisionHumana | None:
        return self._decisiones.get(id_)


Grafo = CompiledStateGraph[Estado, None, Estado, Estado]


class Servicio:
    def __init__(
        self,
        grafo: Grafo,
        registro: Registro,
        modelo: str,
        *,
        limites: Limites | None = None,
        reserva_usd: float = 0.0,
        reloj: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._grafo = grafo
        self._registro = registro
        self._modelo = modelo
        self._limites = limites or Limites()
        self._reserva_usd = reserva_usd
        self._reloj = reloj

    @staticmethod
    def _hilo(id_: UUID) -> RunnableConfig:
        return {"configurable": {"thread_id": str(id_)}, "recursion_limit": 60}

    def abrir(self, caso_id: str, visitante: str = "local") -> Investigacion:
        ficha = Ficha(id=uuid4(), caso_id=caso_id, modelo=self._modelo, abierta_el=self._reloj())
        self._registro.abrir(ficha, visitante, self._reserva_usd, self._limites)
        return self._armar(ficha)

    def avanzar(self, id_: UUID) -> Investigacion:
        """Empieza o retoma la investigación hasta que toca esperar a una persona."""
        ficha = self._registro.leer(id_)
        if ficha is None:
            raise LookupError(id_)
        foto = self._grafo.get_state(self._hilo(id_))
        if foto.interrupts or (foto.values and not foto.next):
            return self._armar(ficha)
        with trazador.start_as_current_span("investigacion") as tramo:
            tramo.set_attribute("centinela.caso", ficha.caso_id)
            tramo.set_attribute("langfuse.session.id", str(id_))
            # «sync»: guarda cada paso antes de empezar el siguiente. Por defecto se guarda en
            # segundo plano, y un corte en ese instante haría pagar dos veces la misma llamada.
            self._grafo.invoke(
                None if foto.values else inicio(ficha.caso_id), self._hilo(id_), durability="sync"
            )
        investigacion = self._armar(ficha)
        self._registro.anotar_gasto(id_, investigacion.uso.costo_usd)
        return investigacion

    def investigar(self, caso_id: str) -> Investigacion:
        return self.avanzar(self.abrir(caso_id).id)

    def retomar_pendientes(self) -> int:
        """Al arrancar: termina lo que un apagón dejó a medias. Supone un solo servidor."""
        cortadas = [
            f.id
            for f in self._registro.sin_decidir()
            if not self._grafo.get_state(self._hilo(f.id)).interrupts
        ]
        for id_ in cortadas:
            self.avanzar(id_)
        return len(cortadas)

    def ver(self, id_: UUID) -> Investigacion | None:
        ficha = self._registro.leer(id_)
        return self._armar(ficha) if ficha else None

    def decidir(self, id_: UUID, decision: DecisionHumana) -> Investigacion:
        ficha = self._registro.leer(id_)
        if ficha is None:
            raise LookupError(id_)
        foto = self._grafo.get_state(self._hilo(id_))
        if not foto.interrupts and not foto.values.get("decision"):
            raise AunInvestigando(id_)
        # El registro decide quién llegó primero. Repetir la misma decisión no cambia nada, y
        # sirve para terminar un cierre que quedó a medias.
        if self._registro.decidir(id_, decision) != decision:
            raise YaDecidida(id_)
        if foto.interrupts:
            datos = decision.model_dump(mode="json")
            self._grafo.invoke(Command(resume=datos), self._hilo(id_), durability="sync")
        return self._armar(ficha)

    def _armar(self, ficha: Ficha) -> Investigacion:
        foto = self._grafo.get_state(self._hilo(ficha.id))
        estado: Estado = foto.values  # type: ignore[assignment]
        decision = self._registro.decision(ficha.id)
        if decision:
            situacion = Situacion.CERRADA
        else:
            situacion = Situacion.ESPERANDO if foto.interrupts else Situacion.INVESTIGANDO
        propuesta = estado.get("veredicto")
        return Investigacion(
            **ficha.model_dump(),
            situacion=situacion,
            veredicto=Veredicto.model_validate(propuesta) if propuesta else None,
            sin_veredicto_porque=estado.get("sin_veredicto_porque"),
            pasos=_pasos(estado),
            uso=uso_total(estado),
            decision=decision,
        )


def _pasos(estado: Estado) -> list[Paso]:
    pedidos: dict[str, dict[str, Any]] = {}
    pasos = []
    for mensaje in estado.get("mensajes", []):
        if isinstance(mensaje["content"], str):
            continue
        for b in mensaje["content"]:
            if b["type"] == "tool_use":
                pedidos[b["id"]] = b
            elif b["type"] == "tool_result":
                pedido = pedidos[b["tool_use_id"]]
                pasos.append(
                    Paso(
                        herramienta=pedido["name"],
                        datos=pedido["input"],
                        resultado=b["content"],
                        es_error=b["is_error"],
                    )
                )
    return pasos
