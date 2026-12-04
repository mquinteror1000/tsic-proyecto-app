// Contenido editable de la tienda. La Demo 1 (demo/demo-1-despliegue) lo cambia con sed:
// commit -> Tekton construye la imagen -> Argo CD la despliega -> el cambio aparece en
// cafetsic.com sin tocar kubectl.
// Formato fijo (los scripts dependen de el): una constante por linea, entre comillas simples.

/** Banner en la parte superior de la tienda ('' = sin banner). */
export const ANUNCIO = 'Hola salón por favor registrense y hagan un pedido';

/** Version visible en el pie de pagina (MAYOR.MENOR.PARCHE). */
export const VERSION_TIENDA = '1.0.13';
