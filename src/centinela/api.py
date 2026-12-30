"""API HTTP. No expone etiquetas ni escenarios: quien investiga no puede ver la respuesta."""

from datetime import datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query

from centinela.analisis import Senales, calcular
from centinela.dominio import Caso, Conjunto, Inmutable
from centinela.generador import generar
from centinela.reglas import ResultadoReglas, evaluar


class ResumenCaso(Inmutable):
    id: str
    titular: str
    ciudad: str
    monto_centimos: int
    motivo: str
    creada_el: datetime


class PaginaCasos(Inmutable):
    total: int
    casos: list[ResumenCaso]


def crear_app(conjunto: Conjunto | None = None) -> FastAPI:
    datos = conjunto or generar()
    app = FastAPI(title="Centinela", version="0.1.0")

    def buscar(caso_id: str) -> Caso:
        caso = datos.caso(caso_id)
        if caso is None:
            raise HTTPException(404, "El caso no existe")
        return caso

    CasoPedido = Annotated[Caso, Depends(buscar)]

    @app.get("/salud")
    def salud() -> dict[str, str]:
        return {"estado": "ok"}

    @app.get("/casos")
    def listar(
        limite: Annotated[int, Query(ge=1, le=100)] = 20,
        desde: Annotated[int, Query(ge=0)] = 0,
    ) -> PaginaCasos:
        return PaginaCasos(
            total=len(datos.casos),
            casos=[
                ResumenCaso(
                    id=c.id,
                    titular=c.cuenta.titular,
                    ciudad=c.cuenta.ciudad,
                    monto_centimos=c.movimiento_alertado.monto_centimos,
                    motivo=c.alerta.motivo,
                    creada_el=c.alerta.creada_el,
                )
                for c in datos.casos[desde : desde + limite]
            ],
        )

    @app.get("/casos/{caso_id}")
    def detalle(caso: CasoPedido) -> Caso:
        return caso

    @app.get("/casos/{caso_id}/senales")
    def senales(caso: CasoPedido) -> Senales:
        return calcular(caso)

    @app.get("/casos/{caso_id}/reglas")
    def reglas(caso: CasoPedido) -> ResultadoReglas:
        return evaluar(caso)

    return app
