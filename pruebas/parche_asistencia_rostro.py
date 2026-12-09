#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cargar la foto de referencia de un trabajador desde NEXHYDRO.

POR QUE HACE FALTA
    Sin foto de referencia, el servidor no puede comparar el rostro de una
    marcacion con nadie. La marca entra -«sin referencia» no bloquea nunca, a
    proposito: no es culpa del trabajador que RR. HH. no se la haya cargado-
    pero queda observada, y lo unico que garantiza que esa marca es suya es
    su sesion. El reto de giro demuestra que hay alguien vivo delante de la
    camara, no que sea quien dice ser.

    Hasta ahora la foto solo se podia cargar desde el panel de asistencia.
    Esto la pone donde esta el resto de la ficha.

LO QUE NO SE DECIDE AQUI
    Si la foto sirve. Eso lo dice `registrar_referencia`, que es la misma
    funcion que usa el panel: extrae el descriptor facial y, SI NO DETECTA UN
    ROSTRO, NO CAMBIA NADA y devuelve el motivo. Este endpoint solo pasa el
    archivo y devuelve esa respuesta tal cual.

    Importa que sea asi: una foto sin cara detectable guardada como
    referencia dejaria a esa persona sin poder verificarse nunca, y el fallo
    aparecería mucho despues, en la primera marca que alguien discuta.

DOS CAMINOS, PORQUE SON DOS SITUACIONES
    `rostro`            una foto que subes tu (carnet, una que le tomes)
    `rostro_de_marca`   la selfie de una marcacion suya que ya existe

    El segundo es el que usa el panel y suele ser mejor: esa foto se tomo con
    la camara del telefono, con la luz de campo y el angulo reales con los
    que se va a comparar despues. Una foto de estudio puede verificar peor
    que una selfie a contraluz, porque lo que compara el modelo no es «quien
    es mas guapo» sino que se parezcan entre si.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


ROSTRO_PY = '''"""Foto de referencia de un trabajador, cargada desde NEXHYDRO.

No decide si la foto vale: eso lo dice `registrar_referencia`, la misma
funcion que usa el panel de asistencia. Si no detecta un rostro no cambia
nada y devuelve el motivo, y aqui se pasa tal cual.
"""
import logging

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.models import Marcacion, Usuario
from core.services import registrar_referencia

from .admin_personas import _base_personas, _dict_persona, _intocable, _puede, _quien

log = logging.getLogger(__name__)

# Una foto de referencia es un retrato, no un documento escaneado.
MAX_BYTES = 8 * 1024 * 1024


def _no(mensaje, codigo=status.HTTP_400_BAD_REQUEST):
    return Response({'ok': False, 'mensaje': mensaje}, status=codigo)


def _respuesta(u, ok, mensaje):
    """Misma forma gane o pierda: la ficha al dia y el motivo."""
    u.refresh_from_db()
    return Response({'ok': bool(ok), 'mensaje': mensaje,
                     'trabajador': _dict_persona(u)},
                    status=status.HTTP_200_OK if ok
                    else status.HTTP_400_BAD_REQUEST)


@api_view(['POST', 'DELETE'])
def rostro(request, pk):
    """Fija (o borra) la foto de referencia a partir de un archivo subido."""
    if not _puede(request.user):
        return _no('Sin permiso.', status.HTTP_403_FORBIDDEN)
    u = get_object_or_404(_base_personas(request), pk=pk)
    if _intocable(u):
        return _no('A %s no se le puede tocar desde aqui: es '
                   'superadministrador.' % u.username, status.HTTP_403_FORBIDDEN)

    if request.method == 'DELETE':
        u.foto_referencia = None
        u.rostro_embedding = None
        u.rostro_actualizado = None
        u.save(update_fields=['foto_referencia', 'rostro_embedding',
                              'rostro_actualizado'])
        log.info('referencia de rostro borrada: %s por %s',
                 u.username, _quien(request))
        return _respuesta(u, True, 'Se quito la foto de referencia. Sus marcas '
                                   'volveran a quedar observadas.')

    archivo = request.FILES.get('foto')
    if archivo is None:
        return _no('No llego ninguna foto.')
    if archivo.size > MAX_BYTES:
        return _no('La foto pesa %.1f MB y el maximo son %d MB.'
                   % (archivo.size / 1048576.0, MAX_BYTES // 1048576))

    ok, mensaje = registrar_referencia(u, archivo)
    log.info('referencia de rostro %s para %s por %s: %s',
             'fijada' if ok else 'rechazada', u.username, _quien(request), mensaje)
    return _respuesta(u, ok, mensaje)


@api_view(['POST'])
def rostro_de_marca(request, pk):
    """Asciende la selfie de una marcacion suya a foto de referencia.

    Es lo que hace el panel, y suele dar mejor resultado que una foto de
    estudio: se tomo con la camara del telefono, con la luz y el angulo
    reales con los que se va a comparar despues.

    La marcacion tiene que ser DE ESA PERSONA y de su empresa. Un id que
    viene de fuera no prueba ninguna de las dos cosas.
    """
    if not _puede(request.user):
        return _no('Sin permiso.', status.HTTP_403_FORBIDDEN)
    u = get_object_or_404(_base_personas(request), pk=pk)
    if _intocable(u):
        return _no('A %s no se le puede tocar desde aqui: es '
                   'superadministrador.' % u.username, status.HTTP_403_FORBIDDEN)

    try:
        marca_id = int(request.data.get('marcacion'))
    except (TypeError, ValueError):
        return _no('Falta indicar la marcacion.')

    m = (Marcacion.objects
         .filter(pk=marca_id, trabajador=u, empresa_id=request.user.empresa_id)
         .first())
    if m is None:
        return _no('Esa marcacion no es de esta persona.',
                   status.HTTP_404_NOT_FOUND)
    if not m.foto:
        return _no('Esa marcacion no tiene foto.')

    ok, mensaje = registrar_referencia(u, m.foto)
    log.info('referencia de rostro desde marcacion %s %s para %s por %s: %s',
             m.pk, 'fijada' if ok else 'rechazada', u.username,
             _quien(request), mensaje)
    return _respuesta(u, ok, mensaje)


@api_view(['GET'])
def fotos_de_marcas(request, pk):
    """Las ultimas marcaciones suyas que tienen selfie, para poder elegir una."""
    if not _puede(request.user):
        return _no('Sin permiso.', status.HTTP_403_FORBIDDEN)
    u = get_object_or_404(_base_personas(request), pk=pk)
    qs = (Marcacion.objects
          .filter(trabajador=u, empresa_id=request.user.empresa_id)
          .exclude(foto='')
          .exclude(foto=None)
          .order_by('-fecha_hora')[:12])
    return Response({'marcaciones': [{
        'id': m.pk,
        'fecha_hora': m.fecha_hora.isoformat(),
        'tipo': m.tipo,
        'estado': m.estado,
        'url': request.build_absolute_uri(m.foto.url) if m.foto else None,
    } for m in qs]})
'''

