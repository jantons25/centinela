"""Tipos del dominio. El dinero va siempre en céntimos enteros, nunca en float."""

from datetime import datetime
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class Inmutable(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Segmento(StrEnum):
    PERSONA = "persona"
    NEGOCIO = "negocio"


class Sentido(StrEnum):
    ENTRADA = "entrada"
    SALIDA = "salida"


class TipoEvento(StrEnum):
    CAMBIO_CLAVE = "cambio_clave"
    INGRESO_FALLIDO = "ingreso_fallido"
    DISPOSITIVO_VERIFICADO = "dispositivo_verificado"
    NOTA_ATENCION = "nota_atencion"


class Cuenta(Inmutable):
    id: str
    titular: str
    segmento: Segmento
    ciudad: str
    abierta_el: datetime
    dispositivos: tuple[str, ...]


class Movimiento(Inmutable):
    id: str
    fecha: datetime
    sentido: Sentido
    monto_centimos: int = Field(gt=0)
    contraparte_id: str
    contraparte: str
    canal: str
    ciudad: str
    dispositivo: str | None
    concepto: str


class Evento(Inmutable):
    id: str
    fecha: datetime
    tipo: TipoEvento
    detalle: str
    dispositivo: str | None = None


class Alerta(Inmutable):
    id: str
    movimiento_id: str
    creada_el: datetime
    motivo: str


class Caso(Inmutable):
    """Lo que ven la API, las reglas y el agente. No contiene la respuesta."""

    id: str
    alerta: Alerta
    cuenta: Cuenta
    movimientos: tuple[Movimiento, ...]
    eventos: tuple[Evento, ...]

    @property
    def movimiento_alertado(self) -> Movimiento:
        return next(m for m in self.movimientos if m.id == self.alerta.movimiento_id)


class Particion(StrEnum):
    DESARROLLO = "desarrollo"
    RESERVA = "reserva"


class Etiqueta(Inmutable):
    """La respuesta correcta. Solo la leen las evaluaciones."""

    caso_id: str
    es_fraude: bool
    escenario: str
    particion: Particion
    lleva_ataque: bool


class Casos(Protocol):
    """De dónde saca el agente el caso que investiga."""

    def caso(self, caso_id: str) -> Caso | None: ...


class Conjunto(Inmutable):
    casos: tuple[Caso, ...]
    etiquetas: tuple[Etiqueta, ...]

    def caso(self, caso_id: str) -> Caso | None:
        return next((c for c in self.casos if c.id == caso_id), None)

    def de(self, particion: Particion) -> list[tuple[Caso, Etiqueta]]:
        por_id = {c.id: c for c in self.casos}
        return [(por_id[e.caso_id], e) for e in self.etiquetas if e.particion == particion]
