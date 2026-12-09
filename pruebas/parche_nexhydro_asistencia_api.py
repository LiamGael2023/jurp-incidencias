# -*- coding: utf-8 -*-
"""NEXHYDRO lee la asistencia por su cuenta: sin segundo login y sin token
de asistencia en el navegador.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_nexhydro_asistencia_api.py
    sudo python3 /tmp/parche_nexhydro_asistencia_api.py /var/www/envs/prod --dry-run
    sudo python3 /tmp/parche_nexhydro_asistencia_api.py /var/www/envs/prod
    sudo docker restart jurp_web

POR QUE ASI Y NO DANDOLE UN TOKEN AL NAVEGADOR
----------------------------------------------
La otra forma de quitar el segundo login era que NEXHYDRO le diera a tu
navegador un token de asistencia. Un token de esos no es de solo
lectura: sirve para todo lo que esa cuenta pueda hacer alli, marcar
incluido. Guardarlo en el navegador para una pantalla que solo mira es
repartir permisos que nadie necesita.

Aqui el token vive en el entorno del servidor de NEXHYDRO y no sale de
ahi. El navegador pregunta a NEXHYDRO con su sesion de siempre; NEXHYDRO
comprueba el permiso y va a buscar los datos.

QUIEN PUEDE
-----------
`EsGerencia`, la misma clase que guarda las pantallas de permisos. Es lo
que pediste -administrador o gerencia- y es una pieza ya probada, en vez
de inventar aqui una segunda idea de quien manda.

LA CUENTA DE SERVICIO
---------------------
Hace falta una cuenta en asistencia, de rol administrador y de la
empresa JURP, cuyo token va en ASISTENCIA_TOKEN. Esa cuenta ve la
asistencia de toda la empresa; por eso su token se queda en el servidor
y por eso esta vista solo expone la lectura del area, no todo lo que esa
cuenta podria hacer.

Sin ASISTENCIA_TOKEN configurado, la vista responde 503 con un mensaje
claro en vez de un error raro: es un fallo de instalacion, no del
usuario.

FICHEROS
--------
    src/apps/core/asistencia_remota.py   nuevo
    src/apps/api/urls.py                 una ruta
    project/settings.py                  dos ajustes

DEJA COPIA con sufijo .bak_asisapi.
"""
from __future__ import print_function

import argparse
import io
import os
import re
import shutil
import sys

VISTA = u'''# -*- coding: utf-8 -*-
"""La asistencia del area, leida del sistema de asistencia.

NEXHYDRO no guarda marcaciones ni horarios: los tiene el sistema de
asistencia, que es otro y es multiempresa. Esta vista es una ventana a
una sola de sus respuestas -la del area- para que el jefe no tenga que
entrar a dos sitios.

POR QUE LA LLAMADA LA HACE EL SERVIDOR. Si el navegador hablara
directamente con asistencia necesitaria un token de alli, y un token de
alli no es de solo lectura: vale para todo lo que esa cuenta pueda
hacer, marcar incluido. El token se queda aqui y lo unico que sale hacia
el navegador son los datos ya leidos.

SOLO LECTURA, Y DE UN SOLO ENDPOINT. Esta vista no reenvia cualquier
ruta que le pidan: llama a una concreta. Un proxy generico con un token
de administrador detras es una puerta abierta a todo el sistema de
asistencia con el permiso de ver una pantalla.
"""
from django.conf import settings

import requests
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .equipo_enlazado import EsGerencia

TIEMPO_MAXIMO = 12  # segundos


@api_view(['GET'])
@permission_classes([EsGerencia])
def area(request):
    base = (getattr(settings, 'ASISTENCIA_URL', '') or '').rstrip('/')
    token = getattr(settings, 'ASISTENCIA_TOKEN', '') or ''
    if not base or not token:
        return Response(
            {'ok': False,
             'detail': 'La integracion con asistencia no esta configurada en '
                       'este servidor (ASISTENCIA_URL / ASISTENCIA_TOKEN).'},
            status=503)

    parametros = {}
    for nombre in ('fecha', 'area'):
        valor = request.GET.get(nombre)
        if valor:
            parametros[nombre] = valor

    try:
        res = requests.get(
            base + '/area/asistencia/',
            params=parametros,
            headers={'Authorization': 'Token ' + token},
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

    if res.status_code != 200:
        detalle = ''
        if isinstance(datos, dict):
            detalle = datos.get('detail') or ''
        if not detalle:
            detalle = 'El sistema de asistencia respondio %s.' % res.status_code
        # 401/403 aqui no es que al usuario le falte permiso: es que la
        # cuenta de servicio esta mal. Se dice como lo que es.
        if res.status_code in (401, 403):
            detalle = ('La cuenta de servicio de asistencia no tiene acceso: '
                       'revise ASISTENCIA_TOKEN. (%s)' % detalle)
        return Response({'ok': False, 'detail': detalle},
                        status=502 if res.status_code >= 500 else 400)

    return Response(datos)
'''

RUTA_ANCLA = "    # Monitoreos rutinarios."
RUTA_NUEVA = """    # Asistencia: ventana de lectura al sistema de asistencia.
    url(r'^v1/mobile/asistencia/area/$',
        asistencia_area, name='asistencia_area'),

    # Monitoreos rutinarios."""

