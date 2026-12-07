# -*- coding: utf-8 -*-
"""Los menus de tres puntos dejan de quedarse cortados dentro de las tablas.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_menu_recortado.py
    python3 /tmp/parche_sgd_menu_recortado.py /opt/sgd --dry-run
    sudo python3 /tmp/parche_sgd_menu_recortado.py /opt/sgd
    cd /opt/sgd && sudo docker compose build frontend && sudo docker compose up -d --force-recreate frontend

EL FALLO
--------
`.table-responsive` lleva `overflow: auto` para que las tablas se puedan
desplazar de lado en pantallas estrechas. Ese overflow recorta todo lo
que se salga del recuadro, y el menu de una fila se despliega hacia
abajo: si la tabla tiene una sola fila, el menu no tiene donde caer y se
ve media linea.

No es cosa de la bandeja: le pasa a cualquier pantalla que ponga un
Dropdown dentro de una tabla. Por eso se arregla en el componente.

QUE NO SERVIA
-------------
Quitar el overflow de .table-responsive arregla el menu y rompe el
desplazamiento horizontal en movil, que es justo para lo que esta.

LA SOLUCION
-----------
El menu se pinta en <body> con createPortal y se coloca en position
fixed, midiendo donde esta el boton. Asi no lo recorta ningun
contenedor, porque ya no esta dentro de ninguno.

Ademas:
  - si abajo no cabe y arriba si, se abre hacia arriba;
  - si no cabe entero, se queda con la altura que hay y se desplaza, en
    vez de salirse de la pantalla;
  - sigue al boton si la pagina o la tabla se desplazan;
  - el clic fuera tiene que mirar tambien dentro del menu, que ya no es
    hijo del Dropdown en el DOM.

DEJA COPIA con sufijo .bak_menu.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys

RELATIVA = 'frontend/src/components/ui.jsx'

IMPORT_VIEJO = "import { useEffect, useRef, useState } from 'react'"
IMPORT_NUEVO = ("import { useEffect, useRef, useState } from 'react'\n"
                "import { createPortal } from 'react-dom'")

VIEJO = '''/** Dropdown de Tabler controlado por React (posicionamiento con data-bs-popper). */
export function Dropdown({ boton, children, className = '', menuClass = '', alinear = 'end', comoNavItem = false }) {
  const [abierto, setAbierto] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    if (!abierto) return
    const fuera = (e) => ref.current && !ref.current.contains(e.target) && setAbierto(false)
    const esc = (e) => e.key === 'Escape' && setAbierto(false)
    document.addEventListener('mousedown', fuera)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', esc) }
  }, [abierto])
  return (
    <div className={`${comoNavItem ? 'nav-item ' : ''}dropdown ${className}`} ref={ref}>
      {boton({ abierto, alternar: () => setAbierto(!abierto) })}
      {abierto && (
        <div className={`dropdown-menu show ${alinear === 'end' ? 'dropdown-menu-end' : ''} dropdown-menu-arrow ${menuClass}`} data-bs-popper="static"
          onClick={(e) => e.target.closest('.dropdown-item, [data-cerrar]') && setAbierto(false)}>
          {typeof children === 'function' ? children({ cerrar: () => setAbierto(false) }) : children}
        </div>
      )}
    </div>
  )
}'''

NUEVO = u'''/* DROPDOWN QUE NO SE QUEDA CORTADO DENTRO DE UNA TABLA.
 *
 * `.table-responsive` lleva `overflow: auto` para poder desplazar la tabla
 * de lado en pantallas estrechas, y ese overflow recorta todo lo que se
 * salga del recuadro. Un menú que se despliega hacia abajo, en una tabla
 * de una sola fila, no tiene dónde caer: se ve media línea y no hay forma
 * de pulsar nada.
 *
 * Quitar el overflow arreglaría el menú y rompería el desplazamiento
 * horizontal, que es para lo que está. Así que el menú se pinta en <body>
 * con createPortal y se coloca en `position: fixed` midiendo dónde está su
 * botón: ya no está dentro de ningún contenedor, así que no hay nada que
 * lo recorte.
 *
 * Lo que eso obliga a resolver a mano, y que un dropdown normal te da
 * gratis: abrir hacia arriba cuando abajo no cabe, limitar la altura en
 * vez de salirse de la pantalla, seguir al botón si algo se desplaza, y
 * mirar también dentro del menú al detectar el clic fuera, porque en el
 * DOM ya no es hijo del Dropdown.
 */
const MARGEN = 4
const ALTO_MINIMO = 140

export function Dropdown({ boton, children, className = '', menuClass = '', alinear = 'end', comoNavItem = false }) {
  const [abierto, setAbierto] = useState(false)
  const [caja, setCaja] = useState(null)
  const ref = useRef(null)
  const menuRef = useRef(null)

  useEffect(() => {
    if (!abierto) { setCaja(null); return undefined }

    const colocar = () => {
      const b = ref.current && ref.current.getBoundingClientRect()
      if (!b) return
      const hueco = { abajo: window.innerHeight - b.bottom, arriba: b.top }
      const haciaArriba = hueco.abajo < 200 && hueco.arriba > hueco.abajo
      setCaja({
        top: haciaArriba ? null : b.bottom + MARGEN,
        bottom: haciaArriba ? window.innerHeight - b.top + MARGEN : null,
        izq: b.left,
        der: window.innerWidth - b.right,
        alto: Math.max(ALTO_MINIMO, (haciaArriba ? hueco.arriba : hueco.abajo) - 2 * MARGEN - 8),
      })
    }
    colocar()

    const fuera = (e) => {
      if (ref.current && ref.current.contains(e.target)) return
      if (menuRef.current && menuRef.current.contains(e.target)) return
      setAbierto(false)
    }
    const esc = (e) => { if (e.key === 'Escape') setAbierto(false) }
    document.addEventListener('mousedown', fuera)
    document.addEventListener('keydown', esc)
    window.addEventListener('resize', colocar)
    // En captura: así se entera también de los desplazamientos de la tabla,
    // que no llegan hasta window.
    window.addEventListener('scroll', colocar, true)
    return () => {
      document.removeEventListener('mousedown', fuera)
      document.removeEventListener('keydown', esc)
      window.removeEventListener('resize', colocar)
      window.removeEventListener('scroll', colocar, true)
    }
  }, [abierto])

  const menu = abierto && caja && createPortal(
    <div ref={menuRef}
      className={`dropdown-menu show ${alinear === 'end' ? 'dropdown-menu-end' : ''} ${menuClass}`}
      style={{
        position: 'fixed',
        // Los cuatro lados van siempre puestos: si se deja uno sin valor,
        // manda la hoja de estilos de Tabler y el menú se estira.
        top: caja.top === null ? 'auto' : caja.top,
        bottom: caja.bottom === null ? 'auto' : caja.bottom,
        left: alinear === 'end' ? 'auto' : caja.izq,
        right: alinear === 'end' ? caja.der : 'auto',
        maxHeight: caja.alto,
        overflowY: 'auto',
        margin: 0,
        zIndex: 1055,
      }}
      onClick={(e) => { if (e.target.closest('.dropdown-item, [data-cerrar]')) setAbierto(false) }}>
      {typeof children === 'function' ? children({ cerrar: () => setAbierto(false) }) : children}
    </div>,
    document.body,
  )

  return (
    <div className={`${comoNavItem ? 'nav-item ' : ''}dropdown ${className}`} ref={ref}>
      {boton({ abierto, alternar: () => setAbierto(!abierto) })}
      {menu}
    </div>
  )
}'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del SGD')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    ruta = os.path.join(args.raiz.rstrip('/') or '.', RELATIVA)
    if not os.path.exists(ruta):
        print('no encuentro %s' % ruta, file=sys.stderr)
        return 2

    with io.open(ruta, encoding='utf-8') as f:
        s = f.read()

    if 'createPortal' in s:
        print('Ya esta aplicado: %s' % ruta)
        return 0
    if VIEJO not in s:
        print('NO SE TOCA NADA. El componente Dropdown de %s no es el que '
              'esperaba.' % RELATIVA, file=sys.stderr)
        return 1
    if IMPORT_VIEJO not in s:
        print('NO SE TOCA NADA. La primera linea de imports no es la que '
              'esperaba.', file=sys.stderr)
        return 1

    nuevo = s.replace(VIEJO, NUEVO, 1).replace(IMPORT_VIEJO, IMPORT_NUEVO, 1)
    print('%s' % ruta)
    print('  %d lineas -> %d' % (s.count('\n') + 1, nuevo.count('\n') + 1))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(ruta, ruta + '.bak_menu')
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(nuevo)
    print('')
    print('escrito. copia en %s.bak_menu' % ruta)
    print('')
    print('Ahora:')
    print('')
    print('    cd /opt/sgd')
    print('    sudo docker compose build frontend')
    print('    sudo docker compose up -d --force-recreate frontend')
    return 0


if __name__ == '__main__':
    sys.exit(main())
