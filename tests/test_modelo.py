import json
import os
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest

from centinela.agente.modelo import ErrorDeModelo, ModeloClaude, costo
from centinela.agente.veredicto import definicion

PENSAMIENTO = {"type": "thinking", "thinking": "", "signature": "abc=="}
PEDIDO = {"type": "tool_use", "id": "toolu_1", "name": "ver_alerta", "input": {}}


def con_respuesta(estado: int, cuerpo: dict[str, Any], recibido: list[Any]) -> ModeloClaude:
    def responder(pedido: httpx2.Request) -> httpx2.Response:
        recibido.append(json.loads(pedido.content))
        return httpx2.Response(estado, json=cuerpo)

    cliente = anthropic.Anthropic(
        api_key="falsa",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(responder)),
    )
    return ModeloClaude("claude-sonnet-5-6", cliente=cliente)


def mensaje(**cambios: Any) -> dict[str, Any]:
    uso = {
        "input_tokens": 1000,
        "output_tokens": 200,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 5000,
    }
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-6",
        "content": [PENSAMIENTO, PEDIDO],
        "stop_reason": "tool_use",
        "stop_sequence": None,
        "usage": uso,
    } | cambios


def test_pedido_y_respuesta() -> None:
    recibido: list[Any] = []
    modelo = con_respuesta(200, mensaje(), recibido)
    r = modelo.responder("sistema", [definicion()], [{"role": "user", "content": "hola"}])
    pedido = recibido[0]
    # Estos campos dan error 400 en los modelos actuales.
    assert not {"temperature", "top_p", "top_k", "thinking", "tool_choice"} & set(pedido)
    assert pedido["output_config"] == {"effort": "medium"}
    assert pedido["tools"][0]["strict"] is True
    assert r.motivo == "tool_use"
    # Los bloques de pensamiento vuelven intactos.
    assert r.contenido[0] == PENSAMIENTO
    assert r.contenido[1].items() >= PEDIDO.items()
    assert r.uso.costo_usd == pytest.approx((1000 * 2 + 200 * 10 + 5000 * 0.10) / 1e6)


@pytest.mark.parametrize(
    ("estado", "texto"), [(401, "credencial"), (429, "límite"), (400, "400"), (529, "529")]
)
def test_errores_del_servicio(estado: int, texto: str) -> None:
    cuerpo = {"type": "error", "error": {"type": "x", "message": "secreto interno"}}
    modelo = con_respuesta(estado, cuerpo, [])
    with pytest.raises(ErrorDeModelo, match=texto) as e:
        modelo.responder("s", [], [{"role": "user", "content": "hola"}])
    assert "secreto" not in str(e.value)


@pytest.mark.parametrize("con_carpeta", [True, False])
def test_sin_credencial(con_carpeta: bool, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for nombre in [n for n in os.environ if n.startswith("ANTHROPIC_")]:
        monkeypatch.delenv(nombre)
    if con_carpeta:
        monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    else:
        for casa in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
            monkeypatch.setenv(casa, str(tmp_path))
    with pytest.raises(ErrorDeModelo, match="Falta la credencial"):
        ModeloClaude().responder("s", [], [{"role": "user", "content": "hola"}])


def test_esquema_estricto() -> None:
    esquema = definicion()["input_schema"]
    assert esquema["additionalProperties"] is False
    assert set(esquema["required"]) == set(esquema["properties"])
    assert esquema["$defs"]["Evidencia"]["additionalProperties"] is False


def test_tarifas() -> None:
    assert costo("claude-haiku-5-5", 100_000, 0, 0, 0) == pytest.approx(0.01)
    assert costo("claude-haiku-5-5", 100_001, 0, 0, 0) == pytest.approx(0.05, rel=1e-3)
    assert costo("claude-sonnet-5-6", 1_000_000, 0, 0, 0) == pytest.approx(2.0)


def test_sin_tarifa_no_hay_modelo() -> None:
    with pytest.raises(ValueError, match="tarifa"):
        ModeloClaude("otro-modelo")
