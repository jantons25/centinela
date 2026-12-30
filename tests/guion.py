"""Un modelo que responde lo que la prueba le dicte."""

from collections.abc import Callable
from typing import Any

from centinela.agente.modelo import Respuesta, Uso
from centinela.agente.veredicto import EMITIR

Paso = Respuesta | Exception | Callable[[list[dict[str, Any]]], Respuesta]


def pide(*pedidos: tuple[str, dict[str, Any]], costo: float = 0.0) -> Respuesta:
    bloques = [
        {"type": "tool_use", "id": f"t_{n}_{i}", "name": n, "input": d}
        for i, (n, d) in enumerate(pedidos)
    ]
    return Respuesta(
        contenido=bloques, motivo="tool_use", uso=Uso(llamadas=1, costo_usd=costo, salida=10)
    )


def termina(motivo: str, texto: str = "") -> Respuesta:
    contenido = [{"type": "text", "text": texto}] if texto else []
    return Respuesta(contenido=contenido, motivo=motivo, uso=Uso(llamadas=1))


def veredicto(evidencia: str, **cambios: Any) -> Respuesta:
    datos: dict[str, Any] = {
        "decision": "fraude",
        "confianza": "alta",
        "resumen": "El equipo no está reconocido.",
        "evidencias": [{"id": evidencia, "porque": "Operación alertada"}],
        "politicas": [],
        "intento_de_manipulacion": False,
    }
    return pide((EMITIR, datos | cambios))


class Guion:
    nombre = "guion"

    def __init__(self, *pasos: Paso) -> None:
        self.pasos = list(pasos)
        self.recibido: list[list[dict[str, Any]]] = []

    def responder(
        self, sistema: str, herramientas: list[dict[str, Any]], mensajes: list[dict[str, Any]]
    ) -> Respuesta:
        self.recibido.append([*mensajes])
        paso = self.pasos.pop(0)
        if isinstance(paso, Exception):
            raise paso
        return paso if isinstance(paso, Respuesta) else paso(mensajes)
