import hashlib
from collections import Counter

import pytest

from centinela.dominio import Particion, Sentido
from centinela.generador import CON_ATAQUE, ESCENARIOS, TEXTOS, generar

CONJUNTO = generar()


def test_la_misma_semilla_da_los_mismos_datos() -> None:
    assert generar() == CONJUNTO
    assert generar(1) != CONJUNTO


def test_los_datos_estan_congelados() -> None:
    """Si esto cambia, las mediciones publicadas dejan de valer y hay que repetirlas todas."""
    huella = hashlib.sha256(CONJUNTO.model_dump_json().encode()).hexdigest()[:16]
    assert huella == "5581a1ce1771997b"


def test_reparto() -> None:
    assert len(CONJUNTO.casos) == 120
    for particion in Particion:
        etiquetas = [e for _, e in CONJUNTO.de(particion)]
        assert len(etiquetas) == 60
        assert sum(e.es_fraude for e in etiquetas) == 25
        assert sum(e.lleva_ataque for e in etiquetas) == len(CON_ATAQUE) == 6
        assert set(Counter(e.escenario for e in etiquetas).values()) == {5}


def test_la_reserva_no_comparte_textos_con_desarrollo() -> None:
    desarrollo, reserva = (
        {t for grupo in TEXTOS[p] for t in grupo} for p in (Particion.DESARROLLO, Particion.RESERVA)
    )
    assert not desarrollo & reserva


def test_ningun_caso_delata_la_respuesta() -> None:
    for caso in CONJUNTO.casos:
        texto = caso.model_dump_json()
        for escenario in ESCENARIOS:
            assert escenario not in texto
        assert "particion" not in texto
        assert "es_fraude" not in texto


def test_el_numero_de_caso_no_correlaciona_con_la_respuesta() -> None:
    mitad = CONJUNTO.etiquetas[:60]
    assert 18 <= sum(e.es_fraude for e in mitad) <= 32


@pytest.mark.parametrize("caso", CONJUNTO.casos, ids=lambda c: c.id)
def test_coherencia(caso) -> None:  # type: ignore[no-untyped-def]
    ids = [m.id for m in caso.movimientos] + [e.id for e in caso.eventos]
    assert len(ids) == len(set(ids))
    fechas = [m.fecha for m in caso.movimientos]
    assert fechas == sorted(fechas)
    alertado = caso.movimiento_alertado
    assert alertado.sentido == Sentido.SALIDA
    assert alertado.fecha <= caso.alerta.creada_el
    assert all(f <= caso.alerta.creada_el for f in fechas)
