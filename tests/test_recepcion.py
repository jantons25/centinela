"""Alertas firmadas que llegan de otro sistema."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from centinela.agente.postgres import BuzonPostgres, Fondo
from centinela.api import crear_app
from centinela.dominio import Caso
from centinela.generador import generar
from centinela.recepcion import ENCABEZADO, MAXIMO_BYTES, firmar
from centinela.servidor import crear

SECRETO = "secreto-de-prueba-con-mas-de-32-letras"
EXTERNO = generar().casos[0].model_copy(update={"id": "QL-15"})


def pedir(
    cliente: TestClient,
    metodo: str,
    ruta: str,
    cuerpo: str = "",
    secreto: str = SECRETO,
    atraso: int = 0,
    ruta_firmada: str | None = None,
) -> httpx2.Response:
    firma = firmar(
        secreto, int(time.time()) - atraso, metodo, ruta_firmada or ruta, cuerpo.encode()
    )
    return cliente.request(metodo, ruta, content=cuerpo.encode(), headers={ENCABEZADO: firma})


@pytest.fixture
def cliente() -> TestClient:
    return TestClient(crear_app(secreto=SECRETO))


def test_de_la_alerta_a_la_decision(cliente: TestClient) -> None:
    recibida = pedir(cliente, "POST", "/alertas", EXTERNO.model_dump_json())
    assert recibida.status_code == 202
    lista = pedir(cliente, "GET", "/alertas/QL-15").json()
    assert lista["situacion"] == "esperando_decision"
    assert lista["veredicto"]["evidencias"]
    si = '{"decision": "fraude", "persona": "Olga Torres"}'
    assert pedir(cliente, "POST", "/alertas/QL-15/decision", si).json()["situacion"] == "cerrada"
    assert pedir(cliente, "POST", "/alertas/QL-15/decision", si).status_code == 200
    otra = '{"decision": "legitimo", "persona": "Olga Torres"}'
    assert pedir(cliente, "POST", "/alertas/QL-15/decision", otra).status_code == 409


def test_repetir_la_alerta_no_abre_otra_investigacion(cliente: TestClient) -> None:
    cuerpo = EXTERNO.model_dump_json()
    with ThreadPoolExecutor(8) as hilos:
        ids = list(
            hilos.map(lambda _: pedir(cliente, "POST", "/alertas", cuerpo).json()["id"], range(16))
        )
    assert len(set(ids)) == 1


@pytest.mark.parametrize(
    "trampa",
    [
        {"secreto": "otro-secreto-que-tambien-es-muy-largo"},
        {"atraso": 301},
        {"atraso": -301},
        {"ruta_firmada": "/alertas/QL-15"},
    ],
)
def test_una_firma_que_no_corresponde(cliente: TestClient, trampa: dict[str, Any]) -> None:
    r = pedir(cliente, "POST", "/alertas", EXTERNO.model_dump_json(), **trampa)
    assert r.status_code == 401


@pytest.mark.parametrize("firma", ["", "t=1,v1=", "v1=abc", "t=x,v1=" + "0" * 64])
def test_una_firma_ilegible(cliente: TestClient, firma: str) -> None:
    r = cliente.post("/alertas", content=EXTERNO.model_dump_json(), headers={ENCABEZADO: firma})
    assert r.status_code == 401


def test_el_cuerpo_alterado_no_pasa(cliente: TestClient) -> None:
    firma = firmar(SECRETO, int(time.time()), "POST", "/alertas", b"{}")
    r = cliente.post("/alertas", content=EXTERNO.model_dump_json(), headers={ENCABEZADO: firma})
    assert r.status_code == 401


def _con(**cambios: object) -> str:
    return EXTERNO.model_copy(update=cambios).model_dump_json()


@pytest.mark.parametrize(
    "cuerpo",
    [
        "{}",
        _con(id="CASO-0001"),
        _con(id="QL 15; DROP"),
        _con(movimientos=()),
        _con(cuenta=EXTERNO.cuenta.model_copy(update={"abierta_el": datetime(2026, 1, 1)})),
    ],
)
def test_alertas_mal_formadas(cliente: TestClient, cuerpo: str) -> None:
    assert pedir(cliente, "POST", "/alertas", cuerpo).status_code == 422


def test_una_alerta_enorme(cliente: TestClient) -> None:
    assert pedir(cliente, "POST", "/alertas", " " * (MAXIMO_BYTES + 1)).status_code == 413


def test_lo_recibido_no_es_publico(cliente: TestClient) -> None:
    pedir(cliente, "POST", "/alertas", EXTERNO.model_dump_json())
    assert cliente.get("/casos/QL-15").status_code == 404
    assert cliente.get("/casos").json()["total"] == 120
    assert cliente.post("/investigaciones", json={"caso_id": "QL-15"}).status_code == 404
    assert cliente.get("/alertas/QL-15").status_code == 401


def test_sin_secreto_no_hay_puerta() -> None:
    assert TestClient(crear_app()).post("/alertas", content="{}").status_code == 404


def test_un_secreto_corto_impide_arrancar(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CENTINELA_SECRETO", "corto")
    with pytest.raises(RuntimeError, match="32"):
        crear()


@pytest.mark.bd
def test_el_buzon_guarda_el_caso_entero(fondo: Fondo) -> None:
    buzon = BuzonPostgres(fondo)
    buzon.guardar(EXTERNO)
    buzon.guardar(EXTERNO.model_copy(update={"eventos": ()}))
    leido = buzon.caso("QL-15")
    assert isinstance(leido, Caso)
    assert leido == EXTERNO
    assert buzon.investigacion("QL-15") is None
    assert buzon.caso("QL-99") is None


@pytest.mark.bd
def test_sobrevive_a_un_reinicio(url_bd: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CENTINELA_BD", url_bd)
    monkeypatch.setenv("CENTINELA_SECRETO", SECRETO)
    monkeypatch.setenv("CENTINELA_MODELO", "simulado")
    caso = EXTERNO.model_copy(update={"id": "QL-77"})
    with TestClient(crear()) as cliente:
        primera = pedir(cliente, "POST", "/api/alertas", caso.model_dump_json()).json()["id"]
    with TestClient(crear()) as cliente:
        lista = pedir(cliente, "GET", "/api/alertas/QL-77").json()
        assert (lista["id"], lista["situacion"]) == (primera, "esperando_decision")


def test_la_firma_es_la_que_envia_quipu() -> None:
    """El mismo ejemplo está en las pruebas de quipu-ledger: si un lado cambia, el otro lo nota."""
    cuerpo = '{"id":"QL-1","ñ":1}'.encode()
    esperada = "dd6e282cdd17cfa9efd58281cf52e5634af2696544093eb5729eb0ec1491de05"
    assert (
        firmar(SECRETO, 1767225600, "POST", "/api/alertas", cuerpo) == f"t=1767225600,v1={esperada}"
    )
