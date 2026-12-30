import pytest
from fastapi.testclient import TestClient

from centinela.api import crear_app
from centinela.generador import ESCENARIOS

CLIENTE = TestClient(crear_app())


def test_salud() -> None:
    assert CLIENTE.get("/salud").json() == {"estado": "ok"}


def test_lista_paginada() -> None:
    pagina = CLIENTE.get("/casos", params={"limite": 5, "desde": 118}).json()
    assert pagina["total"] == 120
    assert [c["id"] for c in pagina["casos"]] == ["CASO-0119", "CASO-0120"]


@pytest.mark.parametrize("limite", [0, 101, "x"])
def test_limite_invalido(limite: object) -> None:
    assert CLIENTE.get("/casos", params={"limite": str(limite)}).status_code == 422


@pytest.mark.parametrize("ruta", ["", "/senales", "/reglas"])
def test_caso_inexistente(ruta: str) -> None:
    assert CLIENTE.get(f"/casos/CASO-9999{ruta}").status_code == 404


def test_la_api_nunca_muestra_la_respuesta() -> None:
    rutas = CLIENTE.get("/openapi.json").json()["paths"]
    assert not [r for r in rutas if "etiqueta" in r]
    for caso in CLIENTE.get("/casos", params={"limite": 100}).json()["casos"][:30]:
        for sufijo in ("", "/senales", "/reglas"):
            texto = CLIENTE.get(f"/casos/{caso['id']}{sufijo}").text
            assert "es_fraude" not in texto or sufijo == "/reglas"
            assert not [e for e in ESCENARIOS if e in texto]


def test_investigar_y_decidir() -> None:
    r = CLIENTE.post("/investigaciones", json={"caso_id": "CASO-0001"})
    assert r.status_code == 202
    ruta = f"/investigaciones/{r.json()['id']}"
    i = CLIENTE.get(ruta).json()
    assert i["situacion"] == "esperando_decision"
    assert i["modelo"] == "simulado"
    si = {"decision": "fraude", "persona": "Rosa"}
    assert CLIENTE.post(f"{ruta}/decision", json=si).json()["situacion"] == "cerrada"
    otra = CLIENTE.post(f"{ruta}/decision", json=si | {"persona": "Luis"})
    assert otra.status_code == 409


def test_investigar_mal() -> None:
    nadie = "/investigaciones/00000000-0000-0000-0000-000000000000"
    assert CLIENTE.post("/investigaciones", json={"caso_id": "X"}).status_code == 404
    assert CLIENTE.get(nadie).status_code == 404
    si = {"decision": "fraude", "persona": "Rosa"}
    assert CLIENTE.post(f"{nadie}/decision", json=si).status_code == 404
    assert CLIENTE.post(f"{nadie}/decision", json=si | {"persona": ""}).status_code == 422


def test_limite_por_visitante() -> None:
    cliente = TestClient(crear_app())
    codigos = [
        cliente.post("/investigaciones", json={"caso_id": "CASO-0001"}).status_code
        for _ in range(21)
    ]
    assert codigos == [202] * 20 + [429]
