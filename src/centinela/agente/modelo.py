"""Frontera con el modelo de lenguaje. El grafo no sabe si detrás hay Claude o una simulación."""

from typing import Any, Literal, Protocol

import anthropic
from anthropic.types import MessageParam, ToolParam
from pydantic import Field

from centinela.dominio import Inmutable

Bloque = dict[str, Any]
Mensaje = dict[str, Any]
Herramienta = dict[str, Any]
Esfuerzo = Literal["low", "medium", "high"]
MILLON = 1_000_000
SIN_CREDENCIAL = "Falta la credencial de Anthropic o no se puede leer"


class Uso(Inmutable):
    """Consumo de una o varias llamadas. El costo va en dólares y se calcula, no se estima."""

    llamadas: int = 0
    entrada: int = 0
    salida: int = 0
    cache_escrita: int = 0
    cache_leida: int = 0
    costo_usd: float = 0.0

    def __add__(self, otro: "Uso") -> "Uso":
        return Uso(**{c: getattr(self, c) + getattr(otro, c) for c in type(self).model_fields})


class Respuesta(Inmutable):
    contenido: list[Bloque]
    motivo: str
    uso: Uso = Field(default_factory=Uso)


class ErrorDeModelo(Exception):
    """El modelo no pudo contestar. El caso pasa a una persona; nunca se inventa un veredicto."""


class Modelo(Protocol):
    @property
    def nombre(self) -> str: ...

    def responder(
        self, sistema: str, herramientas: list[Herramienta], mensajes: list[Mensaje]
    ) -> Respuesta: ...


class Tarifa(Inmutable):
    entrada: float
    salida: float
    cache_escrita: float
    cache_leida: float


# Dólares por millón de tokens, leídos el 30-12-2026 en platform.claude.com.
TARIFAS = {
    "claude-haiku-5-5": Tarifa(entrada=0.10, salida=0.50, cache_escrita=0.125, cache_leida=0.01),
    "claude-sonnet-5-6": Tarifa(entrada=2.0, salida=10.0, cache_escrita=2.5, cache_leida=0.10),
}
# Haiku 5.5 multiplica por 5 su precio cuando el pedido pasa de 100 000 tokens.
LIMITE_HAIKU = 100_000


def costo(modelo: str, entrada: int, salida: int, escrita: int, leida: int) -> float:
    t = TARIFAS[modelo]
    total = (
        entrada * t.entrada + salida * t.salida + escrita * t.cache_escrita + leida * t.cache_leida
    ) / MILLON
    largo = modelo == "claude-haiku-5-5" and entrada + escrita + leida > LIMITE_HAIKU
    return total * 5 if largo else total


class ModeloClaude:
    """Claude con el SDK oficial. Sin modelo de respaldo: mezclaría dos modelos en una medición."""

    def __init__(
        self,
        nombre: str = "claude-haiku-5-5",
        *,
        esfuerzo: Esfuerzo = "medium",
        cliente: anthropic.Anthropic | None = None,
    ) -> None:
        if nombre not in TARIFAS:
            raise ValueError(f"No tengo tarifa para {nombre}; sin ella no puedo cuidar el gasto")
        self._nombre = nombre
        self._esfuerzo = esfuerzo
        try:
            self._cliente = cliente or anthropic.Anthropic(timeout=120)
        except anthropic.AnthropicError as e:
            raise ErrorDeModelo(SIN_CREDENCIAL) from e

    @property
    def nombre(self) -> str:
        return self._nombre

    def responder(
        self, sistema: str, herramientas: list[Herramienta], mensajes: list[Mensaje]
    ) -> Respuesta:
        tools: list[ToolParam] = herramientas  # type: ignore[assignment]
        historial: list[MessageParam] = mensajes  # type: ignore[assignment]
        try:
            r = self._cliente.messages.create(
                model=self._nombre,
                max_tokens=16_000,
                system=sistema,
                tools=tools,
                messages=historial,
                cache_control={"type": "ephemeral"},
                output_config={"effort": self._esfuerzo},
            )
        except anthropic.AuthenticationError as e:
            raise ErrorDeModelo("La credencial de Anthropic no es válida") from e
        except anthropic.RateLimitError as e:
            raise ErrorDeModelo("Se alcanzó el límite de uso de la cuenta") from e
        except anthropic.APIStatusError as e:
            raise ErrorDeModelo(f"El servicio respondió {e.status_code}") from e
        except anthropic.APIConnectionError as e:
            raise ErrorDeModelo("No hay conexión con el servicio") from e
        except anthropic.AnthropicError as e:
            raise ErrorDeModelo(SIN_CREDENCIAL) from e
        except TypeError as e:
            # Sin credencial el SDK lanza un TypeError genérico antes de enviar nada.
            if "authentication" not in str(e):
                raise
            raise ErrorDeModelo(SIN_CREDENCIAL) from e
        escrita = r.usage.cache_creation_input_tokens or 0
        leida = r.usage.cache_read_input_tokens or 0
        uso = Uso(
            llamadas=1,
            entrada=r.usage.input_tokens,
            salida=r.usage.output_tokens,
            cache_escrita=escrita,
            cache_leida=leida,
            costo_usd=costo(
                self._nombre, r.usage.input_tokens, r.usage.output_tokens, escrita, leida
            ),
        )
        # Los bloques vuelven tal como llegaron: el modelo rechaza un historial alterado.
        contenido = [b.to_dict(mode="json") for b in r.content]
        return Respuesta(contenido=contenido, motivo=r.stop_reason or "", uso=uso)
