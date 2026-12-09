# -*- coding: utf-8 -*-
"""NEXHYDRO: administrar las zonas de asistencia sin salir de PLUVIRA.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_nexhydro_zonas_api.py
    sudo python3 /tmp/parche_nexhydro_zonas_api.py /var/www/envs/prod --dry-run
    sudo python3 /tmp/parche_nexhydro_zonas_api.py /var/www/envs/prod
    cd /var/www/envs/prod && sudo docker compose up -d --force-recreate jurp_web

Va DESPUES de parche_asistencia_admin_zonas.py, que es quien publica lo
que esto consume.

QUE AÑADE
---------
Las llamadas de escritura de zonas, cada una a una ruta concreta del
sistema de asistencia. Siguen el mismo principio que la de lectura: el
token de la cuenta de servicio no sale de este servidor y aqui no hay un
proxy generico -con un token de administrador detras, un proxy abierto
convertiria «ver una pantalla» en «hacer cualquier cosa alli»-.

DE QUIEN SON LOS CAMBIOS
------------------------
Todas las llamadas mandan la cabecera `X-Actor` con el usuario de
NEXHYDRO que esta actuando. Sin eso, la auditoria de asistencia diria
que todo lo hizo la cuenta de servicio, y una geocerca movida sin
nombre al lado no sirve para nada cuando alguien pregunte.

DEJA COPIA con sufijo .bak_zonas.
"""
from __future__ import print_function

import argparse
import io
import os
import re
import shutil
import sys

VISTA = u'''# -*- coding: utf-8 -*-
"""Lo que NEXHYDRO necesita del sistema de asistencia.

Asistencia es un producto aparte y multiempresa; esto es la asistencia
de JURP, que empieza por PLUVIRA. Las PANTALLAS se hacen aqui y las
REGLAS se quedan alli: ventanas horarias, tolerancias, resolucion de
turnos y validacion de la marcacion siguen siendo suyas, que es donde
estan probadas.

POR QUE LA LLAMADA LA HACE EL SERVIDOR. Si el navegador hablara
directamente con asistencia necesitaria un token de alli, y un token de
alli no es de solo lectura: vale para todo lo que esa cuenta pueda
hacer. El token se queda aqui y al navegador solo llegan los datos.

NADA DE PROXY GENERICO. Cada vista llama a una ruta concreta. Reenviar
lo que pidan, con un token de administrador detras, convertiria el
permiso de ver una pantalla en el de hacer cualquier cosa en asistencia.
"""
from django.conf import settings

import requests
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .equipo_enlazado import EsGerencia

TIEMPO_MAXIMO = 12  # segundos


def _config():
    base = (getattr(settings, 'ASISTENCIA_URL', '') or '').rstrip('/')
    token = getattr(settings, 'ASISTENCIA_TOKEN', '') or ''
    return base, token


def _llamar(request, metodo, ruta, parametros=None, cuerpo=None):
    """Una llamada al sistema de asistencia. Devuelve una Response ya hecha.

    `X-Actor` lleva quien esta actuando en NEXHYDRO: la peticion la firma
    la cuenta de servicio, pero no es ella quien movio la zona.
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
        res = requests.request(metodo, base + ruta, params=parametros or None,
                               json=cuerpo, headers=cabeceras,
                               timeout=TIEMPO_MAXIMO)
    except requests.RequestException:
        # Que se caiga asistencia no debe parecer un fallo de NEXHYDRO.
        return Response({'ok': False,
                         'detail': 'No se pudo contactar con el sistema de '
                                   'asistencia.'}, status=502)

    try:
        datos = res.json()
    except ValueError:
        datos = None

    if res.status_code >= 400:
        detalle = ''
        if isinstance(datos, dict):
            detalle = datos.get('detail') or ''
        if not detalle:
            detalle = 'El sistema de asistencia respondio %s.' % res.status_code
        if res.status_code in (401, 403):
            # Aqui un 403 no es que al usuario le falte permiso -ya paso por
            # EsGerencia-: es que la cuenta de servicio esta mal.
            detalle = ('La cuenta de servicio de asistencia no tiene acceso: '
                       'revise ASISTENCIA_TOKEN. (%s)' % detalle)
        return Response({'ok': False, 'detail': detalle},
                        status=502 if res.status_code >= 500 else 400)

    return Response(datos, status=res.status_code)


@api_view(['GET'])
@permission_classes([EsGerencia])
def area(request):
    parametros = {}
    for nombre in ('fecha', 'area'):
        valor = request.GET.get(nombre)
        if valor:
            parametros[nombre] = valor
    return _llamar(request, 'GET', '/area/asistencia/', parametros)


@api_view(['GET', 'POST'])
@permission_classes([EsGerencia])
def zonas(request):
    if request.method == 'GET':
        return _llamar(request, 'GET', '/admin/zonas/')
    return _llamar(request, 'POST', '/admin/zonas/', cuerpo=request.data)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([EsGerencia])
def zona(request, pk):
    ruta = '/admin/zonas/%s/' % int(pk)
    if request.method == 'GET':
        return _llamar(request, 'GET', ruta)
    if request.method == 'DELETE':
        return _llamar(request, 'DELETE', ruta)
    return _llamar(request, 'PATCH', ruta, cuerpo=request.data)


@api_view(['POST'])
@permission_classes([EsGerencia])
def asignar(request, pk):
    return _llamar(request, 'POST', '/admin/zonas/%s/asignar/' % int(pk),
                   cuerpo=request.data)


@api_view(['GET'])
@permission_classes([EsGerencia])
def trabajadores(request):
    return _llamar(request, 'GET', '/admin/trabajadores/')
'''

