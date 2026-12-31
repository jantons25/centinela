import { type ReactNode, useId } from "react";

/** Un contenedor con su título: cada bloque de información del caso va en uno. */
export function Caja({ titulo, extra, children }: { titulo: string; extra?: ReactNode; children: ReactNode }) {
  const id = useId();
  return (
    <section className="caja" aria-labelledby={id}>
      <header>
        <h2 id={id}>{titulo}</h2>
        {extra}
      </header>
      <div className="cuerpo">{children}</div>
    </section>
  );
}

type Dato = [nombre: string, valor: ReactNode, ancho?: boolean];

/** Pares de nombre y valor en columnas. Los de texto largo (`ancho`) ocupan todo el renglón. */
export function Ficha({ datos }: { datos: Dato[] }) {
  return (
    <dl className="ficha">
      {datos.map(([nombre, valor, ancho]) => (
        <div key={nombre} className={ancho ? "ancho" : undefined}>
          <dt>{nombre}</dt>
          <dd>{valor}</dd>
        </div>
      ))}
    </dl>
  );
}
