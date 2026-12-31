import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Caso, type Investigacion, type Reglas, type ResumenCaso } from "./api";
import { Etiqueta } from "./Etiqueta";
import { Linea } from "./Linea";
import { Decidir, Pasos, Propuesta } from "./Panel";
import { DECISION, REGLA, fechaHora, soles } from "./textos";

const GUARDADAS = "centinela.investigaciones";
const leerGuardadas = (): Record<string, string> => {
  try {
    return JSON.parse(localStorage.getItem(GUARDADAS) ?? "{}") as Record<string, string>;
  } catch {
    return {};
  }
};
const casoDeLaRuta = () => location.hash.slice(1) || null;

export function App() {
  const [casos, setCasos] = useState<ResumenCaso[]>([]);
  const [elegido, setElegido] = useState<string | null>(casoDeLaRuta);
  const [filtro, setFiltro] = useState("");
  const [error, setError] = useState<string | null>(null);
  /** Solo las que se investigaron desde este navegador: el servidor no lista las demás. */
  const [vistas, setVistas] = useState<Record<string, Investigacion>>({});
  const anotar = useCallback((i: Investigacion) => setVistas((v) => ({ ...v, [i.caso_id]: i })), []);

  useEffect(() => {
    for (const id of Object.values(leerGuardadas())) api.ver(id).then(anotar, () => undefined);
  }, [anotar]);

  useEffect(() => {
    api.casos().then(setCasos, (e: Error) => setError(e.message));
    const cambio = () => setElegido(casoDeLaRuta());
    addEventListener("hashchange", cambio);
    return () => removeEventListener("hashchange", cambio);
  }, []);

  const visibles = useMemo(() => {
    const t = filtro.trim().toLowerCase();
    return casos.filter((c) => `${c.id} ${c.titular} ${c.ciudad}`.toLowerCase().includes(t));
  }, [casos, filtro]);

  const porDecidir = Object.values(vistas).filter((i) => i.situacion === "esperando_decision").length;

  return (
    <div className={`marco${elegido ? " con-caso" : ""}`}>
      <div className="menu">
        <a href="#" className="marca">
          <img src="/icono.svg" alt="" width="40" height="40" />
          <span>Centinela</span>
        </a>
        <a href="#" className="aqui" aria-label={porDecidir ? `Alertas, ${porDecidir} por decidir` : "Alertas"}>
          <svg aria-hidden="true" viewBox="0 0 20 20">
            <path d="M3 11l2-7h10l2 7v5H3zM3 11h4l1 2h4l1-2h4" />
          </svg>
          <span>Alertas</span>
          {porDecidir > 0 && <span className="cuantas">{porDecidir}</span>}
        </a>
        <p className="nota">Las personas y las cuentas son inventadas.</p>
        <p>por ASTRA STUDIO</p>
      </div>
      <aside className="bandeja">
        <header>
          <h2>Alertas</h2>
          <input
            type="search"
            aria-label="Buscar por nombre, ciudad o número"
            placeholder="Nombre, ciudad o número"
            value={filtro}
            onChange={(e) => setFiltro(e.target.value)}
          />
        </header>
        <nav aria-label="Alertas">
          {visibles.map((c) => (
            <a key={c.id} href={`#${c.id}`} aria-current={c.id === elegido ? "page" : undefined}>
              <span className="m">{soles(c.monto_centimos)}</span>
              <span className="f">{fechaHora(c.creada_el)}</span>
              <span className="n">
                {c.titular}, {c.ciudad}
              </span>
              {vistas[c.id] && <Etiqueta i={vistas[c.id] as Investigacion} />}
            </a>
          ))}
          {casos.length > 0 && visibles.length === 0 && (
            <p className="vacio">Ninguna alerta coincide. Prueba con otra ciudad o borra la búsqueda.</p>
          )}
        </nav>
      </aside>
      <main>
        {error && <p role="alert" className="error">{error}</p>}
        {elegido ? (
          <Detalle key={elegido} id={elegido} alCambiar={anotar} />
        ) : (
          <div className="bienvenida">
            <img src="/icono.svg" alt="" />
            <h1>Un agente investiga. Una persona decide.</h1>
            <p>
              Elige una alerta. El agente leerá los movimientos, las llamadas y las políticas del
              banco, y te dirá qué cree que pasó y en qué se basa. La última palabra es tuya.
            </p>
          </div>
        )}
      </main>
    </div>
  );
}

