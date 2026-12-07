# -*- coding: utf-8 -*-
"""Un color por tipo de archivo en la lista de la mesa virtual.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_mesa_color.py
    python3 /tmp/parche_sgd_mesa_color.py /opt/sgd --dry-run
    sudo python3 /tmp/parche_sgd_mesa_color.py /opt/sgd
    cd /opt/sgd && sudo docker compose build frontend && sudo docker compose up -d --force-recreate frontend

Va DESPUES de parche_sgd_mesa_archivos.py: toca solo el componente que
pinta la lista.

QUE CAMBIA
----------
Cada archivo lleva su icono en un cuadro tenido segun lo que es: PDF en
rojo, fotos en azul, hojas de calculo en verde, documentos de Word en
azul oscuro. Y debajo del nombre dice que es y cuanto pesa.

No es decoracion. En una lista gris de cuatro lineas todos los archivos
parecen el mismo, y el fallo que se cuela es subir la hoja de calculo
creyendo que es el informe. El color y la palabra «Hoja de cálculo»
debajo del nombre lo cantan antes de pulsar Enviar.

El archivo que no cumple -un principal que no sea PDF- sale con el borde
rojo, en vez de una linea de texto que se pierde entre las demas.

DEJA COPIA con sufijo .bak_color.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys

RELATIVA = 'frontend/src/pages/MesaVirtual.jsx'

IMPORT_VIEJO = (
    "  IconAlertTriangle, IconArrowLeft, IconArrowRight, IconCircleCheck, IconClock, "
    "IconExternalLink, IconEye, IconFile, IconFileDownload, IconPhoto, "
    "IconRosetteDiscountCheck, IconSearch, IconSend, IconX,"
)
IMPORT_NUEVO = (
    "  IconAlertTriangle, IconArrowLeft, IconArrowRight, IconCircleCheck, IconClock, "
    "IconExternalLink, IconEye, IconFile, IconFileDownload, IconFileSpreadsheet, "
    "IconFileTypeDoc, IconFileTypePdf, IconPhoto, IconRosetteDiscountCheck, "
    "IconSearch, IconSend, IconX,"
)

MARCA_INI = '/* La lista de lo que se va a enviar.'
MARCA_FIN = 'export default function MesaVirtual'

NUEVO_BLOQUE = u'''/* UN COLOR POR TIPO DE ARCHIVO.
 *
 * En una lista gris todos los archivos parecen el mismo, y el fallo que
 * se cuela es subir la hoja de calculos creyendo que es el informe. El
 * cuadro teñido y la palabra debajo del nombre lo cantan antes de pulsar
 * Enviar, que es cuando todavía se puede arreglar.
 */
function pinta(file) {
  const n = file.name.toLowerCase()
  if (esImagen(file)) return { Icono: IconPhoto, color: 'azure', que: 'Imagen' }
  if (esPdf(file)) return { Icono: IconFileTypePdf, color: 'red', que: 'PDF' }
  if (/\\.(xlsx?|csv)$/.test(n)) return { Icono: IconFileSpreadsheet, color: 'green', que: 'Hoja de cálculo' }
  if (/\\.docx?$/.test(n)) return { Icono: IconFileTypeDoc, color: 'blue', que: 'Documento Word' }
  return { Icono: IconFile, color: 'secondary', que: 'Archivo' }
}

/* La lista de lo que se va a enviar. Sin `onQuitar` es de solo mirar, que
 * es como se usa en el paso de confirmar. */
function Archivos({ items, onVer, onQuitar, aviso }) {
  if (!items.length) return null
  return (
    <div className="d-flex flex-column gap-2 mt-2">
      {items.map((file, i) => {
        const { Icono, color, que } = pinta(file)
        const malo = aviso ? aviso(file) : null
        return (
          <div key={`${file.name}-${file.size}-${i}`} className={`card card-sm ${malo ? 'border-danger' : ''}`}>
            <div className="card-body p-2 d-flex align-items-center gap-2">
              <span className={`avatar avatar-sm bg-${color}-lt text-${color}`}><Icono className="icon" /></span>
              <div className="flex-fill text-truncate">
                <div className="text-truncate">{file.name}</div>
                <div className="small text-secondary">
                  {que} · {tamano(file.size)}
                  {malo && <span className="text-danger"> — {malo}</span>}
                </div>
              </div>
              <button type="button" className="btn btn-sm btn-outline-primary" onClick={() => onVer(file)}>
                <IconEye className="icon" />Ver
              </button>
              {onQuitar && (
                <button type="button" className="btn btn-sm btn-icon btn-ghost-danger" title="Quitar" onClick={() => onQuitar(i)}>
                  <IconX className="icon" />
                </button>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del SGD (la que tiene backend/ y frontend/)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    ruta = os.path.join(args.raiz.rstrip('/') or '.', RELATIVA)
    if not os.path.exists(ruta):
        print('no encuentro %s' % ruta, file=sys.stderr)
        return 2

    with io.open(ruta, encoding='utf-8') as fh:
        s = fh.read()

    if 'function pinta(' in s:
        print('Ya esta aplicado: %s' % ruta)
        return 0

    if 'function Archivos(' not in s:
        print('NO SE TOCA NADA. Falta el componente Archivos: aplica antes '
              'parche_sgd_mesa_archivos.py', file=sys.stderr)
        return 1

    if IMPORT_VIEJO not in s:
        print('NO SE TOCA NADA. La linea de imports de iconos no es la que '
              'esperaba.', file=sys.stderr)
        return 1

    i = s.find(MARCA_INI)
    j = s.find(MARCA_FIN)
    if i < 0 or j < 0 or j < i:
        print('NO SE TOCA NADA. No consigo delimitar el componente Archivos.',
              file=sys.stderr)
        return 1

    nuevo = s[:i] + NUEVO_BLOQUE + s[j:]
    nuevo = nuevo.replace(IMPORT_VIEJO, IMPORT_NUEVO, 1)

    print('%s' % ruta)
    print('  %d lineas -> %d' % (s.count('\n') + 1, nuevo.count('\n') + 1))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(ruta, ruta + '.bak_color')
    with io.open(ruta, 'w', encoding='utf-8') as fh:
        fh.write(nuevo)
    print('')
    print('escrito. copia en %s.bak_color' % ruta)
    print('')
    print('Ahora:')
    print('')
    print('    cd /opt/sgd')
    print('    sudo docker compose build frontend')
    print('    sudo docker compose up -d --force-recreate frontend')
    return 0


if __name__ == '__main__':
    sys.exit(main())
