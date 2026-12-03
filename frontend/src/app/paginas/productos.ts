import { Component, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { AvisosService, PesosPipe } from '../core/infra';
import { ErrorApi, Producto, iconoCategoria, mensajeError, urlImagen } from '../core/modelos';

interface Borrador {
  id: number | null;
  nombre: string;
  categoria: string;
  descripcion: string;
  precio: number | null;
  inventario: number | null;
  /** undefined = no se toco, null = quitar, string = data URL nueva */
  imagen?: string | null;
  vista: string | null;
}

/** Reduce la imagen en el navegador (max 800 px, JPEG) para que pese poco al subirla. */
function reducirImagen(archivo: File): Promise<string> {
  return new Promise((ok, mal) => {
    const lector = new FileReader();
    lector.onerror = () => mal(new Error('No se pudo leer el archivo.'));
    lector.onload = () => {
      const img = new Image();
      img.onerror = () => mal(new Error('El archivo no es una imagen válida.'));
      img.onload = () => {
        const escala = Math.min(1, 800 / Math.max(img.width, img.height));
        const c = document.createElement('canvas');
        c.width = Math.round(img.width * escala);
        c.height = Math.round(img.height * escala);
        c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height);
        ok(c.toDataURL('image/jpeg', 0.85));
      };
      img.src = lector.result as string;
    };
    lector.readAsDataURL(archivo);
  });
}

@Component({
  selector: 'app-productos',
  imports: [PesosPipe],
  template: `
    <section class="seccion">
      <div class="seccion-cab">
        <div>
          <h1>Productos</h1>
          <p class="tenue">Los productos con inventario 0 no se muestran a los clientes.</p>
        </div>
        <div class="fila-acciones">
          <input class="buscar" type="search" placeholder="Buscar…" (input)="busqueda.set($any($event.target).value)" aria-label="Buscar producto" />
          <button class="btn" (click)="nuevo()">+ Agregar producto</button>
        </div>
      </div>

      <div class="lista-admin">
        @for (p of filtrados(); track p.id) {
          <article class="fila-producto" [class.agotado]="p.inventario === 0">
            <div class="mini grande">
              @if (img(p); as src) { <img [src]="src" alt="" loading="lazy" /> } @else { <span>{{ icono(p.categoria) }}</span> }
            </div>
            <div class="fila-info">
              <b>{{ p.nombre }}</b>
              <small class="tenue">{{ p.categoria }}</small>
              <small class="desc">{{ p.descripcion }}</small>
            </div>
            <div class="fila-datos">
              <span class="precio">{{ p.precio | pesos }}</span>
              <span class="inv" [class.inv-cero]="p.inventario === 0" [class.inv-bajo]="p.inventario > 0 && p.inventario <= 5">
                {{ p.inventario === 0 ? 'Agotado · oculto' : p.inventario + ' en inventario' }}
              </span>
            </div>
            <div class="fila-botones">
              <button class="btn btn-claro btn-sm" (click)="editar(p)">Editar</button>
              <button class="btn btn-peligro btn-sm" (click)="eliminar(p)">Eliminar</button>
            </div>
          </article>
        } @empty {
          <p class="tenue">No hay productos.</p>
        }
      </div>
    </section>

    @if (borrador(); as b) {
      <div class="velo" (click)="cerrar()"></div>
      <div class="modal" role="dialog" aria-modal="true" [attr.aria-label]="b.id ? 'Editar producto' : 'Nuevo producto'">
        <header class="cajon-cab">
          <h2>{{ b.id ? 'Editar producto' : 'Nuevo producto' }}</h2>
          <button class="btn-icono" (click)="cerrar()" aria-label="Cerrar">✕</button>
        </header>
        <form (submit)="guardar($event)" novalidate class="form-producto">
          <div class="foto-editor">
            <div class="foto">
              @if (b.vista) { <img [src]="b.vista" alt="Vista previa" /> } @else { <span class="foto-icono">{{ icono(b.categoria) }}</span> }
            </div>
            <label class="btn btn-claro btn-sm">Cambiar imagen
              <input type="file" accept="image/jpeg,image/png,image/webp" (change)="elegirImagen($event)" hidden />
            </label>
            @if (b.vista) { <button type="button" class="btn-link" (click)="quitarImagen()">Quitar imagen</button> }
            @if (campos()['imagen']) { <small class="error-campo">{{ campos()['imagen'] }}</small> }
          </div>
          <div class="form-campos">
            <label>Título
              <input name="nombre" [value]="b.nombre" maxlength="100" required [class.mal]="campos()['nombre']" />
              @if (campos()['nombre']) { <small class="error-campo">{{ campos()['nombre'] }}</small> }
            </label>
            <label>Categoría
              <input name="categoria" [value]="b.categoria" maxlength="50" list="categorias" required [class.mal]="campos()['categoria']" />
              <datalist id="categorias">@for (c of categorias(); track c) { <option [value]="c"></option> }</datalist>
              @if (campos()['categoria']) { <small class="error-campo">{{ campos()['categoria'] }}</small> }
            </label>
            <label>Descripción
              <textarea name="descripcion" rows="3" maxlength="500" [value]="b.descripcion"></textarea>
            </label>
            <div class="dos">
              <label>Precio ($)
                <input name="precio" type="number" min="0.5" step="0.5" [value]="b.precio ?? ''" required [class.mal]="campos()['precio']" />
                @if (campos()['precio']) { <small class="error-campo">{{ campos()['precio'] }}</small> }
              </label>
              <label>Inventario
                <input name="inventario" type="number" min="0" step="1" [value]="b.inventario ?? ''" required [class.mal]="campos()['inventario']" />
                @if (campos()['inventario']) { <small class="error-campo">{{ campos()['inventario'] }}</small> }
              </label>
            </div>
            @if (error()) { <p class="error-form" role="alert">{{ error() }}</p> }
            <div class="fila-botones">
              <button type="button" class="btn btn-claro" (click)="cerrar()">Cancelar</button>
              <button class="btn" [disabled]="guardando()">{{ guardando() ? 'Guardando…' : 'Guardar' }}</button>
            </div>
          </div>
        </form>
      </div>
    }
  `,
})
export class ProductosPagina {
  private http = inject(HttpClient);
  private avisos = inject(AvisosService);

