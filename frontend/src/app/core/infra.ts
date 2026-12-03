import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, Pipe, PipeTransform, computed, effect, inject, signal } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';
import { SesionService } from './sesion.service';
import { ItemCarrito, Producto } from './modelos';

/** Agrega el token a las llamadas /api y cierra la sesion si el servidor la rechaza. */
export const tokenInterceptor: HttpInterceptorFn = (req, next) => {
  const sesion = inject(SesionService);
  const token = sesion.token();
  const conToken = token && req.url.startsWith('/api/') ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req;
  return next(conToken).pipe(
    catchError((e: HttpErrorResponse) => {
      if (e.status === 401 && token && !req.url.startsWith('/api/auth/')) {
        sesion.salir('/entrar');
      }
      return throwError(() => e);
    }),
  );
};

export const conSesion: CanActivateFn = (_r, estado) => {
  const sesion = inject(SesionService);
  return sesion.activa() ? true : inject(Router).createUrlTree(['/entrar'], { queryParams: { volver: estado.url } });
};

export const soloTrabajador: CanActivateFn = () => {
  const sesion = inject(SesionService);
  if (!sesion.activa()) return inject(Router).createUrlTree(['/entrar']);
  return sesion.esTrabajador() ? true : inject(Router).createUrlTree(['/']);
};

// ------------------------------------------------------------------ avisos (toasts)
export interface Aviso {
  id: number;
  texto: string;
  tipo: 'ok' | 'error' | 'info';
}

@Injectable({ providedIn: 'root' })
export class AvisosService {
  readonly lista = signal<Aviso[]>([]);
  private n = 0;

  mostrar(texto: string, tipo: Aviso['tipo'] = 'ok', ms = 4000): void {
    const id = ++this.n;
    this.lista.update((l) => [...l, { id, texto, tipo }]);
    setTimeout(() => this.cerrar(id), ms);
  }

  cerrar(id: number): void {
    this.lista.update((l) => l.filter((a) => a.id !== id));
  }
}

// ------------------------------------------------------------------ carrito
@Injectable({ providedIn: 'root' })
export class CarritoService {
  private static CLAVE = 'cafetsic.carrito';
  readonly items = signal<ItemCarrito[]>(this.leer());
  readonly abierto = signal(false);
  readonly piezas = computed(() => this.items().reduce((a, i) => a + i.cantidad, 0));
  readonly total = computed(() => this.items().reduce((a, i) => a + i.cantidad * i.producto.precio, 0));
  /** 10% del total en puntos (1 punto = 1 peso). */
  readonly puntosAGanar = computed(() => Math.round(this.total() * 10) / 100);

  constructor() {
    effect(() => localStorage.setItem(CarritoService.CLAVE, JSON.stringify(this.items())));
  }

  agregar(p: Producto): void {
    this.items.update((l) => {
      const i = l.find((x) => x.producto.id === p.id);
      if (i) return l.map((x) => (x === i ? { ...x, cantidad: Math.min(x.cantidad + 1, Math.min(20, p.inventario)) } : x));
      return [...l, { producto: p, cantidad: 1 }];
    });
  }

  cambiar(id: number, delta: number): void {
    this.items.update((l) =>
      l
        .map((x) => (x.producto.id === id ? { ...x, cantidad: Math.min(x.cantidad + delta, 20, x.producto.inventario) } : x))
        .filter((x) => x.cantidad > 0),
    );
  }

  quitar(id: number): void {
    this.items.update((l) => l.filter((x) => x.producto.id !== id));
  }

  vaciar(): void {
    this.items.set([]);
  }

  private leer(): ItemCarrito[] {
    try {
      return JSON.parse(localStorage.getItem(CarritoService.CLAVE) ?? '[]');
    } catch {
      return [];
    }
  }
}

// ------------------------------------------------------------------ pipes de formato (es-MX)
const PESOS = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' });
const FECHA = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Mexico_City' });
const HORA = new Intl.DateTimeFormat('es-MX', { timeStyle: 'short', timeZone: 'America/Mexico_City' });

@Pipe({ name: 'pesos' })
export class PesosPipe implements PipeTransform {
  transform(v: number | null | undefined): string {
    return PESOS.format(v ?? 0);
  }
}

@Pipe({ name: 'puntos' })
export class PuntosPipe implements PipeTransform {
  transform(v: number | null | undefined): string {
    const n = v ?? 0;
    return `${Number.isInteger(n) ? n : n.toFixed(2)} pts`;
  }
}

@Pipe({ name: 'fecha' })
export class FechaPipe implements PipeTransform {
  transform(v: string | null | undefined, solo: 'completa' | 'hora' = 'completa'): string {
    if (!v) return '';
    return (solo === 'hora' ? HORA : FECHA).format(new Date(v));
  }
}

@Pipe({ name: 'hace' })
export class HacePipe implements PipeTransform {
  transform(v: string, ahora: number): string {
    const min = Math.max(0, Math.floor((ahora - new Date(v).getTime()) / 60000));
    if (min < 1) return 'justo ahora';
    if (min < 60) return `hace ${min} min`;
    return `hace ${Math.floor(min / 60)} h ${min % 60} min`;
  }
}
