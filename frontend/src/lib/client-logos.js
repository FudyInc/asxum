/* Logo de cada negocio, por id de cliente. Para sumar uno: imagen cuadrada (128 px o
   más) en public/clientes/ y una línea aquí. Sin logo no se muestra nada.
   El repositorio es público: solo logos de negocios que se puedan nombrar. */
const LOGOS = {
  importus: '/clientes/importus.png',
  losetaschile: '/clientes/losetaschile.png',
  zeroai: '/asxum/icon-192.png',
}

export function clientLogo(id) {
  return Object.hasOwn(LOGOS, id) ? LOGOS[id] : null
}
