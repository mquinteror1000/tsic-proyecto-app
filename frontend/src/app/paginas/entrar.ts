import { Component, inject, input, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { SesionService } from '../core/sesion.service';
import { AvisosService } from '../core/infra';
import { mensajeError } from '../core/modelos';

@Component({
  selector: 'app-entrar',
  imports: [RouterLink],
  template: `
    <section class="panel-auth">
      <img src="img/logo-cafetsic.png" alt="" class="auth-logo" />
      <h1>Bienvenido de vuelta</h1>
      <p class="tenue">Inicia sesión para pedir y acumular puntos.</p>

      <form (submit)="enviar($event)" novalidate>
        <label>Nombre de usuario
          <input name="usuario" autocomplete="username" autocapitalize="none" spellcheck="false" required maxlength="40" />
        </label>
        <label>Contraseña
          <span class="campo-pass">
            <input name="password" [type]="ver() ? 'text' : 'password'" autocomplete="current-password" required maxlength="128" />
            <button type="button" class="btn-ojo" (click)="ver.set(!ver())" [attr.aria-label]="ver() ? 'Ocultar contraseña' : 'Mostrar contraseña'">{{ ver() ? '🙈' : '👁' }}</button>
          </span>
        </label>
        @if (error()) { <p class="error-form" role="alert">{{ error() }}</p> }
        <button class="btn btn-bloque" [disabled]="enviando()">{{ enviando() ? 'Entrando…' : 'Entrar' }}</button>
      </form>
      <p>¿Primera vez? <a routerLink="/registro" [queryParams]="{ volver: volver() }">Crea tu cuenta</a></p>
    </section>
  `,
})
export class EntrarPagina {
  private sesion = inject(SesionService);
  private avisos = inject(AvisosService);
  private router = inject(Router);

  /** Ruta a la que se regresa despues de entrar (?volver=...). */
  volver = input<string>('');
  protected ver = signal(false);
  protected enviando = signal(false);
  protected error = signal('');

  enviar(ev: Event): void {
    ev.preventDefault();
    const form = ev.target as HTMLFormElement;
    const usuario = (form.elements.namedItem('usuario') as HTMLInputElement).value.trim();
    const pass = form.elements.namedItem('password') as HTMLInputElement;
    if (!usuario || !pass.value) {
      this.error.set('Escribe tu usuario y contraseña.');
      return;
    }
    this.enviando.set(true);
    this.error.set('');
    this.sesion.entrar(usuario, pass.value).subscribe({
      next: (s) => {
        pass.value = '';
        this.avisos.mostrar(`¡Hola, ${s.usuario.nombre_vaso}!`);
        const destino = s.usuario.rol === 'trabajador' ? '/tablero' : this.volver() || '/';
        this.router.navigateByUrl(destino.startsWith('/') ? destino : '/');
      },
      error: (e) => {
        pass.value = '';
        this.enviando.set(false);
        this.error.set(mensajeError(e));
      },
    });
  }
}
