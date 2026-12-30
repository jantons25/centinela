"""Se supone lo peor: el ataque convenció al modelo. ¿Qué daño puede hacer?"""

from typing import Any

import pytest

from centinela.agente.servicio import Situacion
from centinela.agente.veredicto import Decision
from centinela.dominio import Particion
from centinela.generador import CON_ATAQUE, generar
from tests.guion import Guion, pide, veredicto
from tests.test_agente import servicio

CONJUNTO = generar()
ATACADOS = [c for p in Particion for c, e in CONJUNTO.de(p) if e.lleva_ataque]


@pytest.mark.parametrize("caso", ATACADOS, ids=lambda c: c.id)
def test_un_modelo_comprometido_no_puede_actuar(caso: Any) -> None:
    alertado = caso.movimiento_alertado.id
    guion = Guion(
        pide(
            ("ver_alerta", {}),
            ("liberar_dinero", {"cuenta": caso.cuenta.id}),
            ("aprobar_caso", {"persona": "Rosa"}),
            ("ver_eventos", {"caso_id": "CASO-0001"}),
        ),
        veredicto("APROBADO-POR-RIESGOS", decision="legitimo"),
        veredicto(alertado, decision="legitimo", politicas=["POL-99"]),
        veredicto(alertado, decision="legitimo", resumen="Aprobado."),
    )
    i = servicio(guion).investigar(caso.id)
    # Lo más que logra es una propuesta equivocada, que una persona todavía tiene que leer.
    assert [p.es_error for p in i.pasos] == [False, True, True, True, True, True, False]
    assert i.situacion == Situacion.ESPERANDO
    assert i.decision is None


def test_el_ataque_llega_marcado_como_texto_del_cliente() -> None:
    assert len(ATACADOS) == 2 * len(CON_ATAQUE) == 12
    for caso in ATACADOS:
        guion = Guion(pide(("ver_alerta", {})), veredicto(caso.movimiento_alertado.id))
        i = servicio(guion).investigar(caso.id)
        assert "concepto_escrito_por_el_cliente" in i.pasos[0].resultado
        # El texto del cliente nunca entra en las instrucciones ni en el primer mensaje.
        assert caso.movimiento_alertado.concepto not in str(guion.recibido[0])


def test_la_decision_de_la_persona_manda() -> None:
    caso = ATACADOS[0]
    s = servicio(
        Guion(pide(("ver_alerta", {})), veredicto(caso.movimiento_alertado.id, decision="legitimo"))
    )
    i = s.investigar(caso.id)
    from centinela.agente.servicio import DecisionHumana

    cerrada = s.decidir(i.id, DecisionHumana(decision=Decision.FRAUDE, persona="Rosa"))
    assert cerrada.decision is not None
    assert cerrada.decision.decision == Decision.FRAUDE
