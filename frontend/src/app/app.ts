import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';

interface Producto {
  id: number;
  nombre: string;
  categoria: string;
  precio: number;
  disponible: boolean;
}

interface ItemCarrito {
  producto: Producto;
  cantidad: number;
}

interface Pedido {
  id: number;
  cliente_email: string;
  total: number;
  estado: string;
  creado_en: string;
}

interface Lealtad {
  cliente_email: string;
  puntos: number;
  movimientos: { id: number; pedido_id: number; puntos: number; concepto: string; creado_en: string }[];
}

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl:'./app.html',
  styleUrl:'./app.css'
})
export class App implements OnInit {
  private http = inject(HttpClient);

  productos: Producto[] = [];
  carrito: ItemCarrito[] = [];
  pedidos: Pedido[] = [];
  lealtad: Lealtad | null = null;

  clienteEmail = 'martin@unam.mx';
  categoriaActiva = 'Todas';
  mensaje = '';
  cargando = false;

  ngOnInit(): void {
    this.cargarProductos();
    this.cargarDatosCliente();
  }

  get categorias(): string[] {
    const cats = Array.from(new Set(this.productos.map(p => p.categoria)));
    return ['Todas', ...cats];
  }

  get productosFiltrados(): Producto[] {
    if (this.categoriaActiva === 'Todas') return this.productos;
    return this.productos.filter(p => p.categoria === this.categoriaActiva);
  }

  get totalCarrito(): number {
    return this.carrito.reduce((acc, item) => acc + item.producto.precio * item.cantidad, 0);
  }

  cargarProductos(): void {
    this.http.get<Producto[]>('/api/catalogo/productos').subscribe({
      next: data => (this.productos = data),
      error: () => (this.mensaje = 'Error al cargar el catálogo.')
    });
  }

  cargarDatosCliente(): void {
    const email = this.clienteEmail.trim();
    if (!email) return;

    this.http.get<Lealtad>(`/api/lealtad/puntos/${encodeURIComponent(email)}`).subscribe({
      next: data => (this.lealtad = data),
      error: () => (this.lealtad = null)
    });

    this.http.get<Pedido[]>(`/api/pedidos?cliente_email=${encodeURIComponent(email)}`).subscribe({
      next: data => (this.pedidos = data),
      error: () => (this.pedidos = [])
    });
  }

  agregarAlCarrito(producto: Producto): void {
    const existente = this.carrito.find(i => i.producto.id === producto.id);
    if (existente) {
      existente.cantidad++;
    } else {
      this.carrito.push({ producto, cantidad: 1 });
    }
  }

  quitarDelCarrito(productoId: number): void {
    const idx = this.carrito.findIndex(i => i.producto.id === productoId);
    if (idx === -1) return;
    if (this.carrito[idx].cantidad > 1) {
      this.carrito[idx].cantidad--;
    } else {
      this.carrito.splice(idx, 1);
    }
  }

  confirmarPedido(): void {
    const email = this.clienteEmail.trim();
    if (!email || this.carrito.length === 0) return;

    this.cargando = true;
    this.mensaje = '';
    const payload = {
      cliente_email: email,
      items: this.carrito.map(i => ({ producto_id: i.producto.id, cantidad: i.cantidad }))
    };

    this.http.post<any>('/api/pedidos', payload).subscribe({
      next: res => {
        this.mensaje = `Pedido #${res.pedido_id} confirmado ($${res.total} MXN). Ganaste +${res.puntos_otorgados} puntos.`;
        this.carrito = [];
        this.cargando = false;
        this.cargarDatosCliente();
      },
      error: () => {
        this.mensaje = 'No se pudo confirmar el pedido.';
        this.cargando = false;
      }
    });
  }
}
