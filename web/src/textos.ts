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

/** Nombres de los datos que leen las herramientas del agente. Los que faltan se arman del nombre interno. */
export const CAMPO: Record<string, string> = {
  operacion: "Operación",
  segmento: "Tipo",
  contraparte: "Otra parte",
  concepto_escrito_por_el_cliente: "Texto del cliente",
  dispositivos_registrados: "Equipos registrados",
  dispositivo: "Equipo",
  dispositivo_reconocido: "Equipo reconocido",
  veces_la_mediana: "Veces su pago normal",
  mediana_salidas: "Su pago normal",
  contraparte_conocida: "Destino conocido",
  operaciones_previas_con_contraparte: "Pagos previos a ese destino",
  antiguedad_dias: "Días con la cuenta",
  ingresos_fallidos_24h: "Ingresos fallidos en 24 h",
  cambio_de_clave_24h: "Cambio de clave en 24 h",
  salidas_bajo_umbral_24h: "Pagos bajo el límite en 24 h",
  origenes_distintos_24h: "Orígenes distintos en 24 h",
  porcentaje_retirado_24h: "Porcentaje retirado en 24 h",
  umbral_de_reporte: "Límite de reporte",
  politicas: "Políticas",
  titulo: "Título",
};

export const EVENTO: Record<string, string> = {
  ingreso_fallido: "Ingreso fallido",
  cambio_clave: "Cambio de clave",
};
export const nombreEvento = (tipo: string) =>
  EVENTO[tipo] ?? (tipo.charAt(0).toUpperCase() + tipo.slice(1)).replaceAll("_", " ");

export const REGLA = (nombre: string) =>
  (nombre.charAt(0).toUpperCase() + nombre.slice(1)).replaceAll("_", " ");
