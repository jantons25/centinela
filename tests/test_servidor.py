from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from centinela.servidor import crear


def test_en_memoria(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<h1>hola</h1>")
    monkeypatch.setenv("CENTINELA_WEB", str(tmp_path))
    monkeypatch.delenv("CENTINELA_BD", raising=False)
    monkeypatch.delenv("CENTINELA_MODELO", raising=False)
    assert TestClient(crear()).get("/api/salud").status_code == 200
    assert "hola" in TestClient(crear()).get("/").text
    assert TestClient(crear()).get("/api/nada").status_code == 404
    monkeypatch.setenv("CENTINELA_MODELO", "claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "falsa")
    with pytest.raises(RuntimeError, match="CENTINELA_BD"):
        crear()


@pytest.mark.bd
def test_con_postgres(url_bd: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CENTINELA_BD", url_bd)
    monkeypatch.setenv("CENTINELA_MODELO", "simulado")
    with TestClient(crear()) as cliente:
        id_ = cliente.post("/api/investigaciones", json={"caso_id": "CASO-0002"}).json()["id"]
    with TestClient(crear()) as cliente:
        i = cliente.get(f"/api/investigaciones/{id_}").json()
        assert i["situacion"] == "esperando_decision"
