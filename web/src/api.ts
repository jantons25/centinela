export type Sentido = "entrada" | "salida";
export type Decision = "fraude" | "legitimo" | "no_concluyente";

export interface ResumenCaso {
  id: string;
  titular: string;
  ciudad: string;
  monto_centimos: number;
  motivo: string;
  creada_el: string;
}

export interface Movimiento {
  id: string;
  fecha: string;
  sentido: Sentido;
  monto_centimos: number;
  contraparte: string;
  ciudad: string;
  concepto: string;
}

export interface Evento {
  id: string;
  fecha: string;
  tipo: string;
  detalle: string;
}

export interface Caso {
  id: string;
  alerta: { movimiento_id: string; creada_el: string; motivo: string };
  cuenta: { titular: string; segmento: string; ciudad: string; abierta_el: string };
  movimientos: Movimiento[];
  eventos: Evento[];
}

export interface Reglas {
  puntaje: number;
  es_fraude: boolean;
  activadas: { nombre: string; puntos: number }[];
}

export interface Paso {
  herramienta: string;
  datos: Record<string, unknown>;
  resultado: string;
  es_error: boolean;
}

export interface Investigacion {
  id: string;
  caso_id: string;
  modelo: string;
  situacion: "investigando" | "esperando_decision" | "cerrada";
  veredicto: {
    decision: Decision;
    confianza: string;
    resumen: string;
    evidencias: { id: string; porque: string }[];
    politicas: string[];
    intento_de_manipulacion: boolean;
  } | null;
  sin_veredicto_porque: string | null;
  pasos: Paso[];
  uso: { llamadas: number; costo_usd: number };
  decision: { decision: Decision; persona: string; comentario: string } | null;
}

async function pedir<T>(ruta: string, cuerpo?: unknown): Promise<T> {
  const r = await fetch(`/api${ruta}`, {
    ...(cuerpo === undefined
      ? {}
      : {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify(cuerpo),
        }),
  });
  if (r.ok) return (await r.json()) as T;
  const error = (await r.json().catch(() => null)) as { detail?: unknown } | null;
  throw new Error(
    typeof error?.detail === "string"
      ? error.detail
      : `El servidor no pudo atender el pedido (${r.status}). Vuelve a intentarlo.`,
  );
}

export const api = {
  casos: () => pedir<{ casos: ResumenCaso[] }>("/casos?limite=200").then((p) => p.casos),
  caso: (id: string) => pedir<Caso>(`/casos/${id}`),
  reglas: (id: string) => pedir<Reglas>(`/casos/${id}/reglas`),
  investigar: (caso_id: string) => pedir<Investigacion>("/investigaciones", { caso_id }),
  ver: (id: string) => pedir<Investigacion>(`/investigaciones/${id}`),
  decidir: (id: string, d: { decision: Decision; persona: string; comentario: string }) =>
    pedir<Investigacion>(`/investigaciones/${id}/decision`, d),
};
