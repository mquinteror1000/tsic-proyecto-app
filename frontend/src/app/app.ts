import { Component, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { SesionService } from './core/sesion.service';
import { AvisosService, CarritoService, PesosPipe, PuntosPipe } from './core/infra';
import { ANUNCIO, VERSION_TIENDA } from './core/anuncio';
import { HORARIO, abiertoAhora, iconoCategoria, mensajeError, urlImagen } from './core/modelos';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, PesosPipe, PuntosPipe],
  template: `
    <header class="barra">
      <div class="barra-in">
        <a routerLink="/" class="marca" aria-label="Café tsic, inicio">
          <img src="img/logo-cafetsic.png" alt="" width="44" height="38" />
          <span>Café <b>tsic</b></span>
        </a>

        <nav class="nav" aria-label="Principal">
          @if (sesion.esTrabajador()) {
            <a routerLink="/tablero" routerLinkActive="activo">Tablero</a>
            <a routerLink="/productos" routerLinkActive="activo">Productos</a>
            <a routerLink="/" routerLinkActive="activo" [routerLinkActiveOptions]="{ exact: true }">Menú</a>
          } @else {
            <a routerLink="/" routerLinkActive="activo" [routerLinkActiveOptions]="{ exact: true }">Menú</a>
            @if (sesion.activa()) {
              <a routerLink="/mis-pedidos" routerLinkActive="activo">Mis pedidos</a>
            }
          }
        </nav>

        <div class="acciones">
          <span class="chip" [class.chip-ok]="abierto()" [title]="'Horario de servicio: ' + horario">
            <span class="punto"></span>{{ abierto() ? 'Abierto' : 'Cerrado' }} · {{ horario }}
          </span>
          @if (sesion.activa() && !sesion.esTrabajador()) {
            <a routerLink="/mis-pedidos" class="chip chip-puntos" title="Tus puntos de lealtad (1 punto = $1)">★ {{ sesion.puntos() | puntos }}</a>
          }
          @if (!sesion.esTrabajador()) {
            <button class="btn-carrito" (click)="carrito.abierto.set(true)" aria-label="Abrir carrito">
              🛒 @if (carrito.piezas()) { <span class="globo">{{ carrito.piezas() }}</span> }
            </button>
          }
          @if (sesion.usuario(); as u) {
            <span class="saludo">Hola, <b>{{ u.nombre_vaso }}</b>@if (sesion.esTrabajador()) { <small> · equipo</small> }</span>
            <button class="btn btn-claro btn-sm" (click)="salir()">Salir</button>
          } @else {
            <a routerLink="/entrar" class="btn btn-claro btn-sm">Entrar</a>
            <a routerLink="/registro" class="btn btn-sm">Crear cuenta</a>
          }
        </div>
      </div>
    </header>

    @if (anuncio) {
      <div class="anuncio" role="status">📣 {{ anuncio }}</div>
    }

    <main class="contenido">
      <router-outlet />
    </main>

    <footer class="pie">
      <img src="img/logo-cafetsic.png" alt="" width="36" height="31" />
      <p>Café tsic · Facultad de Ingeniería, UNAM · Servicio de {{ horario }}</p>
      <p class="tenue">Construido con Tekton, desplegado por Argo CD, vigilado por Prometheus · versión {{ version }}</p>
    </footer>

    @if (carrito.abierto()) {
      <div class="velo" (click)="carrito.abierto.set(false)"></div>
      <aside class="cajon" aria-label="Carrito">
        <header class="cajon-cab">
          <h2>Tu pedido</h2>
          <button class="btn-icono" (click)="carrito.abierto.set(false)" aria-label="Cerrar">✕</button>
        </header>
        @if (carrito.items().length === 0) {
          <div class="vacio">
            <p class="vacio-icono">☕</p>
            <p>Tu carrito está vacío.</p>
            <button class="btn btn-claro" (click)="carrito.abierto.set(false)">Ver el menú</button>
          </div>
        } @else {
          <ul class="cajon-lista">
            @for (i of carrito.items(); track i.producto.id) {
              <li>
                <div class="mini">
                  @if (img(i.producto); as src) { <img [src]="src" alt="" /> } @else { <span>{{ icono(i.producto.categoria) }}</span> }
                </div>
                <div class="cajon-info">
                  <b>{{ i.producto.nombre }}</b>
                  <small>{{ i.producto.precio | pesos }} c/u</small>
                </div>
                <div class="cantidad">
                  <button (click)="carrito.cambiar(i.producto.id, -1)" aria-label="Quitar uno">−</button>
                  <span>{{ i.cantidad }}</span>
                  <button (click)="carrito.cambiar(i.producto.id, 1)" [disabled]="i.cantidad >= i.producto.inventario" aria-label="Agregar uno">+</button>
                </div>
              </li>
            }
          </ul>
          <div class="cajon-pie">
            <div class="fila"><span>Total</span><b class="grande">{{ carrito.total() | pesos }}</b></div>
            <div class="fila tenue"><span>Ganarás en puntos (10%)</span><span class="puntos-txt">+{{ carrito.puntosAGanar() | puntos }}</span></div>
            @if (sesion.usuario(); as u) {
              <p class="tenue">Escribiremos <b>«{{ u.nombre_vaso }}»</b> en tu vaso.</p>
            }
            <button class="btn btn-bloque" (click)="pedir()" [disabled]="enviando()">
              {{ enviando() ? 'Enviando…' : sesion.activa() ? 'Hacer pedido' : 'Inicia sesión para pedir' }}
            </button>
            <button class="btn-link" (click)="carrito.vaciar()">Vaciar carrito</button>
          </div>
        }
      </aside>
    }

    <div class="avisos" aria-live="polite">
      @for (a of avisos.lista(); track a.id) {
        <div class="aviso" [class]="'aviso aviso-' + a.tipo" (click)="avisos.cerrar(a.id)">{{ a.texto }}</div>
      }
    </div>
  `,
})
export class App {
  protected sesion = inject(SesionService);
  protected carrito = inject(CarritoService);
  protected avisos = inject(AvisosService);
  protected readonly anuncio = ANUNCIO;
  protected readonly version = VERSION_TIENDA;
  private http = inject(HttpClient);
  private router = inject(Router);

