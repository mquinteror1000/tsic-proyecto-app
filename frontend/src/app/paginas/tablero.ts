import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { AvisosService, FechaPipe, HacePipe, PesosPipe, PuntosPipe } from '../core/infra';
import { ESTADOS, EstadoPedido, Pedido, Tablero, mensajeError } from '../core/modelos';

const COLUMNAS: { estado: EstadoPedido; titulo: string; accion: string; siguiente: EstadoPedido; icono: string }[] = [
  { estado: 'recibido', titulo: ESTADOS.recibido, accion: 'Preparar', siguiente: 'en_preparacion', icono: '📥' },
  { estado: 'en_preparacion', titulo: ESTADOS.en_preparacion, accion: 'Terminado', siguiente: 'listo', icono: '☕' },
  { estado: 'listo', titulo: ESTADOS.listo, accion: 'Entregar', siguiente: 'entregado', icono: '✅' },
];

@Component({
  selector: 'app-tablero',
  imports: [PesosPipe, PuntosPipe, FechaPipe, HacePipe],
  template: `
    <section class="seccion">
      <div class="seccion-cab">
        <div>
          <h1>Tablero de órdenes</h1>
          <p class="tenue">Se actualiza solo cada pocos segundos.</p>
        </div>
        <div class="kpis">
          <div><b>{{ resumen().pedidos_hoy }}</b><span>pedidos hoy</span></div>
          <div><b>{{ resumen().ventas_hoy | pesos }}</b><span>ventas hoy</span></div>
          <div><b>{{ resumen().entregados_hoy }}</b><span>entregados hoy</span></div>
        </div>
      </div>

      <div class="tablero">
        @for (c of columnas; track c.estado) {
          <div class="columna" [attr.data-estado]="c.estado">
            <h2>{{ c.icono }} {{ c.titulo }} <span class="cuenta">{{ porEstado()[c.estado].length }}</span></h2>
            @for (p of porEstado()[c.estado]; track p.id) {
              <article class="orden">
                <header>
                  <span class="vaso-nombre">{{ p.nombre_vaso || 'Cliente' }}</span>
                  <span class="tenue">#{{ p.id }}</span>
                </header>
                <ul>@for (i of p.items; track $index) { <li><b>{{ i.cantidad }}×</b> {{ i.nombre }}</li> }</ul>
                <footer>
                  <small class="tenue" [title]="p.creado_en | fecha">{{ p.creado_en | hace: ahora() }}</small>
                  @if (p.metodo_pago === 'puntos') { <span class="chip chip-puntos">★ {{ p.puntos_usados | puntos }}</span> }
                  @else { <b>{{ p.total | pesos }}</b> }
                </footer>
                <button class="btn btn-bloque btn-sm" [class.btn-verde]="c.estado === 'listo'" (click)="avanzar(p, c.siguiente)" [disabled]="moviendo() === p.id">
                  {{ moviendo() === p.id ? '…' : c.accion }} →
                </button>
              </article>
            } @empty {
              <p class="columna-vacia">Sin órdenes</p>
            }
          </div>
        }
      </div>
    </section>
  `,
})
export class TableroPagina {
  private http = inject(HttpClient);
  private avisos = inject(AvisosService);

  protected columnas = COLUMNAS;
  private pedidos = signal<Pedido[]>([]);
  protected resumen = signal<Tablero['resumen']>({ pedidos_hoy: 0, ventas_hoy: 0, entregados_hoy: 0 });
  protected moviendo = signal<number | null>(null);
  protected ahora = signal(Date.now());
  private conocidos: Set<number> | null = null;

  protected porEstado = computed(() => {
    const r: Record<EstadoPedido, Pedido[]> = { recibido: [], en_preparacion: [], listo: [], entregado: [] };
    for (const p of this.pedidos()) r[p.estado]?.push(p);
    return r;
  });

  constructor() {
    this.cargar();
    const t = setInterval(() => this.cargar(), 4000);
    inject(DestroyRef).onDestroy(() => clearInterval(t));
  }

  private cargar(): void {
    this.http.get<Tablero>('/api/pedidos/tablero').subscribe({
      next: (r) => {
        const nuevos = this.conocidos ? r.pedidos.filter((p) => !this.conocidos!.has(p.id)) : [];
        for (const p of nuevos) this.avisos.mostrar(`📥 Nueva orden #${p.id} de ${p.nombre_vaso ?? 'cliente'}`, 'info', 6000);
        this.conocidos = new Set(r.pedidos.map((p) => p.id));
        this.pedidos.set(r.pedidos);
        this.resumen.set(r.resumen);
        this.ahora.set(Date.now());
      },
    });
  }

  avanzar(p: Pedido, estado: EstadoPedido): void {
    this.moviendo.set(p.id);
    this.http.patch(`/api/pedidos/${p.id}/estado`, { estado }).subscribe({
      next: () => {
        this.moviendo.set(null);
        if (estado === 'entregado') this.avisos.mostrar(`Pedido #${p.id} entregado a ${p.nombre_vaso ?? 'cliente'}.`);
        this.cargar();
      },
      error: (e) => {
        this.moviendo.set(null);
        this.avisos.mostrar(mensajeError(e), 'error');
        this.cargar();
      },
    });
  }
}
