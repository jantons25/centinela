import { useMemo, useState } from "react";
import type { Caso, Movimiento } from "./api";
import { Caja } from "./Caja";
import { dia, fechaHora, nombreEvento, soles } from "./textos";

const ANCHO = 1000;
const TECHO = 30;
const EJE = 210;
const CARRIL_ENTRADAS = 238;
const CARRIL_EVENTOS = 266;
const MARGEN = 104;
const DIA = 86_400_000;

/** En pantallas angostas se desplaza: empieza por el final, donde está la alerta. */
const alFinal = (e: HTMLDivElement | null) => {
  if (e) e.scrollLeft = e.scrollWidth;
};

/** Cuánto suele pagar la cuenta. Deja fuera el último día: si el fraude es una ráfaga, no es costumbre. */
export function habitual(caso: Caso) {
  const alertado = caso.movimientos.find((m) => m.id === caso.alerta.movimiento_id);
  if (!alertado) return null;
  const montos = caso.movimientos
    .filter((m) => m.sentido === "salida" && Date.parse(m.fecha) < Date.parse(alertado.fecha) - DIA)
    .map((m) => m.monto_centimos)
    .sort((a, b) => a - b);
  if (montos.length < 6) return null;
  const en = (parte: number) => montos[Math.round(parte * (montos.length - 1))] as number;
  return { desde: en(0.1), hasta: en(0.9), veces: Math.round(alertado.monto_centimos / en(0.5)) };
}

