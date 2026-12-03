# Café tsic · frontend (Angular 21)

Tienda en línea de Café tsic: menú público, cuentas de usuario, carrito, pedidos con
seguimiento en vivo, puntos de lealtad (10% de cada compra, 1 punto = $1) y un área para
los trabajadores (tablero de órdenes y administración de productos).

| Ruta | Quién | Qué hace |
|---|---|---|
| `/` | todos | Menú. Para agregar al carrito hay que iniciar sesión. Botón «Comprar con puntos» si alcanza el saldo |
| `/registro`, `/entrar` | clientes | Registro (nombre, apellido, usuario, contraseña, nombre en tu vaso) e inicio de sesión |
| `/mis-pedidos` | clientes | Pendientes, listos para recoger y pedidos anteriores (productos, total, fecha, puntos) |
| `/tablero` | trabajadores | Órdenes: recibida → en preparación → terminado → entregado |
| `/productos` | trabajadores | Agregar, editar (imagen, título, descripción, precio, inventario) y eliminar productos |

Las APIs las sirve el Ingress: `/api/catalogo` (svc-catalogo), `/api/pedidos` (svc-pedidos),
`/api/auth` y `/api/lealtad` (svc-lealtad).

## Desarrollo

```bash
npm ci
npm start            # proxy a https://cafetsic.com (APIs de producción)
npm run start:local  # proxy a los servicios en localhost:5101/5102/5103 (proxy.local.json)
npm test             # pruebas unitarias (vitest)
npm run build        # dist/cafeteria-tsic/browser
```

En el clúster, Tekton compila con la task `npm-build` y empaqueta con `Containerfile.ci`
(nginx). `Containerfile` es la versión multi-etapa para construir sin Tekton.
