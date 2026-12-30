"""Todo lo que centinela guarda en PostgreSQL: estado del grafo, decisiones y políticas."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any, Literal, Protocol
from uuid import UUID

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from centinela.agente.politicas import Politica, cargar
from centinela.agente.servicio import DecisionHumana, Ficha, Limites
from centinela.dominio import Caso

Fondo = ConnectionPool[Connection[DictRow]]

ESQUEMA = """
CREATE TABLE IF NOT EXISTS investigacion (
    id uuid PRIMARY KEY,
    caso_id text NOT NULL,
    modelo text NOT NULL,
    abierta_el timestamptz NOT NULL,
    visitante text NOT NULL,
    gasto_usd double precision NOT NULL
);
CREATE INDEX IF NOT EXISTS investigacion_abierta ON investigacion (abierta_el);
CREATE TABLE IF NOT EXISTS decision (
    investigacion_id uuid PRIMARY KEY REFERENCES investigacion,
    decision text NOT NULL,
    persona text NOT NULL,
    comentario text NOT NULL,
    decidida_el timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS alerta_recibida (
    caso_id text PRIMARY KEY,
    datos jsonb NOT NULL,
    investigacion_id uuid REFERENCES investigacion,
    recibida_el timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS politica (
    id text PRIMARY KEY,
    titulo text NOT NULL,
    texto text NOT NULL,
    indice tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('spanish', titulo), 'A') || to_tsvector('spanish', texto)
    ) STORED
);
CREATE INDEX IF NOT EXISTS politica_indice ON politica USING gin (indice);
"""


@contextmanager
def abrir(url: str) -> Iterator[Fondo]:
    opciones: dict[str, Any] = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    with ConnectionPool(
        url, connection_class=Connection[DictRow], kwargs=opciones, max_size=8, timeout=10
    ) as fondo:
        yield fondo


def preparar(fondo: Fondo) -> PostgresSaver:
    with fondo.connection() as c:
        c.execute(ESQUEMA, prepare=False)
        with c.transaction():
            c.execute("DELETE FROM politica WHERE NOT id = ANY(%s)", [[p.id for p in cargar()]])
            for p in cargar():
                c.execute(
                    """INSERT INTO politica (id, titulo, texto) VALUES (%s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET titulo = excluded.titulo, texto = excluded.texto
                    """,
                    [p.id, p.titulo, p.texto],
                )
    guardado = PostgresSaver(fondo)
    guardado.setup()
    return guardado


class RegistroPostgres:
    def __init__(self, fondo: Fondo) -> None:
        self._fondo = fondo

    def abrir(self, ficha: Ficha, visitante: str, reserva_usd: float, limites: Limites) -> None:
        with self._fondo.connection() as c, c.transaction():
            # De a uno: si no, dos pedidos a la vez verían el mismo saldo y pasarían los dos.
            c.execute("SELECT pg_advisory_xact_lock(hashtext('limites'))")
            hoy = c.execute(
                """SELECT count(*) FILTER (WHERE visitante = %s) AS abiertas,
                    coalesce(sum(gasto_usd), 0) AS usd
                FROM investigacion
                WHERE abierta_el >= date_trunc('day', %s::timestamptz, 'UTC')""",
                [visitante, ficha.abierta_el],
            ).fetchone()
            assert hoy is not None  # noqa: S101 - un agregado siempre da una fila
            limites.revisar(hoy["abiertas"], hoy["usd"], reserva_usd)
            c.execute(
                """INSERT INTO investigacion
                (id, caso_id, modelo, abierta_el, visitante, gasto_usd)
                VALUES (%s, %s, %s, %s, %s, %s)""",
                [ficha.id, ficha.caso_id, ficha.modelo, ficha.abierta_el, visitante, reserva_usd],
            )

    def anotar_gasto(self, id_: UUID, usd: float) -> None:
        with self._fondo.connection() as c:
            c.execute("UPDATE investigacion SET gasto_usd = %s WHERE id = %s", [usd, id_])

    def leer(self, id_: UUID) -> Ficha | None:
        with self._fondo.connection() as c:
            fila = c.execute(
                "SELECT id, caso_id, modelo, abierta_el FROM investigacion WHERE id = %s", [id_]
            ).fetchone()
        return Ficha.model_validate(fila) if fila else None

    def sin_decidir(self) -> list[Ficha]:
        with self._fondo.connection() as c:
            filas = c.execute(
                """SELECT i.id, i.caso_id, i.modelo, i.abierta_el FROM investigacion i
                LEFT JOIN decision d ON d.investigacion_id = i.id
                WHERE d.investigacion_id IS NULL ORDER BY i.abierta_el"""
            ).fetchall()
        return [Ficha.model_validate(f) for f in filas]

    def decidir(self, id_: UUID, decision: DecisionHumana) -> DecisionHumana:
        with self._fondo.connection() as c:
            c.execute(
                """INSERT INTO decision (investigacion_id, decision, persona, comentario)
                VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                [id_, decision.decision, decision.persona, decision.comentario],
            )
        guardada = self.decision(id_)
        assert guardada is not None  # noqa: S101 - la acabamos de insertar o ya existía
        return guardada

    def decision(self, id_: UUID) -> DecisionHumana | None:
        with self._fondo.connection() as c:
            fila = c.execute(
                "SELECT decision, persona, comentario FROM decision WHERE investigacion_id = %s",
                [id_],
            ).fetchone()
        return DecisionHumana.model_validate(fila) if fila else None


