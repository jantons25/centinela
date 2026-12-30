import pytest
from fastapi.testclient import TestClient

from centinela.servidor import crear


def test_en_memoria(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CENTINELA_BD", raising=False)
    monkeypatch.delenv("CENTINELA_MODELO", raising=False)
    assert TestClient(crear()).get("/salud").status_code == 200
    monkeypatch.setenv("CENTINELA_MODELO", "claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "falsa")
    with pytest.raises(RuntimeError, match="CENTINELA_BD"):
        crear()


@pytest.mark.bd
def test_con_postgres(url_bd: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CENTINELA_BD", url_bd)
    monkeypatch.setenv("CENTINELA_MODELO", "simulado")
    with TestClient(crear()) as cliente:
        id_ = cliente.post("/investigaciones", json={"caso_id": "CASO-0002"}).json()["id"]
    with TestClient(crear()) as cliente:
        i = cliente.get(f"/investigaciones/{id_}").json()
        assert i["situacion"] == "esperando_decision"
