"""Contra un PostgreSQL de verdad."""

import subprocess
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from langgraph.checkpoint.postgres import PostgresSaver

from centinela.agente.grafo import construir
from centinela.agente.modelo import Modelo, Respuesta
from centinela.agente.politicas import BuscadorEnMemoria
from centinela.agente.postgres import BuscadorPostgres, Fondo, RegistroPostgres, abrir, preparar
from centinela.agente.servicio import DecisionHumana, Servicio, Situacion, YaDecidida
from centinela.agente.simulado import ModeloSimulado
from centinela.agente.veredicto import Decision
from centinela.generador import generar
from centinela.politicas_cli import PREGUNTAS, aciertos
from tests.guion import Guion, pide, veredicto

pytestmark = pytest.mark.bd
CONJUNTO = generar()
CASO = CONJUNTO.casos[0]
SI = DecisionHumana(decision=Decision.FRAUDE, persona="Rosa", comentario="Llamé al titular")


def servicio(fondo: Fondo, modelo: Modelo | None = None) -> Servicio:
    modelo = modelo or ModeloSimulado()
    grafo = construir(CONJUNTO, modelo, BuscadorPostgres(fondo), preparar(fondo))
    return Servicio(grafo, RegistroPostgres(fondo), modelo.nombre)


OTRO_PROCESO = """
import sys
from tests.test_postgres import CASO, servicio
from centinela.agente.postgres import abrir
with abrir(sys.argv[1]) as fondo:
    print(servicio(fondo).investigar(CASO.id).id)
"""


def test_un_caso_en_espera_sobrevive_a_un_reinicio(url_bd: str) -> None:
    """Un proceso investiga y muere. Otro, sin nada en memoria, recibe la decisión."""
    hecho = subprocess.run(  # noqa: S603
        [sys.executable, "-c", OTRO_PROCESO, url_bd], capture_output=True, text=True, timeout=180
    )
    assert hecho.returncode == 0, hecho.stderr
    id_ = UUID(hecho.stdout.strip())
    with abrir(url_bd) as fondo:
        s = servicio(fondo, Guion())  # sin pasos: si volviera a llamar al modelo, fallaría
        antes = s.ver(id_)
        assert antes is not None
        assert antes.situacion == Situacion.ESPERANDO
        assert antes.veredicto is not None
        despues = s.decidir(id_, SI)
        assert despues.situacion == Situacion.CERRADA
        assert despues.veredicto == antes.veredicto
        assert despues.decision == SI


def test_retoma_una_investigacion_cortada(fondo: Fondo) -> None:
    corte = Guion(pide(("ver_alerta", {})), RuntimeError("se fue la luz"))
    s = servicio(fondo, corte)
    id_ = s.abrir(CASO.id).id
    with pytest.raises(RuntimeError):
        s.avanzar(id_)
    seguido = Guion(veredicto(CASO.movimiento_alertado.id))
    nuevo = servicio(fondo, seguido)
    assert nuevo.retomar_pendientes() == 1
    i = nuevo.ver(id_)
    assert i is not None
    assert i.situacion == Situacion.ESPERANDO
    assert i.uso.llamadas == 2  # la primera llamada no se repite ni se paga dos veces
    assert nuevo.retomar_pendientes() == 0


def test_lo_pagado_se_guarda_antes_de_seguir(fondo: Fondo, monkeypatch: pytest.MonkeyPatch) -> None:
    """Con la base lenta, un corte en la segunda llamada no puede perder la primera."""
    guardar = PostgresSaver.put

    def guardar_lento(*datos: Any, **mas: Any) -> Any:
        time.sleep(0.5)
        return guardar(*datos, **mas)

    monkeypatch.setattr(PostgresSaver, "put", guardar_lento)
    lector = servicio(fondo)
    guardadas: list[int] = []

    def segunda(_: list[dict[str, Any]]) -> Respuesta:
        vista = lector.ver(id_)
        assert vista is not None
        guardadas.append(vista.uso.llamadas)
        return veredicto(CASO.movimiento_alertado.id)

    s = servicio(fondo, Guion(pide(("ver_alerta", {})), segunda))
    id_ = s.abrir(CASO.id).id
    s.avanzar(id_)
    assert guardadas == [1]


def test_solo_una_persona_decide(fondo: Fondo) -> None:
    s = servicio(fondo)
    id_ = s.investigar(CASO.id).id

    def intentar(n: int) -> bool:
        try:
            s.decidir(id_, SI.model_copy(update={"persona": f"Persona {n}"}))
        except YaDecidida:
            return False
        return True

    with ThreadPoolExecutor(8) as hilos:
        assert sum(hilos.map(intentar, range(8))) == 1


def test_busqueda_de_texto(fondo: Fondo) -> None:
    total, _ = aciertos(BuscadorPostgres(fondo))
    assert total >= MINIMO
    # Con 14 políticas, contar raíces gana al texto completo. Por eso es el modo por defecto.
    assert aciertos(BuscadorEnMemoria())[0] == 28
    assert BuscadorPostgres(fondo).buscar("el la los de") == []
    assert BuscadorPostgres(fondo).buscar("'; DROP TABLE politica; --") == []
    assert len(PREGUNTAS) == 30


MINIMO = 23


class IncrustadorDePrueba:
    """Un eje por política: la consulta «7» apunta a la séptima. Prueba el SQL, no la calidad."""

    dimensiones = 14

    def __call__(self, textos: Sequence[str]) -> list[list[float]]:
        if len(textos) == 1:
            n = int(textos[0]) - 1
            return [[1.0 if i == n else 0.01 for i in range(14)]]
        return [[1.0 if i == n else 0.0 for i in range(14)] for n in range(len(textos))]


def test_busqueda_por_vectores(fondo: Fondo) -> None:
    b = BuscadorPostgres(fondo, "vectores", IncrustadorDePrueba())
    assert b.buscar("7", 1)[0].id == "POL-07"
    with pytest.raises(ValueError, match="necesita"):
        BuscadorPostgres(fondo, "hibrido")


def test_busqueda_hibrida(fondo: Fondo) -> None:
    b = BuscadorPostgres(fondo, "hibrido", IncrustadorDePrueba())
    assert b.buscar("9", 1)[0].id == "POL-09"


def test_memoria_y_postgres_no_se_contradicen_en_lo_facil(fondo: Fondo) -> None:
    for b in (BuscadorEnMemoria(), BuscadorPostgres(fondo)):
        assert "POL-01" in [p.id for p in b.buscar("aviso de viaje")]
