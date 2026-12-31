import type { Investigacion } from "./api";
import { DECISION } from "./textos";

/** El estado con palabra, color y dibujo, para no depender solo del color. */
export function Etiqueta({ i }: { i: Investigacion }) {
  const decision = i.decision?.decision;
  const clase = decision ?? i.situacion;
  const texto = decision
    ? DECISION[decision]
    : { investigando: "Investigando", esperando_decision: "Por decidir", cerrada: "Cerrada" }[i.situacion];
  return (
    <span className={`etiqueta ${clase}`}>
      <svg aria-hidden="true" width="12" height="12" viewBox="0 0 12 12">
        {decision === "fraude" ? (
          <circle cx="6" cy="6" r="4" className="lleno" />
        ) : decision === "legitimo" ? (
          <path d="M2 6.5l2.8 2.8L10 3.4" />
        ) : decision === "no_concluyente" ? (
          <path d="M2 6h8" />
        ) : (
          <circle cx="6" cy="6" r="3.6" />
        )}
      </svg>
      {texto}
    </span>
  );
}
