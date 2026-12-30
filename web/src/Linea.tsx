import { useState } from "react";
import type { Caso } from "./api";
import { dia, fechaHora, nombreEvento, soles } from "./textos";

const ANCHO = 1000;
const EJE = 118;
const ALTO_BARRA = 96;
const DIA = 86_400_000;

/** En pantallas angostas se desplaza: empieza por el final, donde está la alerta. */
const alFinal = (e: HTMLDivElement | null) => {
  if (e) e.scrollLeft = e.scrollWidth;
};

/** El dinero de la cuenta en el tiempo: lo que entra sube, lo que sale baja. */
export function Linea({ caso, citadas }: { caso: Caso; citadas: ReadonlySet<string> }) {
  const [dias, setDias] = useState(7);
  const [activo, setActivo] = useState<string | null>(null);
  const fin = Date.parse(caso.alerta.creada_el);
  const inicio = fin - dias * DIA;
  const x = (f: string) => 14 + ((Date.parse(f) - inicio) / (fin - inicio)) * (ANCHO - 28);
  const movimientos = caso.movimientos.filter((m) => Date.parse(m.fecha) >= inicio);
  const eventos = caso.eventos.filter((e) => Date.parse(e.fecha) >= inicio);
  const mayor = Math.max(...movimientos.map((m) => m.monto_centimos), 1);
  // Raíz cuadrada: un envío de prueba de S/ 1 sigue visible junto a uno de S/ 5,000.
  const alto = (centimos: number) => 4 + Math.sqrt(centimos / mayor) * (ALTO_BARRA - 4);

  const mov = caso.movimientos.find((m) => m.id === (activo ?? caso.alerta.movimiento_id));
  const evento = caso.eventos.find((e) => e.id === activo);
  const tramos = dias === 7 ? 7 : 4;
  const marcas = Array.from({ length: tramos + 1 }, (_, i) => inicio + ((fin - inicio) * i) / tramos);

  return (
    <section className="linea" aria-label="Movimientos de la cuenta">
      <div className="linea-cabeza">
        <p className="linea-detalle" aria-live="polite">
          {evento ? (
            <>
              <strong>{nombreEvento(evento.tipo)}</strong> {fechaHora(evento.fecha)}.{" "}
              {evento.detalle}
            </>
          ) : mov ? (
            <>
              <strong>
                {mov.sentido === "salida" ? "Salió" : "Entró"} {soles(mov.monto_centimos)}
              </strong>{" "}
              {fechaHora(mov.fecha)}, {mov.sentido === "salida" ? "hacia" : "de"} {mov.contraparte},{" "}
              {mov.ciudad}. <q>{mov.concepto}</q>
            </>
          ) : null}
        </p>
        <div className="rangos" role="group" aria-label="Periodo">
          {[
            [1, "1 día"],
            [7, "7 días"],
            [60, "60 días"],
          ].map(([n, texto]) => (
            <button key={n} aria-pressed={dias === n} onClick={() => setDias(n as number)}>
              {texto}
            </button>
          ))}
        </div>
      </div>
      <div className="rollo" ref={alFinal}>
      <svg viewBox={`0 0 ${ANCHO} 262`} onPointerLeave={() => setActivo(null)}>
        <line x1="0" x2={ANCHO} y1={EJE} y2={EJE} className="eje" />
        {movimientos.map((m) => {
          const h = alto(m.monto_centimos);
          const entra = m.sentido === "entrada";
          const alertado = m.id === caso.alerta.movimiento_id;
          const clase = alertado ? "alertado" : m.sentido;
          const px = x(m.fecha);
          return (
            <g
              key={m.id}
              className={`barra ${clase}${activo === m.id ? " activa" : ""}`}
              tabIndex={0}
              role="img"
              aria-label={`${alertado ? "Operación alertada. " : ""}${entra ? "Entró" : "Salió"} ${soles(m.monto_centimos)}, ${fechaHora(m.fecha)}, ${m.contraparte}`}
              onPointerEnter={() => setActivo(m.id)}
              onFocus={() => setActivo(m.id)}
              onBlur={() => setActivo(null)}
            >
              <rect x={px - 9} y={entra ? EJE - h : EJE} width="18" height={h} className="zona" />
              <rect x={px - 3} y={entra ? EJE - h : EJE + 1} width="6" height={h} rx="1.5" />
              {citadas.has(m.id) && (
                <circle cx={px} cy={entra ? EJE - h - 7 : EJE + h + 8} r="3.5" className="cita" />
              )}
            </g>
          );
        })}
        {eventos.map((e) => (
          <g
            key={e.id}
            className={`evento${activo === e.id ? " activa" : ""}`}
            tabIndex={0}
            role="img"
            aria-label={`${nombreEvento(e.tipo)}, ${fechaHora(e.fecha)}. ${e.detalle}`}
            onPointerEnter={() => setActivo(e.id)}
            onFocus={() => setActivo(e.id)}
            onBlur={() => setActivo(null)}
          >
            <path d={`M${x(e.fecha)} 226l6 6-6 6-6-6z`} className={citadas.has(e.id) ? "cita" : ""} />
          </g>
        ))}
        {marcas.map((f, i) => (
          <text
            key={f}
            x={i === 0 ? 0 : i === tramos ? ANCHO : (ANCHO * i) / tramos}
            y="258"
            textAnchor={i === 0 ? "start" : i === tramos ? "end" : "middle"}
          >
            {dias === 1 ? fechaHora(f) : dia(f)}
          </text>
        ))}
      </svg>
      </div>
      <ul className="leyenda">
        <li className="l-entrada">Entra</li>
        <li className="l-salida">Sale</li>
        <li className="l-alertado">Operación alertada</li>
        <li className="l-evento">Clave, equipo o llamada</li>
        {citadas.size > 0 && <li className="l-cita">Citado por el agente</li>}
      </ul>
    </section>
  );
}