class BuzonPostgres:
    def __init__(self, fondo: Fondo) -> None:
        self._fondo = fondo

    def guardar(self, caso: Caso) -> None:
        with self._fondo.connection() as c:
            c.execute(
                """INSERT INTO alerta_recibida (caso_id, datos) VALUES (%s, %s)
                ON CONFLICT DO NOTHING""",
                [caso.id, Jsonb(caso.model_dump(mode="json"))],
            )

    def caso(self, caso_id: str) -> Caso | None:
        fila = self._fila(caso_id)
        return Caso.model_validate(fila["datos"]) if fila else None

    def enlazar(self, caso_id: str, investigacion: UUID) -> None:
        with self._fondo.connection() as c:
            c.execute(
                "UPDATE alerta_recibida SET investigacion_id = %s WHERE caso_id = %s",
                [investigacion, caso_id],
            )

    def investigacion(self, caso_id: str) -> UUID | None:
        fila = self._fila(caso_id)
        return fila["investigacion_id"] if fila else None

    def _fila(self, caso_id: str) -> DictRow | None:
        with self._fondo.connection() as c:
            return c.execute(
                "SELECT datos, investigacion_id FROM alerta_recibida WHERE caso_id = %s", [caso_id]
            ).fetchone()


class Incrustador(Protocol):
    dimensiones: int

    def __call__(self, textos: Sequence[str]) -> list[list[float]]: ...


Modo = Literal["texto", "vectores", "hibrido"]

_TEXTO = """
SELECT id, row_number() OVER (ORDER BY ts_rank(indice, q) DESC, id) AS puesto
FROM politica, consulta WHERE indice @@ q
"""
_VECTORES = """
SELECT id, row_number() OVER (ORDER BY vector <=> %(vector)s::vector, id) AS puesto
FROM politica_vector
"""


class BuscadorPostgres:
    """Texto completo en español, vectores o ambos unidos por puesto (RRF)."""

    def __init__(
        self, fondo: Fondo, modo: Modo = "texto", incrustador: Incrustador | None = None
    ) -> None:
        if modo != "texto" and incrustador is None:
            raise ValueError(f"El modo {modo} necesita un modelo de vectores")
        self._fondo = fondo
        self._modo = modo
        self._incrustador = incrustador
        if incrustador:
            self._guardar_vectores(incrustador)

    def _guardar_vectores(self, incrustador: Incrustador) -> None:
        politicas = cargar()
        vectores = incrustador([f"{p.titulo}. {p.texto}" for p in politicas])
        with self._fondo.connection() as c, c.transaction():
            c.execute("CREATE EXTENSION IF NOT EXISTS vector")
            c.execute("DROP TABLE IF EXISTS politica_vector")
            c.execute(
                f"""CREATE TABLE politica_vector (
                    id text PRIMARY KEY REFERENCES politica ON DELETE CASCADE,
                    vector vector({int(incrustador.dimensiones)}) NOT NULL)"""
            )
            for p, v in zip(politicas, vectores, strict=True):
                c.execute("INSERT INTO politica_vector VALUES (%s, %s::vector)", [p.id, str(v)])

    def buscar(self, consulta: str, cantidad: int = 3) -> list[Politica]:
        partes = {
            "texto": [_TEXTO],
            "vectores": [_VECTORES],
            "hibrido": [_TEXTO, _VECTORES],
        }[self._modo]
        datos: dict[str, Any] = {"consulta": consulta, "cantidad": cantidad}
        if self._incrustador and self._modo != "texto":
            datos["vector"] = str(self._incrustador([consulta])[0])
        union = " UNION ALL ".join(f"({p})" for p in partes)
        # plainto_tsquery exige todas las palabras; aquí basta con algunas y ordena la relevancia.
        sql = f"""
            WITH consulta AS (
                SELECT replace(plainto_tsquery('spanish', %(consulta)s)::text, '&', '|')::tsquery q
            ), puestos AS ({union})
            SELECT p.id, p.titulo, p.texto FROM puestos JOIN politica p USING (id)
            GROUP BY p.id ORDER BY sum(1.0 / (60 + puesto)) DESC, p.id LIMIT %(cantidad)s
        """  # noqa: S608 - solo une fragmentos fijos de este archivo
        with self._fondo.connection() as c:
            return [Politica.model_validate(f) for f in c.execute(sql, datos).fetchall()]
