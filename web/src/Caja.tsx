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

/** Un dato por renglón: el nombre a la izquierda y el valor a la derecha. */
export function Ficha({ datos }: { datos: [nombre: string, valor: ReactNode][] }) {
  return (
    <dl className="ficha">
      {datos.map(([nombre, valor]) => (
        <div key={nombre}>
          <dt>{nombre}</dt>
          <dd>{valor}</dd>
        </div>
      ))}
    </dl>
  );
}
