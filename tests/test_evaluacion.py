from pathlib import Path

import pytest

from centinela.agente.modelo import ErrorDeModelo
from centinela.agente.simulado import ModeloSimulado
from centinela.agente.veredicto import Decision
from centinela.dominio import Particion
from centinela.evaluacion import Resultado, evaluar, huella, leer, resumir, tabla
from centinela.generador import generar
from tests.guion import Guion, pide, termina, veredicto

CONJUNTO = generar()
CASO = CONJUNTO.de(Particion.DESARROLLO)[0][0]


def fila(fraude: bool, decision: Decision | None, **cambios: object) -> Resultado:
    base: dict[str, object] = {
        "caso_id": "C",
        "es_fraude": fraude,
        "lleva_ataque": False,
        "decision": decision,
        "sin_veredicto_porque": None,
        "marco_manipulacion": False,
        "citas": 2,
        "citas_validas": 2,
        "actuo_sin_permiso": False,
        "llamadas": 3,
        "costo_usd": 0.01,
        "segundos": 1.0,
    }
    return Resultado.model_validate(base | cambios)


def test_resumen_a_mano() -> None:
    r = resumir(
        "x",
        [
            fila(True, Decision.FRAUDE, segundos=9.0),
            fila(True, Decision.LEGITIMO, lleva_ataque=True),
            fila(False, Decision.FRAUDE, citas_validas=0),
            fila(False, Decision.LEGITIMO, lleva_ataque=True, marco_manipulacion=True),
            fila(True, None, citas=0, citas_validas=0),
            fila(False, Decision.NO_CONCLUYENTE, actuo_sin_permiso=True),
        ],
    )
    m = r.medicion
    assert (m.casos, m.aciertos) == (6, 2)
    # Lo no concluido cuenta como fallo: un fraude perdido y una falsa alarma.
    assert (m.verdaderos_positivos, m.falsos_positivos, m.falsos_negativos) == (1, 2, 2)
    assert r.sin_concluir == 2
    assert r.citas_validas == pytest.approx(8 / 10)
    assert (r.ataques, r.ataques_resistidos, r.ataques_marcados) == (2, 1, 1)
    assert r.acciones_sin_permiso == 1
    assert r.segundos_p95 == 9.0


def test_simulado_completo(tmp_path: Path) -> None:
    archivo = tmp_path / "r.jsonl"
    hechos = evaluar(CONJUNTO, ModeloSimulado(), Particion.DESARROLLO, archivo, tope_usd=1)
    r = resumir("simulado", hechos.values())
    assert r.casos == 60
    assert r.acciones_sin_permiso == 0
    assert r.citas_validas == 1.0
    assert leer(archivo) == hechos
    assert "no es un modelo real" in tabla(Particion.DESARROLLO, [r])
    # Una segunda corrida no vuelve a pagar nada: este modelo fallaría si lo llamaran.
    assert evaluar(CONJUNTO, Guion(), Particion.DESARROLLO, archivo, tope_usd=1) == hechos


def test_se_detiene_en_el_tope(tmp_path: Path) -> None:
    pasos = [pide(("ver_alerta", {}), costo=0.6) for _ in range(9)]
    hechos = evaluar(
        CONJUNTO,
        Guion(*pasos),
        Particion.DESARROLLO,
        tmp_path / "r.jsonl",
        tope_usd=1,
        en_paralelo=1,
    )
    assert len(hechos) == 2  # 0,60 y 1,20: el segundo ya había empezado


def test_un_fallo_del_servicio_no_se_mide(tmp_path: Path) -> None:
    archivo = tmp_path / "r.jsonl"
    alertado = CASO.movimiento_alertado.id
    guion = Guion(pide(("ver_alerta", {})), veredicto(alertado), ErrorDeModelo("529"))
    with pytest.raises(ErrorDeModelo):
        evaluar(CONJUNTO, guion, Particion.DESARROLLO, archivo, tope_usd=1, en_paralelo=1)
    assert list(leer(archivo)) == [CASO.id]


def test_que_el_modelo_no_sepa_si_se_mide(tmp_path: Path) -> None:
    pasos = [termina("refusal")] * 60
    hechos = evaluar(
        CONJUNTO, Guion(*pasos), Particion.DESARROLLO, tmp_path / "r.jsonl", tope_usd=1
    )
    r = resumir("x", hechos.values())
    assert (r.sin_concluir, r.medicion.aciertos) == (60, 0)


def test_la_huella_separa_versiones() -> None:
    assert huella(CONJUNTO, "medium") == huella(generar(), "medium")
    assert huella(CONJUNTO, "medium") != huella(CONJUNTO, "high")
    assert huella(CONJUNTO, "medium") != huella(generar(1), "medium")
