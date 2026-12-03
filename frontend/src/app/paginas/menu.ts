import { Component, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { SesionService } from '../core/sesion.service';
import { AvisosService, CarritoService, PesosPipe, PuntosPipe } from '../core/infra';
import { HORARIO, Producto, iconoCategoria, mensajeError, urlImagen } from '../core/modelos';

@Component({
  selector: 'app-menu',
  imports: [RouterLink, PesosPipe, PuntosPipe],
  template: `
    <section class="hero">
      <div class="hero-texto">
        <p class="sobretitulo">Facultad de Ingeniería · UNAM</p>
        <h1>Café de especialidad<br />para mentes en ebullición.</h1>
        <p class="hero-sub">
          Pide en línea, recoge sin filas y gana el <b>10% de cada compra en puntos</b>.
          Cuando te alcancen, cambia tus puntos por tu bebida favorita.
        </p>
        <div class="hero-acciones">
          @if (!sesion.activa()) {
            <a routerLink="/registro" class="btn">Crear mi cuenta</a>
            <a routerLink="/entrar" class="btn btn-claro">Ya tengo cuenta</a>
          } @else if (!sesion.esTrabajador()) {
            <a href="#menu" class="btn">Ver el menú</a>
            <span class="chip chip-puntos grande">★ Tienes {{ sesion.puntos() | puntos }}</span>
          } @else {
            <a routerLink="/tablero" class="btn">Ir al tablero de órdenes</a>
          }
        </div>
        <p class="tenue">Servicio de {{ horario }} h · hora del centro de México</p>
      </div>
      <img class="hero-logo" src="img/logo-cafetsic.png" alt="Taza negra con el escudo de Ingeniería UNAM: logo de Café tsic" />
    </section>

    <section id="menu" class="seccion">
      <div class="seccion-cab">
        <h2>Nuestro menú</h2>
        <input class="buscar" type="search" placeholder="Buscar en el menú…" [value]="busqueda()" (input)="busqueda.set($any($event.target).value)" aria-label="Buscar producto" />
      </div>

      <div class="filtros" role="tablist">
        @for (c of categorias(); track c) {
          <button class="filtro" [class.activo]="c === categoria()" (click)="categoria.set(c)">
            @if (c !== 'Todo') { {{ icono(c) }} } {{ c }}
          </button>
        }
      </div>

      @if (cargando()) {
        <div class="rejilla">
          @for (n of [1, 2, 3, 4, 5, 6]; track n) { <div class="tarjeta esqueleto"></div> }
        </div>
      } @else if (error()) {
        <div class="vacio"><p class="vacio-icono">😕</p><p>{{ error() }}</p><button class="btn btn-claro" (click)="cargar()">Reintentar</button></div>
      } @else if (filtrados().length === 0) {
        <div class="vacio"><p class="vacio-icono">🔍</p><p>No encontramos productos con ese nombre.</p></div>
      } @else {
        <div class="rejilla">
          @for (p of filtrados(); track p.id) {
            <article class="tarjeta">
              <div class="foto">
                @if (img(p); as src) {
                  <img [src]="src" [alt]="p.nombre" loading="lazy" />
                } @else {
                  <span class="foto-icono" aria-hidden="true">{{ icono(p.categoria) }}</span>
                }
                <span class="etiqueta">{{ p.categoria }}</span>
                @if (alcanzaPuntos(p)) {
                  <button class="btn-puntos" (click)="comprarConPuntos(p)" [disabled]="canjeando() === p.id">
                    ★ {{ canjeando() === p.id ? 'Canjeando…' : 'Comprar con puntos' }}
                  </button>
                }
              </div>
              <div class="tarjeta-cuerpo">
                <h3>{{ p.nombre }}</h3>
                <p class="desc">{{ p.descripcion || 'Preparado al momento por nuestro equipo.' }}</p>
                <div class="tarjeta-pie">
                  <span class="precio">{{ p.precio | pesos }}</span>
                  @if (!sesion.esTrabajador()) {
                    <button class="btn btn-sm" (click)="agregar(p)">Agregar</button>
                  }
                </div>
                @if (p.inventario <= 5) { <p class="pocos">¡Quedan {{ p.inventario }}!</p> }
              </div>
            </article>
          }
        </div>
      }
    </section>

    <section class="seccion como">
      <div><span>1</span><h3>Crea tu cuenta</h3><p>Dinos qué nombre escribir en tu vaso.</p></div>
      <div><span>2</span><h3>Pide en línea</h3><p>Arma tu pedido y sigue su preparación en vivo.</p></div>
      <div><span>3</span><h3>Gana puntos</h3><p>10% de cada compra regresa a ti. 1 punto = $1.</p></div>
    </section>
  `,
})
export class MenuPagina {
  protected sesion = inject(SesionService);
  private carrito = inject(CarritoService);
  private avisos = inject(AvisosService);
  private http = inject(HttpClient);
  private router = inject(Router);

  protected productos = signal<Producto[]>([]);
  protected cargando = signal(true);
  protected error = signal('');
  protected categoria = signal('Todo');
  protected busqueda = signal('');
  protected canjeando = signal<number | null>(null);
  protected horario = `${HORARIO.abre}:00 a ${HORARIO.cierra}:00`;
  protected img = urlImagen;
  protected icono = iconoCategoria;

  protected categorias = computed(() => ['Todo', ...new Set(this.productos().map((p) => p.categoria))]);
  protected filtrados = computed(() => {
    const q = this.busqueda().trim().toLowerCase();
    return this.productos().filter(
      (p) =>
        (this.categoria() === 'Todo' || p.categoria === this.categoria()) &&
        (!q || p.nombre.toLowerCase().includes(q) || p.descripcion.toLowerCase().includes(q)),
    );
  });

  constructor() {
    this.cargar();
  }

  cargar(): void {
    this.cargando.set(true);
    this.error.set('');
    this.http.get<Producto[]>('/api/catalogo/productos').subscribe({
      next: (l) => {
        this.productos.set(l);
        this.cargando.set(false);
      },
      error: (e) => {
        this.error.set(mensajeError(e, 'No pudimos cargar el menú.'));
        this.cargando.set(false);
      },
    });
  }

  alcanzaPuntos(p: Producto): boolean {
    return this.sesion.activa() && !this.sesion.esTrabajador() && this.sesion.puntos() >= p.precio;
  }

  agregar(p: Producto): void {
    if (!this.sesion.activa()) {
      this.avisos.mostrar('Inicia sesión o crea tu cuenta para pedir.', 'info');
      this.router.navigate(['/entrar'], { queryParams: { volver: '/' } });
      return;
    }
    this.carrito.agregar(p);
    this.avisos.mostrar(`${p.nombre} agregado a tu pedido.`, 'ok', 2200);
  }

  comprarConPuntos(p: Producto): void {
    if (!confirm(`¿Canjear ${p.precio} puntos por «${p.nombre}»?`)) return;
    this.canjeando.set(p.id);
    this.http.post<{ pedido_id: number; saldo: number }>('/api/pedidos/con-puntos', { producto_id: p.id }).subscribe({
      next: (r) => {
        this.canjeando.set(null);
        this.sesion.refrescar();
        this.avisos.mostrar(`¡Canje listo! Pedido #${r.pedido_id}. Te quedan ${r.saldo} puntos.`);
        this.router.navigateByUrl('/mis-pedidos');
      },
      error: (e) => {
        this.canjeando.set(null);
        this.avisos.mostrar(mensajeError(e), 'error', 6000);
        this.cargar();
      },
    });
  }
}
