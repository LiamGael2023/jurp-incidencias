# -*- coding: utf-8 -*-
"""La bandeja usa el Dropdown de React en vez del de Bootstrap.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_menu_bandeja.py
    python3 /tmp/parche_sgd_menu_bandeja.py /opt/sgd --dry-run
    sudo python3 /tmp/parche_sgd_menu_bandeja.py /opt/sgd
    cd /opt/sgd && sudo docker compose build frontend && sudo docker compose up -d --force-recreate frontend

Va DESPUES de parche_sgd_menu_recortado.py, que es el que arregla el
componente compartido.

POR QUE HACIA FALTA ESTE SEGUNDO PARCHE
---------------------------------------
El SGD tenia dos maneras de hacer un menu: el componente `Dropdown` de
`components/ui.jsx`, y menus escritos a mano con `data-bs-toggle` que
mueve Bootstrap. La bandeja usaba el segundo, asi que arreglar el
componente no le hizo nada.

Dos maneras de hacer lo mismo significa que cada arreglo hay que hacerlo
dos veces, y que la segunda se olvida. Esto deja una sola: el menu de la
bandeja pasa por el componente, que se pinta fuera de la tabla y ya no
lo recorta el overflow.

Las opciones del menu no se tocan -las mismas seis, con sus condiciones-:
solo cambia quien las envuelve.

DEJA COPIA con sufijo .bak_menu2.
"""
from __future__ import print_function

import argparse
import io
import os
import re
import shutil
import sys

RELATIVA = 'frontend/src/pages/Bandeja.jsx'

VIEJO = '                            <div className="dropdown d-inline-block">\n                              <button className="btn btn-sm btn-icon" data-bs-toggle="dropdown"><IconDots className="icon" /></button>\n                              <div className="dropdown-menu dropdown-menu-end">\n                                {m.estado === \'RECIBIDO\' && <a className="dropdown-item" role="button" onClick={() => nav(`/emitir?movimiento=${m.id}`)}>\n                                  <IconPencilPlus className="icon dropdown-item-icon" />Responder con documento</a>}\n                                <a className="dropdown-item" role="button" onClick={() => setAccion({ mov: m, tipo: \'derivar\' })}><IconSend className="icon dropdown-item-icon" />Derivar</a>\n                                {jefeDe(user, m.oficina_destino?.id ?? m.oficina_destino) && <a className="dropdown-item" role="button" onClick={() => setAccion({ mov: m, tipo: \'reasignar\' })}><IconUserShare className="icon dropdown-item-icon" />Reasignar</a>}\n                                <a className="dropdown-item" role="button" onClick={() => setAccion({ mov: m, tipo: \'atender\' })}><IconCheck className="icon dropdown-item-icon" />Atendido</a>\n                                <a className="dropdown-item" role="button" onClick={() => setAccion({ mov: m, tipo: \'archivar\' })}><IconArchive className="icon dropdown-item-icon" />Archivar</a>\n                                <div className="dropdown-divider" />\n                                <a className="dropdown-item text-danger" role="button" onClick={() => setAccion({ mov: m, tipo: \'devolver\' })}><IconArrowBackUp className="icon dropdown-item-icon" />Devolver</a>\n                              </div>\n                            </div>\n'

NUEVO = '                            <Dropdown className="d-inline-block" boton={({ alternar }) => (\n                              <button type="button" className="btn btn-sm btn-icon" onClick={alternar}><IconDots className="icon" /></button>\n                            )}>\n                            {m.estado === \'RECIBIDO\' && <a className="dropdown-item" role="button" onClick={() => nav(`/emitir?movimiento=${m.id}`)}>\n                              <IconPencilPlus className="icon dropdown-item-icon" />Responder con documento</a>}\n                            <a className="dropdown-item" role="button" onClick={() => setAccion({ mov: m, tipo: \'derivar\' })}><IconSend className="icon dropdown-item-icon" />Derivar</a>\n                            {jefeDe(user, m.oficina_destino?.id ?? m.oficina_destino) && <a className="dropdown-item" role="button" onClick={() => setAccion({ mov: m, tipo: \'reasignar\' })}><IconUserShare className="icon dropdown-item-icon" />Reasignar</a>}\n                            <a className="dropdown-item" role="button" onClick={() => setAccion({ mov: m, tipo: \'atender\' })}><IconCheck className="icon dropdown-item-icon" />Atendido</a>\n                            <a className="dropdown-item" role="button" onClick={() => setAccion({ mov: m, tipo: \'archivar\' })}><IconArchive className="icon dropdown-item-icon" />Archivar</a>\n                            <div className="dropdown-divider" />\n                            <a className="dropdown-item text-danger" role="button" onClick={() => setAccion({ mov: m, tipo: \'devolver\' })}><IconArrowBackUp className="icon dropdown-item-icon" />Devolver</a>\n                            </Dropdown>\n'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del SGD')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = args.raiz.rstrip('/') or '.'
    ruta = os.path.join(raiz, RELATIVA)
    if not os.path.exists(ruta):
        print('no encuentro %s' % ruta, file=sys.stderr)
        return 2

    ui = os.path.join(raiz, 'frontend/src/components/ui.jsx')
    with io.open(ui, encoding='utf-8') as f:
        if 'createPortal' not in f.read():
            print('NO SE TOCA NADA. Aplica antes parche_sgd_menu_recortado.py: '
                  'sin el, el componente compartido tambien se recorta.',
                  file=sys.stderr)
            return 1

    with io.open(ruta, encoding='utf-8') as f:
        s = f.read()

    if '<Dropdown' in s:
        print('Ya esta aplicado: %s' % ruta)
        return 0
    if s.count(VIEJO) != 1:
        print('NO SE TOCA NADA. Esperaba el menu de Bootstrap una vez en %s y '
              'aparece %d veces.' % (RELATIVA, s.count(VIEJO)), file=sys.stderr)
        return 1

    nuevo = s.replace(VIEJO, NUEVO, 1)

    # El import: meter Dropdown entre lo que ya trae de components/ui.
    m = re.search(r"import\s*\{([^}]*)\}\s*from\s*'\.\./components/ui'", nuevo)
    if m:
        dentro = [x.strip() for x in m.group(1).split(',') if x.strip()]
        if 'Dropdown' not in dentro:
            dentro = sorted(set(dentro + ['Dropdown']))
            nuevo = nuevo.replace(m.group(0),
                                  "import { %s } from '../components/ui'" % ', '.join(dentro), 1)
    else:
        lineas = nuevo.split('\n')
        ultimo = max(i for i, l in enumerate(lineas) if l.startswith('import '))
        lineas.insert(ultimo + 1, "import { Dropdown } from '../components/ui'")
        nuevo = '\n'.join(lineas)

    print('%s' % ruta)
    print('  %d lineas -> %d' % (s.count('\n') + 1, nuevo.count('\n') + 1))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(ruta, ruta + '.bak_menu2')
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(nuevo)
    print('')
    print('escrito. copia en %s.bak_menu2' % ruta)
    print('')
    print('Ahora:')
    print('')
    print('    cd /opt/sgd')
    print('    sudo docker compose build frontend')
    print('    sudo docker compose up -d --force-recreate frontend')
    return 0


if __name__ == '__main__':
    sys.exit(main())
