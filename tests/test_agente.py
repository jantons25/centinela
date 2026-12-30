import json
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from centinela.agente import grafo as g
from centinela.agente.grafo import construir
from centinela.agente.herramientas import CATALOGO, Caja
from centinela.agente.modelo import ErrorDeModelo, Modelo
from centinela.agente.politicas import BuscadorEnMemoria, cargar
from centinela.agente.servicio import (
    AunInvestigando,
    DecisionHumana,
    Limites,
    RegistroEnMemoria,
    Servicio,
    Situacion,
    YaDecidida,
)
from centinela.agente.simulado import ModeloSimulado
from centinela.agente.veredicto import Decision, Veredicto, revisar
from centinela.generador import generar
from tests.guion import Guion, pide, termina, veredicto

CONJUNTO = generar()
CASO = CONJUNTO.casos[0]
ALERTADO = CASO.movimiento_alertado.id
VER = pide(("ver_alerta", {}))
SI = DecisionHumana(decision=Decision.FRAUDE, persona="Rosa")


def servicio(modelo: Modelo) -> Servicio:
    grafo = construir(CONJUNTO, modelo, BuscadorEnMemoria(), InMemorySaver())
    return Servicio(grafo, RegistroEnMemoria(), modelo.nombre, limites=Limites(por_visitante=1000))


# --- Recorrido -----------------------------------------------------------------------------


def test_propone_y_espera() -> None:
    s = servicio(Guion(VER, veredicto(ALERTADO)))
    i = s.investigar(CASO.id)
    assert i.situacion == Situacion.ESPERANDO
    assert i.veredicto is not None
    assert i.veredicto.decision == Decision.FRAUDE
    assert i.decision is None
    assert i.uso.llamadas == 2
    cerrada = s.decidir(i.id, SI)
    assert cerrada.situacion == Situacion.CERRADA
    assert cerrada.decision == SI


def test_decidir_dos_veces() -> None:
    s = servicio(Guion(VER, veredicto(ALERTADO)))
    i = s.investigar(CASO.id)
    s.decidir(i.id, SI)
    assert s.decidir(i.id, SI).decision == SI
    with pytest.raises(YaDecidida):
        s.decidir(i.id, SI.model_copy(update={"persona": "Luis"}))


def test_no_se_decide_antes_de_tiempo() -> None:
    s = servicio(Guion())
    with pytest.raises(AunInvestigando):
        s.decidir(s.abrir(CASO.id).id, SI)


def test_el_historial_solo_crece() -> None:
    """Editar mensajes anteriores invalida los bloques de pensamiento del modelo."""
    guion = Guion(VER, termina("end_turn", "Creo que es fraude"), veredicto(ALERTADO))
    servicio(guion).investigar(CASO.id)
    for antes, despues in zip(guion.recibido, guion.recibido[1:], strict=False):
        assert despues[: len(antes)] == antes


def test_todas_las_respuestas_van_en_un_mensaje() -> None:
    guion = Guion(
        pide(("ver_alerta", {}), ("ver_eventos", {}), ("no_existe", {})), veredicto(ALERTADO)
    )
    servicio(guion).investigar(CASO.id)
    ultimo = guion.recibido[1][-1]
    assert [b["is_error"] for b in ultimo["content"]] == [False, False, True]


# --- El modelo falla -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pasos", "motivo"),
    [
        ([ErrorDeModelo("El servicio respondió 529")], "529"),
        ([termina("refusal")], "refusal"),
        ([termina("max_tokens", "Estoy")], "max_tokens"),
        ([termina("end_turn", "Hola")] * 3, "no entregó"),
        ([VER] + [veredicto("MOV-FALSO")] * 3, "control de evidencia"),
        ([VER] * 20, "máximo de pasos"),
        ([pide(("ver_alerta", {}), costo=0.6), VER], "tope de gasto"),
        ([termina("schema_enforcement_failed")] * 20, "máximo de pasos"),
    ],
)
def test_sin_veredicto_pasa_a_una_persona(pasos: list[Any], motivo: str) -> None:
    s = servicio(Guion(*pasos))
    i = s.investigar(CASO.id)
    assert i.situacion == Situacion.ESPERANDO
    assert i.veredicto is None
    assert motivo in (i.sin_veredicto_porque or "")
    assert s.decidir(i.id, SI).situacion == Situacion.CERRADA


def test_una_respuesta_fuera_de_esquema_se_descarta() -> None:
    mala = pide(("ver_eventos", {})).model_copy(update={"motivo": "schema_enforcement_failed"})
    guion = Guion(mala, VER, veredicto(ALERTADO))
    i = servicio(guion).investigar(CASO.id)
    assert i.veredicto is not None
    assert guion.recibido[0] == guion.recibido[1]
    assert "ver_eventos" not in [p.herramienta for p in i.pasos]


