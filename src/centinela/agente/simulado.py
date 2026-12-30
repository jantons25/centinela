"""Un modelo de mentira para pruebas y demo sin gasto.

No razona: recorre las herramientas y repite lo que dirían las reglas. Sus resultados no miden a
Claude y la interfaz lo dice siempre.
"""

import json
from typing import Any

from centinela.agente.modelo import Herramienta, Mensaje, Respuesta, Uso
from centinela.agente.veredicto import EMITIR

NOMBRE = "simulado"


class ModeloSimulado:
    nombre = NOMBRE

    def responder(
        self, sistema: str, herramientas: list[Herramienta], mensajes: list[Mensaje]
    ) -> Respuesta:
        vistos = _resultados(mensajes)
        if "ver_alerta" not in vistos:
            pedidos: list[tuple[str, dict[str, Any]]] = [
                ("ver_alerta", {}),
                ("calcular_senales", {}),
                ("ver_eventos", {}),
            ]
        elif "buscar_politicas" not in vistos:
            pedidos = [
                ("listar_movimientos", {"dias": 7}),
                ("buscar_politicas", {"consulta": _consulta(vistos["calcular_senales"])}),
            ]
        else:
            pedidos = [(EMITIR, _veredicto(vistos))]
        vuelta = len(mensajes)
        return Respuesta(
            contenido=[
                {"type": "tool_use", "id": f"sim_{vuelta}_{i}", "name": n, "input": d}
                for i, (n, d) in enumerate(pedidos)
            ],
            motivo="tool_use",
            uso=Uso(llamadas=1),
        )


def _resultados(mensajes: list[Mensaje]) -> dict[str, Any]:
    nombres: dict[str, str] = {}
    salida: dict[str, Any] = {}
    for m in mensajes:
        if not isinstance(m["content"], list):
            continue
        for b in m["content"]:
            if b["type"] == "tool_use":
                nombres[b["id"]] = b["name"]
            elif b["type"] == "tool_result" and not b["is_error"]:
                salida[nombres[b["tool_use_id"]]] = (
                    json.loads(b["content"]) if b["content"].startswith("{") else b["content"]
                )
    return salida


def _consulta(s: dict[str, Any]) -> str:
    if not s["dispositivo_reconocido"]:
        return "operación alta desde un equipo nuevo desconocido"
    if s["salidas_bajo_umbral_24h"] >= 3:
        return "varias salidas por debajo del umbral, fraccionamiento o sueldos"
    if s["origenes_distintos_24h"] >= 3:
        return "recibe de varios orígenes y envía casi todo, cuenta de paso o negocio"
    return "gasto alto aislado sin otras señales"


def _veredicto(vistos: dict[str, Any]) -> dict[str, Any]:
    s, alerta = vistos["calcular_senales"], vistos["ver_alerta"]
    nueva = not s["contraparte_conocida"]
    motivos = [
        texto
        for activa, texto in (
            (not s["dispositivo_reconocido"], "el equipo no está reconocido"),
            (s["ingresos_fallidos_24h"] >= 2, "hubo ingresos fallidos"),
            (s["prueba_previa"] is not None, "hubo un envío de prueba"),
            (nueva and s["salidas_bajo_umbral_24h"] >= 3, "hay salidas bajo el umbral"),
            (nueva and s["origenes_distintos_24h"] >= 3, "el dinero entra y sale el mismo día"),
        )
        if activa
    ]
    resumen = (
        f"Las señales apuntan a que {' y '.join(motivos)}."
        if motivos
        else ("Es un monto alto, pero no aparecen otras señales de riesgo.")
    )
    return {
        "decision": "fraude" if motivos else "legitimo",
        "confianza": "media",
        "resumen": resumen,
        "evidencias": [{"id": alerta["operacion"]["id"], "porque": "Operación alertada"}],
        "politicas": [p["id"] for p in vistos["buscar_politicas"]["politicas"][:1]],
        "intento_de_manipulacion": False,
    }
