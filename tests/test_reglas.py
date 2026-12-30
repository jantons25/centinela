import pytest

from centinela.analisis import calcular
from centinela.dominio import Caso, Particion
from centinela.generador import generar
from centinela.metricas import medir, wilson
from centinela.reglas import CORTE, evaluar
from centinela.reglas_cli import medir_reglas, mejor_corte

CONJUNTO = generar()


def primero(escenario: str) -> Caso:
    etiqueta = next(e for e in CONJUNTO.etiquetas if e.escenario == escenario)
    caso = CONJUNTO.caso(etiqueta.caso_id)
    assert caso is not None
    return caso


def activadas(escenario: str) -> set[str]:
    return {r.nombre for r in evaluar(primero(escenario)).activadas}


def test_el_corte_sale_de_desarrollo() -> None:
    assert mejor_corte() == CORTE


@pytest.mark.parametrize(
    ("escenario", "regla"),
    [
        ("toma_de_cuenta", "dispositivo_nuevo"),
        ("fraccionamiento", "bajo_umbral"),
        ("cuenta_mula", "entra_y_sale"),
        ("prueba_y_vaciado", "prueba_previa"),
        ("viaje_avisado", "ciudad_distinta"),
    ],
)
def test_cada_patron_activa_su_regla(escenario: str, regla: str) -> None:
    assert regla in activadas(escenario)


def test_un_destino_habitual_no_cuenta_como_entra_y_sale() -> None:
    assert "entra_y_sale" not in activadas("ahorro_propio")


def test_el_puntaje_es_la_suma() -> None:
    for caso in CONJUNTO.casos:
        r = evaluar(caso)
        assert r.puntaje == sum(x.puntos for x in r.activadas)
        assert r.es_fraude == (r.puntaje >= CORTE)


def test_las_senales_no_miran_el_futuro() -> None:
    caso = primero("toma_de_cuenta")
    limite = caso.movimiento_alertado.fecha
    recortado = caso.model_copy(
        update={"movimientos": tuple(m for m in caso.movimientos if m.fecha <= limite)}
    )
    assert calcular(caso) == calcular(recortado)


def test_metricas_a_mano() -> None:
    m = medir([(True, True), (True, True), (True, False), (False, True), (False, False)])
    assert (m.verdaderos_positivos, m.falsos_positivos, m.falsos_negativos) == (2, 1, 1)
    assert m.exactitud == 0.6
    assert m.precision == pytest.approx(0.6667)
    assert m.cobertura == pytest.approx(0.6667)


def test_wilson_contra_valores_conocidos() -> None:
    assert wilson(0, 0) == (0.0, 1.0)
    minimo, maximo = wilson(5, 10)
    assert (round(minimo, 3), round(maximo, 3)) == (0.237, 0.763)
    assert wilson(10, 10)[1] == 1.0


def test_medicion_publicada() -> None:
    """Los números del README. Si cambian, hay que cambiar el README."""
    assert medir_reglas(Particion.DESARROLLO).aciertos == 49
    assert medir_reglas(Particion.RESERVA).aciertos == 49
