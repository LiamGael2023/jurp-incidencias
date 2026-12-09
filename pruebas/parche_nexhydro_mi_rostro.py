#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""«Mi rostro»: registrar la propia foto de referencia desde PLUVIRA.

LA REGLA DE SIEMPRE, Y AQUI MAS QUE NUNCA
    El trabajador sale de la sesion y NO de la peticion. Si se aceptara de
    fuera, cualquiera podria registrar SU cara como referencia de otro, y
    entonces marcaria por esa persona con verificacion facial en verde para
    siempre. Es el peor de los agujeros posibles en este sistema, porque
    seria permanente y con apariencia de control.

    Esa linea -`campos = {'trabajador': _yo(request)}`- es lo unico que lo
    impide.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


VISTAS = u'''

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mi_rostro(request):
    """Registrar MI foto de referencia.

    El trabajador sale de la sesion, nunca de la peticion. Si se aceptara de
    fuera, cualquiera podria registrar su cara como referencia de otro y
    marcar por el para siempre con la verificacion en verde.
    """
    f = request.FILES.get('foto')
    if f is None:
        return Response({'ok': False, 'detail': 'No llego ninguna foto.'},
                        status=400)
    return _mio(request, 'POST', '/admin/marcar/rostro/',
                campos={'trabajador': _yo(request)},
                archivos={'foto': (f.name, f, getattr(f, 'content_type', None))})
'''

ANCLA = """    url(r'^v1/mobile/asistencia/mi/marcar/$',
        asis.mi_marcar, name='asistencia_mi_marcar'),"""

NUEVAS = ANCLA + """
    url(r'^v1/mobile/asistencia/mi/rostro/$',
        asis.mi_rostro, name='asistencia_mi_rostro'),"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del proyecto NEXHYDRO (la que tiene src/)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = args.raiz.rstrip('/') or '.'
    vista = os.path.join(raiz, 'src/apps/core/asistencia_remota.py')
    urls = os.path.join(raiz, 'src/apps/api/urls.py')

    for r in (vista, urls):
        if not os.path.exists(r):
            print('no encuentro %s' % r, file=sys.stderr)
            return 2

    with io.open(vista, encoding='utf-8') as f:
        v = f.read()
    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    plan = []

    if 'def mi_rostro(request)' in v:
        print('OK  la vista ya esta en asistencia_remota.py')
    elif 'def mi_marcar(request)' not in v or 'def _mio(' not in v:
        print('NO SE TOCA NADA. asistencia_remota.py no es el que esperaba: '
              'aplica antes parche_nexhydro_mi_asistencia.py', file=sys.stderr)
        return 1
    else:
        plan.append(('editar', vista, v.rstrip('\n') + '\n' + VISTAS))

    if 'asistencia_mi_rostro' in s:
        print('OK  la ruta ya esta en api/urls.py')
    elif s.count(ANCLA) != 1:
        print('NO SE TOCA NADA. Esperaba encontrar una vez la ruta de marcar y '
              'la encontre %d.' % s.count(ANCLA), file=sys.stderr)
        return 1
    else:
        plan.append(('editar', urls, s.replace(ANCLA, NUEVAS, 1)))

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

    for _a, ruta, contenido in plan:
        try:
            compile(contenido, ruta, 'exec')
        except SyntaxError as e:
            print('NO SE TOCA NADA. %s no seria Python valido: linea %s, %s'
                  % (ruta, e.lineno, e.msg), file=sys.stderr)
            return 1

    print('')
    for accion, ruta, _c in plan:
        print('%-7s %s' % (accion, ruta))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    print('')
    for accion, ruta, contenido in plan:
        shutil.copy2(ruta, ruta + '.bak_mirostro')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)
    return 0


if __name__ == '__main__':
    sys.exit(main())
