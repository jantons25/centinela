import type { Decision } from "./api";

const moneda = new Intl.NumberFormat("es-PE", { minimumFractionDigits: 2 });
export const soles = (centimos: number) => `S/ ${moneda.format(centimos / 100)}`;

const zona = { timeZone: "America/Lima" } as const;
const conHora = new Intl.DateTimeFormat("es-PE", {
  ...zona,
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});
const soloDia = new Intl.DateTimeFormat("es-PE", { ...zona, day: "numeric", month: "short" });
export const fechaHora = (f: string | number) => conHora.format(new Date(f));
export const dia = (f: string | number) => soloDia.format(new Date(f));

export const DECISION: Record<Decision, string> = {
  fraude: "Fraude",
  legitimo: "Legítimo",
  no_concluyente: "No concluyente",
};

export const HERRAMIENTA: Record<string, string> = {
  ver_alerta: "Leyó la alerta",
  calcular_senales: "Comparó con el historial",
  ver_eventos: "Revisó claves, equipos y llamadas",
  listar_movimientos: "Listó los movimientos",
  buscar_politicas: "Buscó políticas",
  emitir_veredicto: "Entregó su propuesta",
};

export const EVENTO: Record<string, string> = {
  ingreso_fallido: "Ingreso fallido",
  cambio_clave: "Cambio de clave",
};
export const nombreEvento = (tipo: string) =>
  EVENTO[tipo] ?? (tipo.charAt(0).toUpperCase() + tipo.slice(1)).replaceAll("_", " ");

export const REGLA = (nombre: string) =>
  (nombre.charAt(0).toUpperCase() + nombre.slice(1)).replaceAll("_", " ");