  protected productos = signal<Producto[]>([]);
  protected busqueda = signal('');
  protected borrador = signal<Borrador | null>(null);
  protected guardando = signal(false);
  protected error = signal('');
  protected campos = signal<Record<string, string>>({});
  protected img = urlImagen;
  protected icono = iconoCategoria;

  protected categorias = computed(() => [...new Set(this.productos().map((p) => p.categoria))]);
  protected filtrados = computed(() => {
    const q = this.busqueda().trim().toLowerCase();
    return this.productos().filter((p) => !q || p.nombre.toLowerCase().includes(q) || p.categoria.toLowerCase().includes(q));
  });

  constructor() {
    this.cargar();
  }

  private cargar(): void {
    this.http.get<Producto[]>('/api/catalogo/admin/productos').subscribe({
      next: (l) => this.productos.set(l),
      error: (e) => this.avisos.mostrar(mensajeError(e), 'error'),
    });
  }

  nuevo(): void {
    this.abrir({ id: null, nombre: '', categoria: '', descripcion: '', precio: null, inventario: 20, vista: null });
  }

  editar(p: Producto): void {
    this.abrir({ id: p.id, nombre: p.nombre, categoria: p.categoria, descripcion: p.descripcion, precio: p.precio, inventario: p.inventario, vista: urlImagen(p) });
  }

  private abrir(b: Borrador): void {
    this.campos.set({});
    this.error.set('');
    this.borrador.set(b);
  }

  cerrar(): void {
    this.borrador.set(null);
  }

  async elegirImagen(ev: Event): Promise<void> {
    const archivo = (ev.target as HTMLInputElement).files?.[0];
    if (!archivo) return;
    try {
      const dataUrl = await reducirImagen(archivo);
      this.borrador.update((b) => (b ? { ...b, imagen: dataUrl, vista: dataUrl } : b));
      this.campos.update((c) => ({ ...c, imagen: '' }));
    } catch (e) {
      this.campos.update((c) => ({ ...c, imagen: (e as Error).message }));
    }
  }

  quitarImagen(): void {
    this.borrador.update((b) => (b ? { ...b, imagen: null, vista: null } : b));
  }

  guardar(ev: Event): void {
    ev.preventDefault();
    const b = this.borrador();
    if (!b) return;
    const f = ev.target as HTMLFormElement;
    const v = (n: string) => (f.elements.namedItem(n) as HTMLInputElement).value;
    const cuerpo: Record<string, unknown> = {
      nombre: v('nombre').trim(),
      categoria: v('categoria').trim(),
      descripcion: v('descripcion').trim(),
      precio: Number(v('precio')),
      inventario: Number(v('inventario')),
    };
    if (b.imagen !== undefined) cuerpo['imagen'] = b.imagen;

    this.guardando.set(true);
    this.error.set('');
    const peticion = b.id
      ? this.http.put<Producto>(`/api/catalogo/admin/productos/${b.id}`, cuerpo)
      : this.http.post<Producto>('/api/catalogo/admin/productos', cuerpo);
    peticion.subscribe({
      next: (p) => {
        this.guardando.set(false);
        this.borrador.set(null);
        this.avisos.mostrar(b.id ? `«${p.nombre}» actualizado.` : `«${p.nombre}» agregado al menú.`);
        this.cargar();
      },
      error: (e) => {
        this.guardando.set(false);
        this.campos.set((e?.error as ErrorApi)?.campos ?? {});
        this.error.set(mensajeError(e));
      },
    });
  }

  eliminar(p: Producto): void {
    if (!confirm(`¿Eliminar «${p.nombre}» del menú? Los pedidos anteriores lo conservarán.`)) return;
    this.http.delete(`/api/catalogo/admin/productos/${p.id}`).subscribe({
      next: () => {
        this.avisos.mostrar(`«${p.nombre}» eliminado.`, 'info');
        this.cargar();
      },
      error: (e) => this.avisos.mostrar(mensajeError(e), 'error'),
    });
  }
}