/** Los pagos que salen, por monto. La franja es lo habitual; el punto con aro es la operación alertada. */
export function Linea({ caso, citadas }: { caso: Caso; citadas: ReadonlySet<string> }) {
  const [dias, setDias] = useState(30);
  const [activo, setActivo] = useState<string | null>(null);
  const normal = useMemo(() => habitual(caso), [caso]);
  const fin = Date.parse(caso.alerta.creada_el);
  const inicio = fin - dias * DIA;
  const x = (f: string) => MARGEN + 10 + ((Date.parse(f) - inicio) / (fin - inicio)) * (ANCHO - MARGEN - 34);
  const movimientos = caso.movimientos.filter((m) => Date.parse(m.fecha) >= inicio);
  const eventos = caso.eventos.filter((e) => Date.parse(e.fecha) >= inicio);
  const esAlertado = (m: Movimiento) => m.id === caso.alerta.movimiento_id;
  const enAltura = (m: Movimiento) => m.sentido === "salida" || esAlertado(m);
  const mayor = Math.max(...movimientos.filter(enAltura).map((m) => m.monto_centimos), normal?.hasta ?? 0, 1);
  const y = (centimos: number) => EJE - 6 - (centimos / mayor) * (EJE - 6 - TECHO);

  const mov = caso.movimientos.find((m) => m.id === activo);
  const evento = caso.eventos.find((e) => e.id === activo);
  const tramos = dias === 7 ? 7 : 4;
  const marcas = Array.from({ length: tramos + 1 }, (_, i) => inicio + ((fin - inicio) * i) / tramos);
  // La alertada va al final para que nada la tape.
  const enOrden = [...movimientos].sort((a, b) => Number(esAlertado(a)) - Number(esAlertado(b)));

  const rangos = (
    <div className="rangos" role="group" aria-label="Periodo">
      {[
        [1, "1 día"],
        [7, "7 días"],
        [30, "30 días"],
        [60, "60 días"],
      ].map(([n, texto]) => (
        <button key={n} aria-pressed={dias === n} onClick={() => setDias(n as number)}>
          {texto}
        </button>
      ))}
    </div>
  );

  return (
    <Caja titulo="Movimientos de la cuenta" extra={rangos}>
      <div className="linea">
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
          ) : (
            "Pasa el cursor por un punto, o tócalo, para ver su detalle."
          )}
        </p>
      <div className="rollo" ref={alFinal}>
        <svg viewBox={`0 0 ${ANCHO} 306`} onPointerLeave={() => setActivo(null)}>
          {normal && (
            <>
              <rect
                x={MARGEN}
                y={y(normal.hasta) - 8}
                width={ANCHO - MARGEN}
                height={y(normal.desde) - y(normal.hasta) + 16}
                rx="8"
                className="franja"
              />
              <text x={MARGEN - 10} y={(y(normal.desde) + y(normal.hasta)) / 2 + 5} textAnchor="end">
                Lo habitual
              </text>
            </>
          )}
          <line x1={MARGEN} x2={ANCHO} y1={EJE} y2={EJE} className="eje" />
          <text x={MARGEN - 10} y={CARRIL_ENTRADAS + 5} textAnchor="end">
            Entradas
          </text>
          <text x={MARGEN - 10} y={CARRIL_EVENTOS + 5} textAnchor="end">
            Avisos
          </text>
          {enOrden.map((m) => {
            const alertado = esAlertado(m);
            const px = x(m.fecha);
            const py = enAltura(m) ? y(m.monto_centimos) : CARRIL_ENTRADAS;
            const izquierda = px > ANCHO / 2;
            const lado = izquierda ? px - 26 : px + 26;
            return (
              <g
                key={m.id}
                className={`punto ${alertado ? "alertado" : m.sentido}${activo === m.id ? " activa" : ""}`}
                tabIndex={0}
                role="img"
                aria-label={`${alertado ? "Operación alertada. " : ""}${m.sentido === "entrada" ? "Entró" : "Salió"} ${soles(m.monto_centimos)}, ${fechaHora(m.fecha)}, ${m.contraparte}`}
                onPointerEnter={() => setActivo(m.id)}
                onFocus={() => setActivo(m.id)}
                onBlur={() => setActivo(null)}
              >
                {alertado && <line x1={px} x2={px} y1={py + 14} y2={EJE} />}
                <circle cx={px} cy={py} r={alertado ? 20 : 12} className="zona" />
                <circle cx={px} cy={py} r={alertado ? 6 : 5} className="p" />
                {alertado && <circle cx={px} cy={py} r="13" className="aro" />}
                {citadas.has(m.id) && <circle cx={px} cy={py} r={alertado ? 18 : 9.5} className="cita" />}
                {alertado && (
                  <>
                    <text x={lado} y={py} textAnchor={izquierda ? "end" : "start"} className="rotulo">
                      {soles(m.monto_centimos)} {m.sentido === "salida" ? "a" : "de"} {m.contraparte}
                    </text>
                    <text x={lado} y={py + 20} textAnchor={izquierda ? "end" : "start"}>
                      {normal && normal.veces >= 2 ? `${normal.veces} veces su pago normal` : "Operación alertada"}
                    </text>
                  </>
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
              <circle cx={x(e.fecha)} cy={CARRIL_EVENTOS} r="12" className="zona" />
              <path d={`M${x(e.fecha)} ${CARRIL_EVENTOS - 6}l6 6-6 6-6-6z`} className="p" />
              {citadas.has(e.id) && <circle cx={x(e.fecha)} cy={CARRIL_EVENTOS} r="10" className="cita" />}
            </g>
          ))}
          {marcas.map((f, i) => (
            <text
              key={f}
              x={MARGEN + 10 + ((ANCHO - MARGEN - 34) * i) / tramos}
              y="300"
              textAnchor={i === tramos ? "end" : "middle"}
            >
              {dias === 1 ? fechaHora(f) : dia(f)}
            </text>
          ))}
        </svg>
      </div>
      <ul className="leyenda">
        <li className="l-salida">Pago que salió</li>
        {normal && <li className="l-habitual">Lo habitual, hasta {soles(normal.hasta)}</li>}
        <li className="l-entrada">Dinero que entró</li>
        <li className="l-alertado">Operación alertada</li>
        <li className="l-evento">Clave, equipo o llamada</li>
        {citadas.size > 0 && <li className="l-cita">Citado por el agente</li>}
      </ul>
      </div>
    </Caja>
  );
}