function Detalle({ id, alCambiar }: { id: string; alCambiar: (i: Investigacion) => void }) {
  const [caso, setCaso] = useState<Caso | null>(null);
  const [reglas, setReglas] = useState<Reglas | null>(null);
  const [inv, setInv] = useState<Investigacion | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [abriendo, setAbriendo] = useState(false);
  const falla = useCallback((e: Error) => setError(e.message), []);

  useEffect(() => {
    api.caso(id).then(setCaso, falla);
    api.reglas(id).then(setReglas, falla);
    const guardada = leerGuardadas()[id];
    // Si el servidor ya no la tiene, se puede investigar de nuevo.
    if (guardada) api.ver(guardada).then(setInv, () => undefined);
  }, [id, falla]);

  useEffect(() => {
    if (inv) alCambiar(inv);
  }, [inv, alCambiar]);

  useEffect(() => {
    if (inv?.situacion !== "investigando") return;
    const t = setTimeout(() => api.ver(inv.id).then(setInv, falla), 800);
    return () => clearTimeout(t);
  }, [inv, falla]);

  const investigar = async () => {
    setError(null);
    setAbriendo(true);
    try {
      const nueva = await api.investigar(id);
      localStorage.setItem(GUARDADAS, JSON.stringify({ ...leerGuardadas(), [id]: nueva.id }));
      setInv(nueva);
    } catch (e) {
      falla(e as Error);
    }
    setAbriendo(false);
  };

  const citadas = useMemo(
    () => new Set(inv?.veredicto?.evidencias.map((e) => e.id) ?? []),
    [inv?.veredicto],
  );

  if (!caso) return error ? <p role="alert" className="error">{error}</p> : <p>Cargando el caso…</p>;
  const alertado = caso.movimientos.find((m) => m.id === caso.alerta.movimiento_id);
  const investigando = abriendo || inv?.situacion === "investigando";

  return (
    <article>
      <a href="#" className="volver">
        <svg aria-hidden="true" viewBox="0 0 20 20">
          <path d="M12 4l-6 6 6 6" />
        </svg>
        Volver a las alertas
      </a>
      <header className="caso">
        <div>
          <h1>
            {alertado && soles(alertado.monto_centimos)} de {caso.cuenta.titular}
          </h1>
          <p>
            Cuenta de {caso.cuenta.segmento} en {caso.cuenta.ciudad}, abierta en{" "}
            {new Date(caso.cuenta.abierta_el).getFullYear()}. {caso.alerta.motivo}.
          </p>
        </div>
        {inv ? (
          <Etiqueta i={inv} />
        ) : (
          <button className="principal" onClick={investigar} disabled={investigando}>
            {investigando ? "Investigando…" : "Investigar"}
          </button>
        )}
      </header>
      {error && <p role="alert" className="error">{error}</p>}
      <Linea caso={caso} citadas={citadas} />
      <div className="columnas">
        <div aria-live="polite">
          {investigando && <p>El agente está leyendo el caso…</p>}
          {inv && inv.situacion !== "investigando" && (
            <>
              <Propuesta i={inv} caso={caso} />
              <Pasos pasos={inv.pasos} />
              <p className="pie">
                {inv.modelo === "simulado"
                  ? "Esta demo usa un agente simulado, sin inteligencia artificial: sirve para probar el recorrido, no para medir aciertos."
                  : `${inv.modelo}: ${inv.uso.llamadas} consultas, US$ ${inv.uso.costo_usd.toFixed(4)}.`}
              </p>
            </>
          )}
          {!inv && !investigando && (
            <p className="vacio">Todavía nadie investigó esta alerta.</p>
          )}
        </div>
        <div>
          {inv?.situacion === "esperando_decision" && (
            <Decidir alDecidir={(d) => api.decidir(inv.id, d).then(setInv, falla)} />
          )}
          {inv?.decision && (
            <div className="firmada">
              <h2>
                {inv.decision.persona} decidió: {DECISION[inv.decision.decision].toLowerCase()}
              </h2>
              {inv.decision.comentario && <p>{inv.decision.comentario}</p>}
            </div>
          )}
          {reglas && (
            <div className="reglas">
              <h2>Qué diría el sistema de reglas</h2>
              <p>
                {reglas.es_fraude ? "Fraude" : "Legítimo"}, con {reglas.puntaje} puntos.
              </p>
              <ul>
                {reglas.activadas.map((r) => (
                  <li key={r.nombre}>
                    {REGLA(r.nombre)} <span>{r.puntos}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </article>
  );
}