  protected enviando = signal(false);
  protected horario = `${HORARIO.abre}:00 a ${HORARIO.cierra}:00`;
  protected abierto = signal(abiertoAhora());
  protected img = urlImagen;
  protected icono = iconoCategoria;

  constructor() {
    this.sesion.refrescar();
    setInterval(() => this.abierto.set(abiertoAhora()), 60_000);
  }

  pedir(): void {
    if (!this.sesion.activa()) {
      this.carrito.abierto.set(false);
      this.router.navigate(['/entrar'], { queryParams: { volver: '/' } });
      return;
    }
    this.enviando.set(true);
    const items = this.carrito.items().map((i) => ({ producto_id: i.producto.id, cantidad: i.cantidad }));
    this.http.post<{ pedido_id: number; puntos_obtenidos: number }>('/api/pedidos', { items }).subscribe({
      next: (r) => {
        this.enviando.set(false);
        this.carrito.vaciar();
        this.carrito.abierto.set(false);
        this.sesion.refrescar();
        this.avisos.mostrar(`¡Pedido #${r.pedido_id} recibido! Ganaste ${r.puntos_obtenidos} puntos.`);
        this.router.navigateByUrl('/mis-pedidos');
      },
      error: (e) => {
        this.enviando.set(false);
        this.avisos.mostrar(mensajeError(e), 'error', 6000);
      },
    });
  }

  salir(): void {
    this.carrito.vaciar();
    this.sesion.salir('/');
    this.avisos.mostrar('Sesión cerrada. ¡Vuelve pronto!', 'info');
  }
}
