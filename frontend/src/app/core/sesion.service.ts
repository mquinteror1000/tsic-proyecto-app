import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { Observable, tap } from 'rxjs';
import { Sesion, Usuario } from './modelos';

const CLAVE = 'cafetsic.sesion';

/**
 * Sesion del usuario. Solo se guarda el token (JWT con caducidad) y los datos publicos del
 * usuario; la contrasena nunca se guarda ni se conserva en memoria despues de enviarla.
 */
@Injectable({ providedIn: 'root' })
export class SesionService {
  private http = inject(HttpClient);
  private router = inject(Router);

  private sesion = signal<Sesion | null>(this.leer());

  readonly usuario = computed(() => this.sesion()?.usuario ?? null);
  readonly token = computed(() => this.sesion()?.token ?? null);
  readonly activa = computed(() => this.sesion() !== null);
  readonly esTrabajador = computed(() => this.usuario()?.rol === 'trabajador');
  readonly puntos = computed(() => this.usuario()?.puntos ?? 0);

  entrar(usuario: string, password: string): Observable<Sesion> {
    return this.http.post<Sesion>('/api/auth/login', { usuario, password }).pipe(tap((s) => this.guardar(s)));
  }

  registrar(datos: { nombre: string; apellido: string; usuario: string; password: string; nombre_vaso: string }): Observable<Sesion> {
    return this.http.post<Sesion>('/api/auth/registro', datos).pipe(tap((s) => this.guardar(s)));
  }

  /** Vuelve a leer los datos del usuario (por ejemplo, el saldo de puntos despues de pedir). */
  refrescar(): void {
    if (!this.activa()) return;
    this.http.get<Usuario>('/api/auth/yo').subscribe({
      next: (u) => {
        const s = this.sesion();
        if (s) this.guardar({ ...s, usuario: u });
      },
    });
  }

  salir(irA = '/'): void {
    localStorage.removeItem(CLAVE);
    this.sesion.set(null);
    this.router.navigateByUrl(irA);
  }

  private guardar(s: Sesion): void {
    localStorage.setItem(CLAVE, JSON.stringify(s));
    this.sesion.set(s);
  }

  private leer(): Sesion | null {
    try {
      const s = JSON.parse(localStorage.getItem(CLAVE) ?? 'null') as Sesion | null;
      if (!s?.token) return null;
      const payload = JSON.parse(atob(s.token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
      if (typeof payload.exp !== 'number' || payload.exp * 1000 < Date.now()) {
        localStorage.removeItem(CLAVE);
        return null;
      }
      return s;
    } catch {
      localStorage.removeItem(CLAVE);
      return null;
    }
  }
}