IMPORT_VIEJO = ("from . import (admin_marcar, admin_personas, admin_zonas, area,\n"
                "               comunicados, legajo, onboarding, quiosco, views)")
IMPORT_NUEVO = ("from . import (admin_marcar, admin_personas, admin_rostro, admin_zonas,\n"
                "               area, comunicados, legajo, onboarding, quiosco, views)")

ANCLA = ("    path('admin/personas/<int:pk>/clave/', admin_personas.clave, "
         "name='admin_persona_clave'),")
NUEVAS = ANCLA + """
    path('admin/personas/<int:pk>/rostro/', admin_rostro.rostro,
         name='admin_persona_rostro'),
    path('admin/personas/<int:pk>/rostro/de-marca/', admin_rostro.rostro_de_marca,
         name='admin_persona_rostro_marca'),
    path('admin/personas/<int:pk>/rostro/marcas/', admin_rostro.fotos_de_marcas,
         name='admin_persona_rostro_marcas'),"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = os.path.expanduser(args.raiz.rstrip('/') or '.')
    nuevo_py = os.path.join(raiz, 'api/admin_rostro.py')
    urls = os.path.join(raiz, 'api/urls.py')
    personas = os.path.join(raiz, 'api/admin_personas.py')

    for r in (urls, personas):
        if not os.path.exists(r):
            print('no encuentro %s' % r, file=sys.stderr)
            return 2

    with io.open(personas, encoding='utf-8') as f:
        pers = f.read()
    # Este modulo reusa cuatro cosas de admin_personas. Si no estan, no es el
    # fichero que espero y mejor no escribir nada.
    faltan = [n for n in ('_base_personas', '_dict_persona', '_intocable',
                          '_puede', '_quien') if 'def %s(' % n not in pers]
    if faltan:
        print('NO SE TOCA NADA. A api/admin_personas.py le faltan: %s'
              % ', '.join(faltan), file=sys.stderr)
        print('  (aplica antes parche_asistencia_personas_visibles.py)',
              file=sys.stderr)
        return 1

    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    plan = []
    if os.path.exists(nuevo_py):
        print('OK  api/admin_rostro.py ya existe')
    else:
        plan.append(('crear', nuevo_py, ROSTRO_PY))

    if 'admin_rostro' in s:
        print('OK  las rutas ya estan en api/urls.py')
    elif IMPORT_VIEJO not in s or s.count(ANCLA) != 1:
        print('NO SE TOCA NADA. api/urls.py no es como lo esperaba.', file=sys.stderr)
        print('  import esperado: %s' % ('SI' if IMPORT_VIEJO in s else 'NO'),
              file=sys.stderr)
        print('  ancla encontrada %d vez/veces' % s.count(ANCLA), file=sys.stderr)
        return 1
    else:
        plan.append(('editar', urls,
                     s.replace(IMPORT_VIEJO, IMPORT_NUEVO, 1).replace(ANCLA, NUEVAS, 1)))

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
        if accion == 'editar':
            shutil.copy2(ruta, ruta + '.bak_rostro')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora:')
    print('')
    print('    cd %s && sudo docker compose up -d --build && sleep 6' % raiz)
    print("    curl -s -o /dev/null -w 'rostro: %{http_code}\\n' \\")
    print('      https://asistencia.jriegopresurizado.org.pe/api/admin/personas/1/rostro/marcas/')
    print('')
    print('401 es la respuesta buena.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
