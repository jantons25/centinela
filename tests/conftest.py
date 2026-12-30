import os
from collections.abc import Iterator

import psycopg
import pytest

from centinela.agente.postgres import Fondo, abrir, preparar

SERVIDOR = os.environ.get(
    "CENTINELA_BD_PRUEBAS", "postgresql://centinela:solo-local@127.0.0.1:5460"
)


@pytest.fixture(scope="session")
def url_bd() -> Iterator[str]:
    """Una base por ejecución, para que dos corridas a la vez no se pisen."""
    nombre = f"pruebas_{os.getpid()}"
    try:
        servidor = psycopg.connect(f"{SERVIDOR}/centinela", autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        if os.environ.get("CI"):
            raise
        pytest.skip("PostgreSQL apagado: docker compose up -d")
    with servidor:
        servidor.execute(f"CREATE DATABASE {nombre}".encode())
        try:
            yield f"{SERVIDOR}/{nombre}"
        finally:
            servidor.execute(f"DROP DATABASE {nombre} WITH (FORCE)".encode())


@pytest.fixture
def fondo(url_bd: str) -> Iterator[Fondo]:
    with abrir(url_bd) as f:
        preparar(f)
        vaciar(f)
        yield f


def vaciar(fondo: Fondo) -> None:
    """Cada prueba empieza sin los casos que otra dejó pendientes."""
    with fondo.connection() as c:
        tablas = c.execute(
            """SELECT string_agg(quote_ident(tablename), ', ') AS nombres FROM pg_tables
            WHERE schemaname = 'public'
            AND tablename NOT IN ('checkpoint_migrations', 'politica')"""
        ).fetchone()
        assert tablas is not None
        c.execute(f"TRUNCATE {tablas['nombres']} CASCADE".encode())
