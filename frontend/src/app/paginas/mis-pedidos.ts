import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { SesionService } from '../core/sesion.service';
import { AvisosService, FechaPipe, PesosPipe, PuntosPipe } from '../core/infra';
import { EstadoPedido, Pedido } from '../core/modelos';

const PASOS: { estado: EstadoPedido; texto: string }[] = [
  { estado: 'recibido', texto: 'Recibido' },
  { estado: 'en_preparacion', texto: 'En preparación' },
  { estado: 'listo', texto: 'Listo para recoger' },
];

@Component({
  selector: 'app-mis-pedidos',
  imports: [RouterLink, PesosPipe, PuntosPipe, FechaPipe],
  template: `
    <section class="seccion">
      <div class="seccion-cab">
        <h1>Mis pedidos</h1>
        <div class="tarjeta-puntos">
          <span>Tus puntos</span>
          <b>★ {{ sesion.puntos() | puntos }}</b>
          <small>equivalen a {{ sesion.puntos() | pesos }}</small>
        </div>
      </div>

      @if (cargando()) {
        <div class="tarjeta esqueleto alto"></div>
      } @else {
        @if (listos().length) {
          <h2 class="subtitulo listo-txt">🔔 Listos para recoger</h2>
          <div class="lista-pedidos">
            @for (p of listos(); track p.id) {
              <article class="pedido destacado">
                <header><b>Pedido #{{ p.id }}</b><span class="estado estado-listo">¡Listo!</span></header>
                <p class="vaso">Pregunta por el vaso de <b>«{{ p.nombre_vaso }}»</b></p>
                <ul>@for (i of p.items; track $index) { <li>{{ i.cantidad }} × {{ i.nombre }}</li> }</ul>
                <footer><span>{{ p.creado_en | fecha }}</span><b>{{ p.total | pesos }}</b></footer>
              </article>
            }
          </div>
        }

        <h2 class="subtitulo">Pendientes</h2>
        @if (pendientes().length === 0) {
          <div class="vacio chico"><p>No tienes pedidos en preparación.</p><a routerLink="/" class="btn btn-claro btn-sm">Pedir algo</a></div>
        } @else {
          <div class="lista-pedidos">
            @for (p of pendientes(); track p.id) {
              <article class="pedido">
                <header><b>Pedido #{{ p.id }}</b><span class="estado" [class]="'estado estado-' + p.estado">{{ p.estado === 'recibido' ? 'Recibido' : 'En preparación' }}</span></header>
                <ol class="pasos">
                  @for (s of pasos; track s.estado; let i = $index) {
                    <li [class.hecho]="i <= indice(p.estado)">{{ s.texto }}</li>
                  }
                </ol>
                <ul>@for (i of p.items; track $index) { <li>{{ i.cantidad }} × {{ i.nombre }}</li> }</ul>
                <footer>
                  <span>{{ p.creado_en | fecha }}</span>
                  <b>@if (p.metodo_pago === 'puntos') { ★ {{ p.puntos_usados | puntos }} } @else { {{ p.total | pesos }} }</b>
                </footer>
              </article>
            }
          </div>
        }

        <h2 class="subtitulo">Pedidos anteriores</h2>
        @if (anteriores().length === 0) {
          <p class="tenue">Aquí verás tus pedidos ya entregados.</p>
        } @else {
          <div class="tabla-envoltura">
            <table class="tabla">
              <thead><tr><th>Fecha</th><th>Productos</th><th class="der">Total</th><th class="der">Puntos</th></tr></thead>
              <tbody>
                @for (p of anteriores(); track p.id) {
                  <tr>
                    <td data-titulo="Fecha">{{ p.creado_en | fecha }}<br /><small class="tenue">#{{ p.id }}</small></td>
                    <td data-titulo="Productos"><span class="celda-items">@for (i of p.items; track $index) { <span>{{ i.cantidad }} × {{ i.nombre }}</span> }</span></td>
                    <td data-titulo="Total" class="der">{{ p.total | pesos }}</td>
                    <td data-titulo="Puntos" class="der">
                      @if (p.metodo_pago === 'puntos') { <span class="tenue">Pagado con {{ p.puntos_usados | puntos }}</span> }
                      @else { <span class="puntos-txt">+{{ p.puntos_obtenidos | puntos }}</span> }
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      }
    </section>
  `,
})
export class MisPedidosPagina {
  protected sesion = inject(SesionService);
  private http = inject(HttpClient);
  private avisos = inject(AvisosService);

  protected pasos = PASOS;
  protected cargando = signal(true);
  private activos = signal<Pedido[]>([]);
  protected anteriores = signal<Pedido[]>([]);
  protected listos = computed(() => this.activos().filter((p) => p.estado === 'listo'));
  protected pendientes = computed(() => this.activos().filter((p) => p.estado !== 'listo'));
  private estadosPrevios = new Map<number, EstadoPedido>();

  constructor() {
    this.cargar();
    const t = setInterval(() => this.cargar(), 5000);
    inject(DestroyRef).onDestroy(() => clearInterval(t));
  }

  indice(e: EstadoPedido): number {
    return PASOS.findIndex((s) => s.estado === e);
  }

  private cargar(): void {
    this.http.get<{ activos: Pedido[]; anteriores: Pedido[] }>('/api/pedidos/mios').subscribe({
      next: (r) => {
        // Aviso cuando un pedido cambia a "listo" o se entrega.
        for (const p of r.activos) {
          const antes = this.estadosPrevios.get(p.id);
          if (antes && antes !== p.estado && p.estado === 'listo') this.avisos.mostrar(`🔔 ¡Tu pedido #${p.id} está listo!`, 'ok', 8000);
        }
        const anterioresAntes = this.anteriores().length;
        this.estadosPrevios = new Map(r.activos.map((p) => [p.id, p.estado]));
        this.activos.set(r.activos);
        this.anteriores.set(r.anteriores);
        if (!this.cargando() && r.anteriores.length > anterioresAntes) this.sesion.refrescar();
        this.cargando.set(false);
      },
      error: () => this.cargando.set(false),
    });
  }
}
