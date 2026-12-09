#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""El trabajador registra su propia foto de referencia desde la app.

QUE CAMBIA, DICHO UNA VEZ Y SIN ADORNOS
    Con la foto cargada por administracion, la verificacion facial responde
    «esta marca es de Juan», porque un humano confirmo que esa cara es la de
    Juan. Con la foto registrada por la propia persona, responde «esta marca
    es del mismo que registro la cara la primera vez».

    La diferencia importa el dia que alguien deje a otro hacer ese primer
    registro: a partir de ahi el otro puede marcar por el para siempre, y el
    sistema lo dara por bueno cada vez.

    Es una decision tomada a conciencia por quien administra el sistema. Lo
    que queda escrito aqui es que se tomo, no que sea gratis.

LO QUE SE HACE PARA QUE NO SEA PEOR DE LO NECESARIO
    1. La foto pasa por `registrar_referencia`, igual que la del panel: si no
       detecta un rostro, no guarda nada.
    2. SOLO SE PERMITE UNA VEZ. Si ya hay referencia, este endpoint la
       rechaza. Cambiarla es cosa de administracion, desde la pantalla de
       personal. Si no, cualquiera podria re-registrar otra cara el dia que
       le conviniera, y entonces ni siquiera garantizaria «el mismo de
       siempre».
    3. Queda en el log con la hora, para que se pueda auditar despues.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


VISTA = '''

@api_view(['POST'])
def mi_rostro(request):
    """Registrar MI foto de referencia. Una sola vez.

    La segunda vez la rechaza: cambiar una referencia ya puesta es cosa de
    administracion. Sin ese limite, cualquiera podria re-registrar otra cara
    el dia que le conviniera, y entonces esto no garantizaria ni siquiera
    que sea «el mismo de siempre».
    """
    if not _puede(request.user):
        return Response({'ok': False, 'mensaje': 'Sin permiso.'},
                        status=status.HTTP_403_FORBIDDEN)
    u, error = _trabajador(request)
    if error:
        return error

    if u.foto_referencia:
        return Response(
            {'ok': False, 'codigo': 'YA_TIENE',
             'mensaje': 'Tu rostro ya esta registrado. Para cambiarlo, habla '
                        'con administracion de la JURP.'},
            status=status.HTTP_409_CONFLICT)

    archivo = request.FILES.get('foto')
    if archivo is None:
        return Response({'ok': False, 'mensaje': 'No llego ninguna foto.'},
                        status=status.HTTP_400_BAD_REQUEST)
    if archivo.size > 8 * 1024 * 1024:
        return Response({'ok': False, 'mensaje': 'La foto pesa demasiado.'},
                        status=status.HTTP_400_BAD_REQUEST)

    from core.services import registrar_referencia
    ok, mensaje = registrar_referencia(u, archivo)

    # Queda escrito que esta referencia la puso la propia persona y no
    # administracion. Es la diferencia entre «sabemos que es Juan» y «sabemos
    # que es el mismo de siempre», y si algun dia se discute una marca, esta
    # linea es lo que lo distingue.
    log.info('rostro AUTOREGISTRADO por el propio trabajador %s: %s (%s)',
             u.username, 'aceptado' if ok else 'rechazado', mensaje)

    return Response({'ok': bool(ok), 'mensaje': mensaje},
                    status=status.HTTP_200_OK if ok
                    else status.HTTP_400_BAD_REQUEST)
'''

ANCLA = ("    path('admin/marcar/historial/', admin_marcar.marcaciones,\n"
         "         name='admin_marcar_historial'),")
NUEVAS = ANCLA + """
    path('admin/marcar/rostro/', admin_marcar.mi_rostro, name='admin_marcar_rostro'),"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = os.path.expanduser(args.raiz.rstrip('/') or '.')
    vista = os.path.join(raiz, 'api/admin_marcar.py')
    urls = os.path.join(raiz, 'api/urls.py')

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
        print('OK  la vista ya esta en api/admin_marcar.py')
    elif 'def _trabajador(request)' not in v or 'def _puede(' not in v:
        print('NO SE TOCA NADA. api/admin_marcar.py no es el que esperaba.',
              file=sys.stderr)
        return 1
    else:
        plan.append(('editar', vista, v.rstrip('\n') + '\n' + VISTA))

    if 'admin_marcar_rostro' in s:
        print('OK  la ruta ya esta en api/urls.py')
    elif s.count(ANCLA) != 1:
        print('NO SE TOCA NADA. Esperaba encontrar una vez la ruta de historial '
              'y la encontre %d.' % s.count(ANCLA), file=sys.stderr)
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
