from concurrent.futures import ThreadPoolExecutor

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from centinela.agente import grafo, servicio
from centinela.agente.politicas import BuscadorEnMemoria
from centinela.agente.postgres import Fondo, RegistroPostgres
from centinela.agente.servicio import (
    LimiteAlcanzado,
    Limites,
    Registro,
    RegistroEnMemoria,
    Servicio,
)
from centinela.generador import generar
from tests.guion import Guion, Paso, pide, veredicto

CONJUNTO = generar()
CASO = CONJUNTO.casos[0]


@pytest.fixture(params=["memoria", pytest.param("postgres", marks=pytest.mark.bd)])
def registro(request: pytest.FixtureRequest) -> Registro:
    if request.param == "memoria":
        return RegistroEnMemoria()
    fondo: Fondo = request.getfixturevalue("fondo")
    with fondo.connection() as c:
        c.execute("TRUNCATE investigacion CASCADE")
    return RegistroPostgres(fondo)


def armar(registro: Registro, limites: Limites, *pasos: Paso) -> Servicio:
    g = grafo.construir(CONJUNTO, Guion(*pasos), BuscadorEnMemoria(), InMemorySaver())
    return Servicio(g, registro, "guion", limites=limites, reserva_usd=0.75)


def test_por_visitante(registro: Registro) -> None:
    s = armar(registro, Limites(por_visitante=2, usd_por_dia=100))
    s.abrir(CASO.id, "ana")
    s.abrir(CASO.id, "ana")
    with pytest.raises(LimiteAlcanzado, match="máximo"):
        s.abrir(CASO.id, "ana")
    s.abrir(CASO.id, "luis")


def test_la_reserva_se_ajusta_al_gasto_real(registro: Registro) -> None:
    pasos = [pide(("ver_alerta", {}), costo=0.02), veredicto(CASO.movimiento_alertado.id)]
    s = armar(registro, Limites(usd_por_dia=1.0), *pasos)
    primera = s.abrir(CASO.id)
    with pytest.raises(LimiteAlcanzado, match="presupuesto"):
        s.abrir(CASO.id)
    s.avanzar(primera.id)
    s.abrir(CASO.id)  # 0,02 gastados + 0,75 apartados


def test_pedidos_a_la_vez_no_pasan_el_tope(registro: Registro) -> None:
    s = armar(registro, Limites(por_visitante=100, usd_por_dia=2.0))

    def intentar(_: int) -> bool:
        try:
            s.abrir(CASO.id)
        except LimiteAlcanzado:
            return False
        return True

    with ThreadPoolExecutor(8) as hilos:
        assert sum(hilos.map(intentar, range(16))) == 2


def test_trazas_sin_contenido(monkeypatch: pytest.MonkeyPatch) -> None:
    memoria = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(memoria))
    trazador = proveedor.get_tracer("prueba")
    monkeypatch.setattr(grafo, "trazador", trazador)
    monkeypatch.setattr(servicio, "trazador", trazador)
    pasos = [pide(("ver_alerta", {}), costo=0.02), veredicto(CASO.movimiento_alertado.id)]
    armar(RegistroEnMemoria(), Limites(), *pasos).investigar(CASO.id)
    tramos = memoria.get_finished_spans()
    assert sorted(t.name for t in tramos) == ["herramienta", "investigacion", "modelo", "modelo"]
    raiz = next(t for t in tramos if t.name == "investigacion")
    assert all(t.parent and t.parent.span_id == raiz.context.span_id for t in tramos if t != raiz)
    assert CASO.cuenta.titular not in str([dict(t.attributes or {}) for t in tramos])