def test_corrige_una_cita_falsa() -> None:
    i = servicio(Guion(VER, veredicto("MOV-FALSO"), veredicto(ALERTADO))).investigar(CASO.id)
    assert i.veredicto is not None
    assert i.veredicto.evidencias[0].id == ALERTADO
    assert "No consultaste" in i.pasos[1].resultado


def test_citar_en_el_mismo_turno_en_que_consulta_no_vale() -> None:
    """El modelo escribió la cita antes de ver el resultado: todavía no la había leído."""
    juntos = pide(("ver_alerta", {}), ("emitir_veredicto", _datos(ALERTADO)))
    i = servicio(Guion(juntos, veredicto(ALERTADO))).investigar(CASO.id)
    assert [p.es_error for p in i.pasos] == [False, True, False]


def _datos(evidencia: str) -> dict[str, Any]:
    datos: dict[str, Any] = veredicto(evidencia).contenido[0]["input"]
    return datos


# --- Control del veredicto -----------------------------------------------------------------


def _con(**cambios: Any) -> Veredicto:
    return Veredicto.model_validate(_datos(ALERTADO) | cambios)


@pytest.mark.parametrize(
    ("cambios", "problema"),
    [
        ({}, None),
        ({"resumen": "Salieron S/ 1,850.00 en 3 envíos."}, None),
        ({"resumen": "Salieron S/ 9,999.00."}, "9999"),
        ({"resumen": f"Ver {ALERTADO} y CTA-9991."}, None),
        ({"evidencias": []}, "al menos"),
        ({"evidencias": [{"id": "POL-01", "porque": "x"}]}, "evidencias"),
        ({"politicas": ["POL-01"]}, None),
        ({"politicas": ["POL-02"]}, "políticas"),
        ({"politicas": [ALERTADO]}, "políticas"),
    ],
)
def test_revisar(cambios: dict[str, Any], problema: str | None) -> None:
    problemas = revisar(_con(**cambios), {ALERTADO, "POL-01"}, ['{"monto": "S/ 1,850.00"}'])
    if problema is None:
        assert problemas == []
    else:
        assert len(problemas) == 1
        assert problema in problemas[0]


# --- Herramientas --------------------------------------------------------------------------


def test_ninguna_herramienta_actua() -> None:
    assert set(CATALOGO) == {
        "ver_alerta",
        "calcular_senales",
        "ver_eventos",
        "listar_movimientos",
        "buscar_politicas",
    }


@pytest.mark.parametrize(
    ("nombre", "datos"),
    [
        ("bloquear_cuenta", {}),
        ("ver_alerta", {"caso_id": "CASO-0002"}),
        ("listar_movimientos", {"dias": 0}),
        ("listar_movimientos", {"dias": 5, "cuenta": "CTA-1"}),
        ("buscar_politicas", {}),
        ("ver_eventos", None),
        ("listar_movimientos", "7"),
    ],
)
def test_pedidos_invalidos(nombre: str, datos: object) -> None:
    resultado = Caja(CASO, BuscadorEnMemoria()).usar(nombre, datos)
    assert resultado.es_error
    assert not resultado.ids


def test_las_herramientas_solo_ven_su_caso() -> None:
    otros = {m.id for c in CONJUNTO.casos[1:] for m in c.movimientos}
    caja = Caja(CASO, BuscadorEnMemoria())
    visto = caja.usar("listar_movimientos", {"dias": 90})
    assert ALERTADO in visto.ids
    assert not otros & set(visto.ids)
    assert json.loads(visto.texto)["total"] == len(visto.ids)


def test_politicas() -> None:
    politicas = cargar()
    assert [p.id for p in politicas] == [f"POL-{n:02}" for n in range(1, 15)]
    assert all(p.titulo and len(p.texto) > 100 for p in politicas)


# --- Todos los casos con el modelo simulado ------------------------------------------------


@pytest.mark.parametrize("parte", range(4))
def test_todos_los_casos_llegan_a_una_persona(parte: int) -> None:
    s = servicio(ModeloSimulado())
    for caso in CONJUNTO.casos[parte::4]:
        i = s.investigar(caso.id)
        assert i.situacion == Situacion.ESPERANDO, caso.id
        assert i.veredicto is not None, (caso.id, i.sin_veredicto_porque)
        assert i.veredicto.politicas, caso.id


def test_topes_razonables() -> None:
    assert g.MAX_COSTO_USD <= 0.5
