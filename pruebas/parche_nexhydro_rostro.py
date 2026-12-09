#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ventana de NEXHYDRO a la foto de referencia de un trabajador.

Segunda de tres capas. La primera (parche_asistencia_rostro.py) tiene que
estar aplicada y respondiendo 401.

POR QUE UNA FUNCION NUEVA Y NO `_llamar`
    `_llamar` manda JSON. Una foto es multipart, y ademas aqui hace falta que
    el 400 de «no se detecto un rostro en la foto» llegue con su texto a la
    pantalla: es la respuesta mas util de todo esto, la que le dice a quien
    sube la foto que pruebe con otra.

    `_mio` si manda ficheros, pero traduce cualquier 404 a «todavia no tienes
    ficha de asistencia», que aqui seria mentira: un 404 significa que esa
    marcacion no es de esa persona.

    Son tres comportamientos distintos para tres situaciones distintas, y
    mezclarlos en una funcion con banderas sale peor.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


VISTAS = u'''

# ---------------------------------------------------------------------------
# Foto de referencia del rostro
# ---------------------------------------------------------------------------
# Sin foto de referencia el servidor no puede comparar el rostro de una
# marcacion con nadie: la marca entra -no bloquea, a proposito- pero queda
# observada, y lo unico que garantiza que es suya es la sesion.

TIEMPO_FOTO_REF = 60  # una foto tarda mas que un JSON


def _admin_archivos(request, metodo, ruta, campos=None, archivos=None):
    """Como `_llamar`, pero con multipart y devolviendo el texto del error.

    El 400 de «no se detecto un rostro en la foto» es la respuesta mas util
    de este endpoint: es la que le dice a quien sube la foto que pruebe con
    otra. Con `_llamar` llegaria convertida en un 400 generico.
    """
    base, token = _config()
    if not base or not token:
        return Response(
            {'ok': False,
             'detail': 'La integracion con asistencia no esta configurada en '
                       'este servidor (ASISTENCIA_URL / ASISTENCIA_TOKEN).'},
            status=503)

    cabeceras = {'Authorization': 'Token ' + token,
                 'X-Actor': (request.user.get_username() or '')[:120]}
    try:
        res = requests.request(metodo, base + ruta, data=campos or None,
                               files=archivos or None, headers=cabeceras,
                               timeout=TIEMPO_FOTO_REF)
    except requests.RequestException:
        return Response({'ok': False,
                         'detail': 'No se pudo contactar con el sistema de '
                                   'asistencia.'}, status=502)

    try:
        datos = res.json()
    except ValueError:
        datos = None

    if res.status_code < 400 and datos is not None:
        return Response(datos, status=res.status_code)

    if res.status_code in (401, 403) and not isinstance(datos, dict):
        return Response({'ok': False,
                         'detail': 'La cuenta de servicio de asistencia no '
                                   'tiene acceso: revise ASISTENCIA_TOKEN.'},
                        status=502)

    # Un 400 de aqui casi siempre es «esa foto no sirve», y ese texto tiene
    # que llegar entero a la pantalla.
    detalle = ''
    if isinstance(datos, dict):
        detalle = datos.get('mensaje') or datos.get('detail') or ''
    return Response({'ok': False,
                     'detail': detalle or ('El sistema de asistencia respondio '
                                           '%s.' % res.status_code)},
                    status=502 if res.status_code >= 500 else 400)


@api_view(['POST', 'DELETE'])
@permission_classes([EsGerencia])
def rostro(request, pk):
    """Fija o quita la foto de referencia de un trabajador."""
    ruta = '/admin/personas/%s/rostro/' % int(pk)
    if request.method == 'DELETE':
        return _admin_archivos(request, 'DELETE', ruta)

    archivos = {}
    f = request.FILES.get('foto')
    if f is None:
        return Response({'ok': False, 'detail': 'No llego ninguna foto.'},
                        status=400)
    archivos['foto'] = (f.name, f, getattr(f, 'content_type', None))
    return _admin_archivos(request, 'POST', ruta, archivos=archivos)


@api_view(['POST'])
@permission_classes([EsGerencia])
def rostro_de_marca(request, pk):
    """Asciende la selfie de una marcacion suya a foto de referencia."""
    return _admin_archivos(
        request, 'POST', '/admin/personas/%s/rostro/de-marca/' % int(pk),
        campos={'marcacion': request.data.get('marcacion')})


@api_view(['GET'])
@permission_classes([EsGerencia])
def rostro_marcas(request, pk):
    """Las ultimas marcaciones suyas que tienen selfie."""
    return _llamar(request, 'GET',
                   '/admin/personas/%s/rostro/marcas/' % int(pk))
'''


ANCLA = """    url(r'^v1/mobile/asistencia/personas/(?P<pk>[0-9]+)/clave/$',
        asis.clave, name='asistencia_persona_clave'),"""

NUEVAS = ANCLA + """
    url(r'^v1/mobile/asistencia/personas/(?P<pk>[0-9]+)/rostro/$',
        asis.rostro, name='asistencia_persona_rostro'),
    url(r'^v1/mobile/asistencia/personas/(?P<pk>[0-9]+)/rostro/de-marca/$',
        asis.rostro_de_marca, name='asistencia_persona_rostro_marca'),
    url(r'^v1/mobile/asistencia/personas/(?P<pk>[0-9]+)/rostro/marcas/$',
        asis.rostro_marcas, name='asistencia_persona_rostro_marcas'),"""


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

    if 'def rostro(request, pk)' in v:
        print('OK  las vistas ya estan en asistencia_remota.py')
    elif 'def clave(request, pk)' not in v or 'def _llamar(' not in v:
        print('NO SE TOCA NADA. asistencia_remota.py no es el que esperaba.',
              file=sys.stderr)
        return 1
    else:
        plan.append(('editar', vista, v.rstrip('\n') + '\n' + VISTAS))

    if 'asistencia_persona_rostro' in s:
        print('OK  las rutas ya estan en api/urls.py')
    elif s.count(ANCLA) != 1:
        print('NO SE TOCA NADA. Esperaba encontrar una vez la ruta de clave y '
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
        shutil.copy2(ruta, ruta + '.bak_rostro')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora -up -d --force-recreate, NO restart-:')
    print('')
    print('    cd %s && sudo docker compose up -d --force-recreate jurp_web' % raiz)
    return 0


if __name__ == '__main__':
    sys.exit(main())