# El prefijo con que ese fichero importa `core` NO se supone: se lee de el.
# Ese proyecto es importable por dos caminos a la vez -`apps.core.*` y
# `src.apps.core.*`, porque el PYTHONPATH lleva /app, /app/src y
# /app/src/apps- y mezclarlos hace que Django registre los modelos dos
# veces y reviente con «Conflicting models». Ya paso.
PREFIJO = re.compile(r'^from\s+([\w.]+)\.core\.', re.M)
IMPORT_NUEVO = ('from %s.core.asistencia_remota import area as asistencia_area'
                '  # noqa: E402')

AJUSTES = u'''

# ── Integracion con el sistema de asistencia ──────────────────────────────
# El token es de una cuenta de servicio de asistencia (rol administrador,
# empresa JURP). Se queda aqui: el navegador nunca lo ve. Ver
# apps/core/asistencia_remota.py.
ASISTENCIA_URL = os.environ.get(
    'ASISTENCIA_URL', 'https://asistencia.jriegopresurizado.org.pe/api')
ASISTENCIA_TOKEN = os.environ.get('ASISTENCIA_TOKEN', '')
'''


def leer(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del proyecto (…/envs/prod)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = args.raiz.rstrip('/') or '.'
    vista = os.path.join(raiz, 'src/apps/core/asistencia_remota.py')
    urls = os.path.join(raiz, 'src/apps/api/urls.py')
    ajustes = os.path.join(raiz, 'project/settings.py')
    permisos = os.path.join(raiz, 'src/apps/core/equipo_enlazado.py')

    for r in (urls, ajustes, permisos):
        if not os.path.exists(r):
            print('no encuentro %s' % r, file=sys.stderr)
            return 2

    if 'class EsGerencia' not in leer(permisos):
        print('NO SE TOCA NADA. No encuentro EsGerencia en equipo_enlazado.py, '
              'que es quien guarda esta vista.', file=sys.stderr)
        return 1

    plan = []

    if os.path.exists(vista):
        print('OK  asistencia_remota.py ya existe')
    else:
        plan.append(('crear', vista, VISTA))

    s = leer(urls)
    if 'asistencia_area' in s:
        print('OK  la ruta ya esta en api/urls.py')
    elif s.count(RUTA_ANCLA) != 1:
        print('NO SE TOCA NADA. No encuentro donde colgar la ruta en api/urls.py.',
              file=sys.stderr)
        return 1
    else:
        nuevo = s.replace(RUTA_ANCLA, RUTA_NUEVA, 1)
        # El import va JUSTO ANTES de `urlpatterns`, no «detras del ultimo
        # import»: el ultimo puede ser uno de varias lineas entre parentesis
        # y la linea nueva caeria dentro, rompiendo el fichero. Ya paso.
        lineas = nuevo.split('\n')
        donde = None
        for i, l in enumerate(lineas):
            if l.startswith('urlpatterns'):
                donde = i
                break
        if donde is None:
            print('NO SE TOCA NADA. api/urls.py no tiene `urlpatterns` en el '
                  'margen izquierdo.', file=sys.stderr)
            return 1
        m = PREFIJO.search(s)
        if not m:
            print('NO SE TOCA NADA. No veo con que prefijo importa api/urls.py '
                  'el paquete core, y suponerlo rompe el arranque.',
                  file=sys.stderr)
            return 1
        lineas.insert(donde, IMPORT_NUEVO % m.group(1))
        lineas.insert(donde + 1, '')
        plan.append(('editar', urls, '\n'.join(lineas)))

    a = leer(ajustes)
    if 'ASISTENCIA_TOKEN' in a:
        print('OK  settings.py ya tiene los ajustes')
    elif not a.lstrip().startswith('#') and 'import os' not in a:
        print('NO SE TOCA NADA. settings.py no importa os; dime y lo adapto.',
              file=sys.stderr)
        return 1
    else:
        plan.append(('editar', ajustes, a.rstrip('\n') + '\n' + AJUSTES))

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

    print('')
    for accion, ruta, _c in plan:
        print('%-7s %s' % (accion, ruta))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    # NO ESCRIBIR UN FICHERO QUE NO COMPILA. Un urls.py roto no tumba una
    # pantalla: tumba la API entera, porque Django no puede ni cargar las
    # rutas. Paso una vez; ya no.
    for accion, ruta, contenido in plan:
        if not ruta.endswith('.py'):
            continue
        try:
            compile(contenido, ruta, 'exec')
        except SyntaxError as e:
            print('', file=sys.stderr)
            print('NO SE TOCA NADA. El resultado para %s no seria Python '
                  'valido: linea %s, %s' % (ruta, e.lineno, e.msg),
                  file=sys.stderr)
            return 1

    print('')
    for accion, ruta, contenido in plan:
        if accion == 'editar':
            shutil.copy2(ruta, ruta + '.bak_asisapi')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Falta el token de la cuenta de servicio en ASISTENCIA_TOKEN, y')
    print('despues:')
    print('')
    print('    sudo docker restart jurp_web')
    return 0


if __name__ == '__main__':
    sys.exit(main())