ANCLA = "    # Asistencia: ventana de lectura al sistema de asistencia."
VIEJA = """    # Asistencia: ventana de lectura al sistema de asistencia.
    url(r'^v1/mobile/asistencia/area/$',
        asistencia_area, name='asistencia_area'),"""
NUEVAS = """    # Asistencia: ventana al sistema de asistencia. Lectura del area y
    # administracion de zonas; las reglas se quedan alli.
    url(r'^v1/mobile/asistencia/area/$',
        asis.area, name='asistencia_area'),
    url(r'^v1/mobile/asistencia/zonas/$',
        asis.zonas, name='asistencia_zonas'),
    url(r'^v1/mobile/asistencia/zonas/(?P<pk>[0-9]+)/$',
        asis.zona, name='asistencia_zona'),
    url(r'^v1/mobile/asistencia/zonas/(?P<pk>[0-9]+)/asignar/$',
        asis.asignar, name='asistencia_zona_asignar'),
    url(r'^v1/mobile/asistencia/trabajadores/$',
        asis.trabajadores, name='asistencia_trabajadores'),"""

PREFIJO = re.compile(r'^from\s+([\w.]+)\.core\.', re.M)
IMPORT_VIEJO = re.compile(
    r'^from\s+[\w.]+\.core\.asistencia_remota import area as asistencia_area.*$', re.M)
IMPORT_NUEVO = 'from %s.core import asistencia_remota as asis  # noqa: E402'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del proyecto (…/envs/prod)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = args.raiz.rstrip('/') or '.'
    vista = os.path.join(raiz, 'src/apps/core/asistencia_remota.py')
    urls = os.path.join(raiz, 'src/apps/api/urls.py')

    for r in (vista, urls):
        if not os.path.exists(r):
            print('no encuentro %s: aplica antes parche_nexhydro_asistencia_api.py'
                  % r, file=sys.stderr)
            return 2

    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    plan = [('editar', vista, VISTA)]

    if 'asistencia_zonas' in s:
        print('OK  las rutas ya estan en api/urls.py')
    elif VIEJA not in s:
        print('NO SE TOCA NADA. No encuentro la ruta de asistencia tal como la '
              'dejo el parche anterior.', file=sys.stderr)
        return 1
    else:
        m = PREFIJO.search(s)
        if not m:
            print('NO SE TOCA NADA. No veo con que prefijo importa api/urls.py '
                  'el paquete core.', file=sys.stderr)
            return 1
        nuevo = s.replace(VIEJA, NUEVAS, 1)
        nuevo = IMPORT_VIEJO.sub(IMPORT_NUEVO % m.group(1), nuevo, count=1)
        if 'asistencia_remota as asis' not in nuevo:
            print('NO SE TOCA NADA. No encuentro el import que hay que '
                  'reemplazar.', file=sys.stderr)
            return 1
        plan.append(('editar', urls, nuevo))

    # Un urls.py roto tumba la API entera, no una pantalla.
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
        shutil.copy2(ruta, ruta + '.bak_zonas')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora -up -d, no restart-:')
    print('')
    print('    cd %s' % raiz)
    print('    sudo docker compose up -d --force-recreate jurp_web')
    return 0


if __name__ == '__main__':
    sys.exit(main())
