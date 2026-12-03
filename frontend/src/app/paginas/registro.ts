import { Component, computed, inject, input, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { SesionService } from '../core/sesion.service';
import { AvisosService } from '../core/infra';
import { ErrorApi, mensajeError } from '../core/modelos';

@Component({
  selector: 'app-registro',
  imports: [RouterLink],
  template: `
    <section class="panel-auth ancho">
      <img src="img/logo-cafetsic.png" alt="" class="auth-logo" />
      <h1>Crea tu cuenta</h1>
      <p class="tenue">Con tu cuenta pides en línea y ganas el 10% de cada compra en puntos.</p>

      <form (submit)="enviar($event)" novalidate class="form-2col">
        <label>Nombre
          <input name="nombre" autocomplete="given-name" required maxlength="80" [class.mal]="campos()['nombre']" />
          @if (campos()['nombre']) { <small class="error-campo">{{ campos()['nombre'] }}</small> }
        </label>
        <label>Apellido
          <input name="apellido" autocomplete="family-name" required maxlength="80" [class.mal]="campos()['apellido']" />
          @if (campos()['apellido']) { <small class="error-campo">{{ campos()['apellido'] }}</small> }
        </label>
        <label>Nombre de usuario
          <input name="usuario" autocomplete="username" autocapitalize="none" spellcheck="false" required maxlength="40" [class.mal]="campos()['usuario']" />
          <small class="ayuda">Letras, números, punto o guion. Lo usarás para entrar.</small>
          @if (campos()['usuario']) { <small class="error-campo">{{ campos()['usuario'] }}</small> }
        </label>
        <label>Nombre en tu vaso ☕
          <input name="nombre_vaso" required maxlength="40" placeholder="¿Cómo te llamamos?" [class.mal]="campos()['nombre_vaso']" />
          <small class="ayuda">Lo escribiremos en tu vaso para entregarte tu pedido.</small>
          @if (campos()['nombre_vaso']) { <small class="error-campo">{{ campos()['nombre_vaso'] }}</small> }
        </label>
        <label>Contraseña
          <span class="campo-pass">
            <input name="password" [type]="ver() ? 'text' : 'password'" autocomplete="new-password" required minlength="8" maxlength="128"
                   (input)="pass.set($any($event.target).value)" [class.mal]="campos()['password']" />
            <button type="button" class="btn-ojo" (click)="ver.set(!ver())" [attr.aria-label]="ver() ? 'Ocultar contraseña' : 'Mostrar contraseña'">{{ ver() ? '🙈' : '👁' }}</button>
          </span>
          <span class="fuerza"><span [style.width.%]="fuerza() * 25" [attr.data-nivel]="fuerza()"></span></span>
          <small class="ayuda">Mínimo 8 caracteres, con letras y números.</small>
          @if (campos()['password']) { <small class="error-campo">{{ campos()['password'] }}</small> }
        </label>
        <label>Confirma tu contraseña
          <input name="confirmar" [type]="ver() ? 'text' : 'password'" autocomplete="new-password" required maxlength="128" [class.mal]="campos()['confirmar']" />
          @if (campos()['confirmar']) { <small class="error-campo">{{ campos()['confirmar'] }}</small> }
        </label>
        @if (error()) { <p class="error-form completo" role="alert">{{ error() }}</p> }
        <button class="btn btn-bloque completo" [disabled]="enviando()">{{ enviando() ? 'Creando cuenta…' : 'Crear mi cuenta' }}</button>
      </form>
      <p>¿Ya tienes cuenta? <a routerLink="/entrar" [queryParams]="{ volver: volver() }">Inicia sesión</a></p>
    </section>
  `,
})
export class RegistroPagina {
  private sesion = inject(SesionService);
  private avisos = inject(AvisosService);
  private router = inject(Router);

  volver = input<string>('');
  protected ver = signal(false);
  protected enviando = signal(false);
  protected error = signal('');
  protected campos = signal<Record<string, string>>({});
  protected pass = signal('');
  /** 0..4: longitud, letras, numeros, simbolos/mayusculas. */
  protected fuerza = computed(() => {
    const p = this.pass();
    if (!p) return 0;
    return [p.length >= 8, /[a-zA-Z]/.test(p) && /\d/.test(p), p.length >= 12, /[^a-zA-Z0-9]/.test(p) || /[A-Z]/.test(p)].filter(Boolean).length;
  });

  enviar(ev: Event): void {
    ev.preventDefault();
    const f = ev.target as HTMLFormElement;
    const v = (n: string) => (f.elements.namedItem(n) as HTMLInputElement).value;
    const datos = {
      nombre: v('nombre').trim(),
      apellido: v('apellido').trim(),
      usuario: v('usuario').trim().toLowerCase(),
      nombre_vaso: v('nombre_vaso').trim(),
      password: v('password'),
    };
    const err: Record<string, string> = {};
    if (!datos.nombre) err['nombre'] = 'Escribe tu nombre.';
    if (!datos.apellido) err['apellido'] = 'Escribe tu apellido.';
    if (!/^[a-z0-9._-]{3,40}$/.test(datos.usuario)) err['usuario'] = 'De 3 a 40 caracteres: letras, números, punto o guion.';
    if (!datos.nombre_vaso) err['nombre_vaso'] = '¿Qué nombre escribimos en tu vaso?';
    if (datos.password.length < 8 || !/[a-zA-Z]/.test(datos.password) || !/\d/.test(datos.password))
      err['password'] = 'Mínimo 8 caracteres, con letras y números.';
    if (v('confirmar') !== datos.password) err['confirmar'] = 'Las contraseñas no coinciden.';
    this.campos.set(err);
    if (Object.keys(err).length) return;

    this.enviando.set(true);
    this.error.set('');
    this.sesion.registrar(datos).subscribe({
      next: (s) => {
        f.reset();
        this.pass.set('');
        this.avisos.mostrar(`¡Bienvenido a Café tsic, ${s.usuario.nombre_vaso}!`);
        const destino = this.volver() || '/';
        this.router.navigateByUrl(destino.startsWith('/') ? destino : '/');
      },
      error: (e) => {
        this.enviando.set(false);
        this.campos.set((e?.error as ErrorApi)?.campos ?? {});
        this.error.set(mensajeError(e));
      },
    });
  }
}
