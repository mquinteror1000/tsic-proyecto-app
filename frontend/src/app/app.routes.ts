import { Routes } from '@angular/router';
import { conSesion, soloTrabajador } from './core/infra';

export const routes: Routes = [
  { path: '', loadComponent: () => import('./paginas/menu').then((m) => m.MenuPagina), title: 'Menú · Café tsic' },
  { path: 'entrar', loadComponent: () => import('./paginas/entrar').then((m) => m.EntrarPagina), title: 'Iniciar sesión · Café tsic' },
  { path: 'registro', loadComponent: () => import('./paginas/registro').then((m) => m.RegistroPagina), title: 'Crear cuenta · Café tsic' },
  { path: 'mis-pedidos', canActivate: [conSesion], loadComponent: () => import('./paginas/mis-pedidos').then((m) => m.MisPedidosPagina), title: 'Mis pedidos · Café tsic' },
  { path: 'tablero', canActivate: [soloTrabajador], loadComponent: () => import('./paginas/tablero').then((m) => m.TableroPagina), title: 'Tablero de órdenes · Café tsic' },
  { path: 'productos', canActivate: [soloTrabajador], loadComponent: () => import('./paginas/productos').then((m) => m.ProductosPagina), title: 'Productos · Café tsic' },
  { path: '**', redirectTo: '' },
];
