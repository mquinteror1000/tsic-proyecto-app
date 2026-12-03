export type Rol = 'cliente' | 'trabajador';
export type EstadoPedido = 'recibido' | 'en_preparacion' | 'listo' | 'entregado';

export interface Usuario {
  id: number;
  usuario: string;
  nombre: string;
  apellido: string;
  nombre_vaso: string;
  rol: Rol;
  puntos: number;
}

export interface Sesion {
  token: string;
  usuario: Usuario;
}

export interface Producto {
  id: number;
  nombre: string;
  categoria: string;
  precio: number;
  descripcion: string;
  inventario: number;
  tiene_imagen: boolean;
  version: number;
}

export interface ItemPedido {
  producto_id: number;
  nombre: string;
  cantidad: number;
  precio_unitario: number;
}

export interface Pedido {
  id: number;
  estado: EstadoPedido;
  total: number;
  metodo_pago: 'normal' | 'puntos';
  puntos_obtenidos: number;
  puntos_usados: number;
  nombre_vaso: string | null;
  creado_en: string;
  actualizado_en: string;
  items: ItemPedido[];
}

export interface Tablero {
  pedidos: Pedido[];
  resumen: { pedidos_hoy: number; ventas_hoy: number; entregados_hoy: number };
}

export interface ItemCarrito {
  producto: Producto;
  cantidad: number;
}

/** Errores del backend: { error, campos? } */
export interface ErrorApi {
  error: string;
  campos?: Record<string, string>;
}

export const ESTADOS: Record<EstadoPedido, string> = {
  recibido: 'Orden recibida',
  en_preparacion: 'En preparación',
  listo: 'Terminado',
  entregado: 'Entregado',
};

/** Horario de servicio (reglas de negocio): 07:00 a 11:00, hora del centro de México. */
export const HORARIO = { abre: 7, cierra: 11, zona: 'America/Mexico_City' };

export function abiertoAhora(fecha = new Date()): boolean {
  const h = Number(new Intl.DateTimeFormat('es-MX', { hour: 'numeric', hour12: false, timeZone: HORARIO.zona }).format(fecha));
  return h >= HORARIO.abre && h < HORARIO.cierra;
}

export function urlImagen(p: Producto): string | null {
  return p.tiene_imagen ? `/api/catalogo/productos/${p.id}/imagen?v=${p.version}` : null;
}

const ICONOS: [RegExp, string][] = [
  [/fr[ií]a|cold|frap/i, '🧊'],
  [/(^|\s)t[eé](\s|$)|tisana|matcha|chai/i, '🍵'],
  [/pan|reposter/i, '🥐'],
  [/aliment|comida|sandw|bagel/i, '🥪'],
  [/chocolate/i, '🍫'],
];

export function iconoCategoria(categoria: string): string {
  return ICONOS.find(([re]) => re.test(categoria))?.[1] ?? '☕';
}

export function mensajeError(e: unknown, porDefecto = 'Algo salió mal, intenta de nuevo.'): string {
  const err = (e as { error?: ErrorApi; status?: number }) ?? {};
  if (err.error && typeof err.error === 'object' && 'error' in err.error) return err.error.error;
  if (err.status === 0) return 'No hay conexión con el servidor.';
  return porDefecto;
}
