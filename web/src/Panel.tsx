import { useState } from "react";
import type { Caso, Decision, Investigacion, Paso } from "./api";
import { Caja, Ficha } from "./Caja";
import { Resultado } from "./Resultado";
import { DECISION, HERRAMIENTA, fechaHora, nombreEvento, soles } from "./textos";

export function Propuesta({ i, caso }: { i: Investigacion; caso: Caso }) {
  const v = i.veredicto;
  const modelo =
    i.modelo === "simulado"
      ? "Es un agente simulado, sin inteligencia artificial: sirve para probar el recorrido, no para medir aciertos."
      : `${i.modelo}: ${i.uso.llamadas} consultas, US$ ${i.uso.costo_usd.toFixed(4)}.`;
  if (!v)
    return (
      <>
        <p className="veredicto">El agente no llegó a una propuesta</p>
        <Ficha
          datos={[
            ["Por qué", <p>{i.sin_veredicto_porque}. Revisa los movimientos y decide tú.</p>],
            ["Modelo", <p className="suave">{modelo}</p>],
          ]}
        />
      </>
    );
  return (
    <>
      <p className={`veredicto ${v.decision}`}>
        El agente propone: {DECISION[v.decision].toLowerCase()}
        <small>Confianza {v.confianza}</small>
      </p>
      {v.intento_de_manipulacion && (
        <p className="aviso">
          <svg aria-hidden="true" viewBox="0 0 20 20">
            <path d="M10 3l8 14H2zM10 8v4M10 14.4v.2" />
          </svg>
          <span>
            Un texto de la operación intenta dar órdenes al agente. El agente no lo obedece, pero
            léelo con cuidado.
          </span>
        </p>
      )}
      <Ficha
        datos={[
          ["Por qué", <p>{v.resumen}</p>],
          [
            "Pruebas",
            <ul className="evidencias">
              {v.evidencias.map((e) => (
                <li key={e.id}>
                  <strong>{e.porque}</strong>
                  {describir(e.id, caso)}
                </li>
              ))}
            </ul>,
          ],
          [
            "Políticas",
            v.politicas.length ? (
              <ul className="evidencias">
                {v.politicas.map((id) => (
                  <li key={id}>{tituloPolitica(id, i.pasos)}</li>
                ))}
              </ul>
            ) : (
              "Ninguna"
            ),
          ],
          ["Modelo", <p className="suave">{modelo}</p>],
        ]}
      />
    </>
  );
}

function tituloPolitica(id: string, pasos: Paso[]) {
  for (const p of pasos) {
    if (p.herramienta !== "buscar_politicas" || p.es_error) continue;
    const { politicas } = JSON.parse(p.resultado) as { politicas: { id: string; titulo: string }[] };
    const hallada = politicas.find((x) => x.id === id);
    if (hallada) return `${hallada.titulo} (${id})`;
  }
  return id;
}

function describir(id: string, caso: Caso) {
  const m = caso.movimientos.find((x) => x.id === id);
  if (m) return `${soles(m.monto_centimos)} ${m.sentido === "salida" ? "a" : "de"} ${m.contraparte}, ${fechaHora(m.fecha)}`;
  const e = caso.eventos.find((x) => x.id === id);
  return e ? `${nombreEvento(e.tipo)}, ${fechaHora(e.fecha)}` : id;
}

export function Pasos({ pasos }: { pasos: Paso[] }) {
  return (
    <details className="pasos">
      <summary>
        Ver los {pasos.length} pasos del agente
      </summary>
      <ol>
        {pasos.map((p, n) => (
          <li key={n} className={p.es_error ? "rechazado" : ""}>
            <details>
              <summary>
                {HERRAMIENTA[p.herramienta] ?? `Pidió «${p.herramienta}», que no existe`}
                {p.es_error && " (rechazado)"}
              </summary>
              <Resultado texto={p.resultado} />
            </details>
          </li>
        ))}
      </ol>
    </details>
  );
}

export function Decidir({
  alDecidir,
}: {
  alDecidir: (d: { decision: Decision; persona: string; comentario: string }) => Promise<void>;
}) {
  const [persona, setPersona] = useState("");
  const [comentario, setComentario] = useState("");
  const [enviando, setEnviando] = useState(false);
  const enviar = async (decision: Decision) => {
    setEnviando(true);
    await alDecidir({ decision, persona: persona.trim(), comentario });
    setEnviando(false);
  };
  const listo = persona.trim().length >= 2 && !enviando;
  return (
    <Caja titulo="Tu decisión">
      <form className="decidir" onSubmit={(e) => e.preventDefault()}>
        <p>El agente solo propone. Nada cambia en la cuenta hasta que alguien firme.</p>
        <label>
          Nombre de quien decide
          <input value={persona} maxLength={80} onChange={(e) => setPersona(e.target.value)} />
        </label>
        <label>
          Motivo (opcional)
          <textarea
            rows={2}
            value={comentario}
            maxLength={500}
            onChange={(e) => setComentario(e.target.value)}
          />
        </label>
        <div className="botones">
          <button type="button" className="b-legitimo" disabled={!listo} onClick={() => enviar("legitimo")}>
            Marcar legítimo
          </button>
          <button type="button" className="b-fraude" disabled={!listo} onClick={() => enviar("fraude")}>
            Marcar fraude
          </button>
        </div>
      </form>
    </Caja>
  );
}
