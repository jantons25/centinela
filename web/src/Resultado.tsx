import { Ficha } from "./Caja";
import { CAMPO, REGLA, fechaHora, nombreEvento } from "./textos";

const ES_FECHA = /^\d{4}-\d\d-\d\dT/;
/** Datos que son una palabra interna («salida», «app») y se muestran con mayúscula. */
const PALABRA = new Set(["sentido", "canal", "segmento"]);
const esObjeto = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function simple(v: unknown): string {
  if (v === null || v === "") return "No hubo";
  if (typeof v === "boolean") return v ? "Sí" : "No";
  if (typeof v === "string" && ES_FECHA.test(v)) return fechaHora(v);
  return String(v);
}

function Valor({ v }: { v: unknown }) {
  if (esObjeto(v)) {
    const datos = Object.entries(v).filter(([k]) => k !== "id");
    return (
      <Ficha
        datos={datos.map(([k, x]) => [
          CAMPO[k] ?? REGLA(k),
          k === "tipo" ? nombreEvento(String(x)) : PALABRA.has(k) ? REGLA(String(x)) : <Valor v={x} />,
          typeof x === "string" && x.length > 40,
        ])}
      />
    );
  }
  if (!Array.isArray(v)) return <>{simple(v)}</>;
  if (!v.length) return <>Ninguno</>;
  if (!v.some(esObjeto)) return <>{v.map(simple).join(", ")}</>;
  return (
    <ul className="registros">
      {v.map((x, n) => (
        <li key={n}>
          <Valor v={x} />
        </li>
      ))}
    </ul>
  );
}

/** Lo que una herramienta le devolvió al agente, en fichas legibles. Si no son datos, se muestra tal cual. */
export function Resultado({ texto }: { texto: string }) {
  let datos: unknown;
  try {
    datos = JSON.parse(texto);
  } catch {
    return <p className="resultado" tabIndex={0}>{texto}</p>;
  }
  return (
    <div className="resultado" tabIndex={0}>
      <Valor v={datos} />
    </div>
  );
}
