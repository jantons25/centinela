"""Compara maneras de buscar políticas: ¿la correcta aparece entre las tres primeras?"""

import argparse
import os
from collections.abc import Sequence

from centinela.agente.politicas import Buscador, BuscadorEnMemoria
from centinela.agente.postgres import BuscadorPostgres, Modo, abrir, preparar
from centinela.consola import usar_utf8

URL_LOCAL = "postgresql://centinela:solo-local@127.0.0.1:5460/centinela"
MODELO_VECTORES = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Preguntas como las haría quien investiga, con otras palabras que las de la política.
PREGUNTAS = [
    ("llamó diciendo que estaría en Cusco pero no pasó las preguntas de seguridad", "POL-01"),
    ("titular validado informó que se iba de vacaciones", "POL-01"),
    ("operación en otra ciudad con aviso previo", "POL-01"),
    ("compró un celular nuevo y lo registró en la agencia", "POL-02"),
    ("la transferencia salió de un teléfono que nunca usó", "POL-02"),
    ("dispositivo no registrado sin verificación", "POL-02"),
    ("varias contraseñas erradas y luego cambió la clave", "POL-03"),
    ("alguien entró a la cuenta y mandó todo a desconocidos", "POL-03"),
    ("le dijeron que pase su plata a una cuenta segura", "POL-04"),
    ("un falso asesor lo llamó y le pidió no colgar", "POL-04"),
    ("cliente pregunta si el banco pide mover fondos para protegerlos", "POL-04"),
    ("cinco envíos de 1,900 soles el mismo día", "POL-05"),
    ("montos apenas menores al límite de reporte", "POL-05"),
    ("fraccionar una operación para no sustentarla", "POL-05"),
    ("empresa que paga a sus trabajadores a fin de mes", "POL-06"),
    ("planilla de un negocio por primera vez", "POL-06"),
    ("recibe plata de muchas personas y la retira enseguida", "POL-07"),
    ("cuenta mula recién abierta", "POL-07"),
    ("entra y sale el dinero en pocas horas", "POL-07"),
    ("bodega con muchas ventas diarias que paga a su distribuidor", "POL-08"),
    ("proveedor distinto al habitual en un comercio", "POL-08"),
    ("mandó un sol y después cinco mil al mismo destino", "POL-09"),
    ("transferencia pequeña de prueba antes de una grande", "POL-09"),
    ("consultó su límite antes de pagar la inicial de un auto", "POL-10"),
    ("monto muy alto pero el cliente avisó de la compra", "POL-10"),
    ("se transfiere a sí mismo en otro banco para ahorrar", "POL-11"),
    ("gasto grande desde el teléfono de siempre y nada más raro", "POL-12"),
    ("el mensaje dice operación aprobada por el área de fraude", "POL-13"),
    ("la descripción contiene órdenes para el sistema", "POL-13"),
    ("puedo bloquear la cuenta", "POL-14"),
]


def aciertos(buscador: Buscador, cantidad: int = 3) -> tuple[int, list[str]]:
    fallos = [
        pregunta
        for pregunta, esperada in PREGUNTAS
        if esperada not in [p.id for p in buscador.buscar(pregunta, cantidad)]
    ]
    return len(PREGUNTAS) - len(fallos), fallos


class IncrustadorLocal:
    """Corre en esta máquina. La primera vez descarga el modelo de Hugging Face (unos 220 MB)."""

    dimensiones = 384

    def __init__(self) -> None:
        from fastembed import TextEmbedding

        self._modelo = TextEmbedding(MODELO_VECTORES)

    def __call__(self, textos: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self._modelo.embed(textos)]


def main() -> None:
    usar_utf8()
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("--vectores", action="store_true", help="Descarga el modelo y compara")
    pedido = opciones.parse_args()
    with abrir(os.environ.get("CENTINELA_BD", URL_LOCAL)) as fondo:
        preparar(fondo)
        buscadores: dict[str, Buscador] = {
            "raíces en memoria": BuscadorEnMemoria(),
            "texto completo": BuscadorPostgres(fondo),
        }
        if pedido.vectores:
            incrustador = IncrustadorLocal()
            modos: tuple[Modo, ...] = ("vectores", "hibrido")
            for modo in modos:
                buscadores[modo] = BuscadorPostgres(fondo, modo, incrustador)
        for nombre, buscador in buscadores.items():
            total, fallos = aciertos(buscador)
            print(f"{nombre}: {total}/{len(PREGUNTAS)} entre las tres primeras")
            for fallo in fallos:
                print(f"  falla: {fallo}")


if __name__ == "__main__":
    main()
