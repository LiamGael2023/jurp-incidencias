# -*- coding: utf-8 -*-
"""Asistencia: API de administración de zonas, para manejarlas desde NEXHYDRO.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_asistencia_admin_zonas.py
    python3 /tmp/parche_asistencia_admin_zonas.py ~/proyectos/asistencia/backend --dry-run
    python3 /tmp/parche_asistencia_admin_zonas.py ~/proyectos/asistencia/backend
    cd ~/proyectos/asistencia/backend && sudo docker compose up -d --build

POR QUE
-------
Asistencia es un producto multiempresa; lo que se esta montando en
NEXHYDRO es la asistencia de JURP, que empieza por PLUVIRA y despues
crece al resto de las areas. Su gente trabaja en NEXHYDRO, y mandarla a
otro dominio con otro login para dibujar una geocerca no tiene sentido.

Asi que las PANTALLAS se hacen alli y las REGLAS se quedan aqui. Esto es
lo segundo: una API para que NEXHYDRO administre zonas sin reimplementar
nada. Las ventanas horarias, las tolerancias, la resolucion de turnos y
la validacion de la marcacion siguen siendo de asistencia, que es donde
estan probadas y donde van a hacer falta para las demas empresas.

QUIEN PUEDE
-----------
Administrador de empresa o superadmin, y siempre dentro de SU empresa.
Un supervisor no edita zonas: mira su area. Escribir una zona cambia
donde puede marcar la gente, y eso no es trabajo de turno.

DE QUIEN SON LOS CAMBIOS
------------------------
NEXHYDRO llama con una cuenta de servicio, asi que sin mas, la auditoria
diria que todo lo hizo «svc_nexhydro». Por eso estas vistas leen la
cabecera `X-Actor` -quien esta actuando al otro lado- y la dejan escrita
en el log con cada cambio. Para una pantalla de lectura daba igual; para
una que mueve una geocerca, no.

QUE NO HACE
-----------
No borra zonas: las desactiva. Una zona borrada se lleva por delante la
explicacion de marcaciones viejas -«marco en una zona que ya no existe»-
y eso es justo lo que alguien va a querer mirar cuando discuta una
planilla.

FICHEROS
--------
    api/admin_zonas.py   nuevo
    api/urls.py          cinco rutas
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys

ADMIN_PY = u'''# -*- coding: utf-8 -*-
"""Administrar zonas desde fuera: lo que NEXHYDRO necesita para dibujarlas.

Es la cara de escritura de lo que ya hace el panel. El panel se queda:
esto no lo sustituye, lo acompaña, porque asistencia es un producto y
NEXHYDRO es uno de sus clientes.

TRES CUIDADOS, Y LOS TRES SON LO MISMO: QUE NADIE SE SALGA DE SU EMPRESA.
El listado filtra por empresa, el detalle vuelve a filtrar al buscar la
zona -no basta con el id- y la asignación comprueba que cada trabajador
y cada área sean de la misma empresa antes de tocarlos. Un id que viene
de fuera no prueba nada sobre a quién pertenece.
"""
import logging

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.models import Area, Usuario, Zona

log = logging.getLogger(__name__)

MANDOS = (Usuario.ROL_ADMIN, Usuario.ROL_SUPERADMIN)

RADIO_MIN, RADIO_MAX = 10, 50000
LADOS_MINIMOS = 3


def _puede(user):
    return user.rol in MANDOS and user.empresa_id


def _quien(request):
    """Quién está actuando al otro lado de NEXHYDRO.

    La cuenta de servicio es la que firma la petición, pero no es quien
    movió la zona. Sin esto, la auditoría diría «svc_nexhydro» para todo.
    """
    fuera = (request.META.get('HTTP_X_ACTOR') or '').strip()[:120]
    return fuera or request.user.username


def _dict(z):
    d = z.como_dict()
    d['activo'] = z.activo
    d['trabajadores'] = list(z.trabajadores.values_list('id', flat=True))
    d['areas'] = list(z.areas.values_list('id', flat=True))
    d['general'] = z.es_general
    return d


def _numero(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _leer_forma(datos, zona=None):
    """Valida la forma que viene de fuera. Devuelve (campos, error)."""
    tipo = (datos.get('tipo') or (zona.tipo if zona else Zona.TIPO_CIRCULO)).strip()
    if tipo not in (Zona.TIPO_CIRCULO, Zona.TIPO_POLIGONO):
        return None, 'El tipo debe ser «circulo» o «poligono».'

    if tipo == Zona.TIPO_POLIGONO:
        puntos = datos.get('poligono')
        if puntos is None and zona is not None:
            puntos = zona.poligono
        if not isinstance(puntos, list) or len(puntos) < LADOS_MINIMOS:
            return None, 'Un poligono necesita al menos %d puntos.' % LADOS_MINIMOS
        limpio = []
        suma_lat = suma_lng = 0.0
        for par in puntos:
            if not isinstance(par, (list, tuple)) or len(par) != 2:
                return None, 'Cada punto del poligono debe ser [lat, lng].'
            lat, lng = _numero(par[0]), _numero(par[1])
            if lat is None or lng is None:
                return None, 'El poligono tiene puntos que no son numeros.'
            if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
                return None, 'El poligono tiene puntos fuera del mundo.'
            limpio.append([lat, lng])
            suma_lat += lat
            suma_lng += lng
        n = len(limpio)
        # El centro guardado es el centroide: sirve para centrar el mapa y
        # para ordenar por cercania sin recorrer el poligono entero.
        return {'tipo': tipo, 'poligono': limpio,
                'lat': suma_lat / n, 'lng': suma_lng / n,
                'radio': zona.radio if zona else 200}, None

    lat = _numero(datos.get('lat', zona.lat if zona else None))
    lng = _numero(datos.get('lng', zona.lng if zona else None))
    radio = datos.get('radio', zona.radio if zona else 200)
    try:
        radio = int(radio)
    except (TypeError, ValueError):
        radio = None
    if lat is None or lng is None:
        return None, 'Indique el centro de la zona.'
    if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        return None, 'El centro esta fuera del mundo.'
    if radio is None or not (RADIO_MIN <= radio <= RADIO_MAX):
        return None, 'El radio debe estar entre %d y %d metros.' % (RADIO_MIN, RADIO_MAX)
    return {'tipo': tipo, 'lat': lat, 'lng': lng, 'radio': radio,
            'poligono': None}, None


@api_view(['GET', 'POST'])
def zonas(request):
    if not _puede(request.user):
        return Response({'detail': 'Solo un administrador de empresa puede '
                                   'administrar zonas.'},
                        status=status.HTTP_403_FORBIDDEN)

    if request.method == 'GET':
        qs = (Zona.objects.filter(empresa_id=request.user.empresa_id)
              .prefetch_related('trabajadores', 'areas'))
        if request.GET.get('activas') == '1':
            qs = qs.filter(activo=True)
        return Response({'zonas': [_dict(z) for z in qs]})

    datos = request.data or {}
    nombre = (datos.get('nombre') or '').strip()
    if not nombre:
        return Response({'detail': 'Pongale un nombre a la zona.'},
                        status=status.HTTP_400_BAD_REQUEST)
    campos, error = _leer_forma(datos)
    if error:
        return Response({'detail': error}, status=status.HTTP_400_BAD_REQUEST)

    z = Zona.objects.create(empresa_id=request.user.empresa_id, nombre=nombre[:100],
                            activo=True, **campos)
    log.info('zona creada: %s (%s) por %s', z.nombre, z.pk, _quien(request))
    return Response(_dict(z), status=status.HTTP_201_CREATED)


@api_view(['GET', 'PATCH', 'DELETE'])
def zona(request, pk):
    if not _puede(request.user):
        return Response({'detail': 'Solo un administrador de empresa puede '
                                   'administrar zonas.'},
                        status=status.HTTP_403_FORBIDDEN)

    # Por empresa ademas de por id: un id de fuera no prueba de quien es.
    z = get_object_or_404(Zona, pk=pk, empresa_id=request.user.empresa_id)

    if request.method == 'GET':
        return Response(_dict(z))

    if request.method == 'DELETE':
        # Desactivar, no borrar: una zona borrada se lleva por delante la
        # explicacion de las marcaciones que se hicieron en ella.
        z.activo = False
        z.save(update_fields=['activo'])
        log.info('zona desactivada: %s (%s) por %s', z.nombre, z.pk, _quien(request))
        return Response(_dict(z))

    datos = request.data or {}
    if 'nombre' in datos:
        nombre = (datos.get('nombre') or '').strip()
        if not nombre:
            return Response({'detail': 'El nombre no puede quedar vacio.'},
                            status=status.HTTP_400_BAD_REQUEST)
        z.nombre = nombre[:100]
    if 'activo' in datos:
        z.activo = bool(datos.get('activo'))

    if any(k in datos for k in ('tipo', 'lat', 'lng', 'radio', 'poligono')):
        campos, error = _leer_forma(datos, z)
        if error:
            return Response({'detail': error}, status=status.HTTP_400_BAD_REQUEST)
        for k, v in campos.items():
            setattr(z, k, v)

    z.save()
    log.info('zona editada: %s (%s) por %s', z.nombre, z.pk, _quien(request))
    return Response(_dict(z))


@api_view(['POST'])
def asignar(request, pk):
    """A quien le vale esta zona. Sin nadie, vale para toda la empresa."""
    if not _puede(request.user):
        return Response({'detail': 'Solo un administrador de empresa puede '
                                   'administrar zonas.'},
                        status=status.HTTP_403_FORBIDDEN)

    z = get_object_or_404(Zona, pk=pk, empresa_id=request.user.empresa_id)
    datos = request.data or {}

    def ids(clave):
        v = datos.get(clave)
        if not isinstance(v, list):
            return None
        fuera = []
        for x in v:
            try:
                fuera.append(int(x))
            except (TypeError, ValueError):
                pass
        return fuera

    trabajadores, areas = ids('trabajadores'), ids('areas')

    with transaction.atomic():
        if trabajadores is not None:
            # Filtrados por empresa: si llega el id de alguien de otra, no
            # se asigna. Confiar en el id seria publicar la zona a quien lo
            # adivine.
            z.trabajadores.set(Usuario.objects.filter(
                pk__in=trabajadores, empresa_id=request.user.empresa_id))
        if areas is not None:
            z.areas.set(Area.objects.filter(
                pk__in=areas, empresa_id=request.user.empresa_id))

    log.info('zona %s asignada a %d trabajador(es) y %d area(s) por %s',
             z.pk, z.trabajadores.count(), z.areas.count(), _quien(request))
    return Response(_dict(z))


@api_view(['GET'])
def trabajadores(request):
    """La lista mínima para poder asignar: quién hay y de qué área."""
    if not _puede(request.user):
        return Response({'detail': 'Solo un administrador de empresa puede '
                                   'ver el padron.'},
                        status=status.HTTP_403_FORBIDDEN)
    qs = (Usuario.objects.filter(empresa_id=request.user.empresa_id, is_active=True)
          .select_related('area', 'horario').order_by('last_name', 'first_name'))
    return Response({
        'trabajadores': [{
            'id': u.pk,
            'nombre': u.nombre_completo,
            'documento': u.documento,
            'cargo': u.cargo,
            'rol': u.rol,
            'area': u.area.nombre if u.area else None,
            'area_id': u.area_id,
            'horario': u.horario.nombre if u.horario else None,
        } for u in qs],
        'areas': [{'id': a.pk, 'nombre': a.nombre}
                  for a in Area.objects.filter(empresa_id=request.user.empresa_id)
                  .order_by('nombre')],
    })
'''

IMPORT_VIEJO = "from . import area, comunicados, legajo, onboarding, quiosco, views"
IMPORT_NUEVO = ("from . import (admin_zonas, area, comunicados, legajo, onboarding,\n"
                "               quiosco, views)")

ANCLA = "    path('area/asistencia/', area.asistencia_area, name='area_asistencia'),"
NUEVAS = """    path('area/asistencia/', area.asistencia_area, name='area_asistencia'),

    # Administracion de zonas desde NEXHYDRO. El panel sigue estando: esto
    # no lo sustituye, lo acompaña.
    path('admin/zonas/', admin_zonas.zonas, name='admin_zonas'),
    path('admin/zonas/<int:pk>/', admin_zonas.zona, name='admin_zona'),
    path('admin/zonas/<int:pk>/asignar/', admin_zonas.asignar, name='admin_zona_asignar'),
    path('admin/trabajadores/', admin_zonas.trabajadores, name='admin_trabajadores'),"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = os.path.expanduser(args.raiz.rstrip('/') or '.')
    nuevo_py = os.path.join(raiz, 'api/admin_zonas.py')
    urls = os.path.join(raiz, 'api/urls.py')

    if not os.path.exists(urls):
        print('no encuentro %s' % urls, file=sys.stderr)
        return 2

    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    if 'area.asistencia_area' not in s:
        print('NO SE TOCA NADA. Falta el endpoint de area: aplica antes '
              'parche_asistencia_area.py', file=sys.stderr)
        return 1

    plan = []
    if os.path.exists(nuevo_py):
        print('OK  api/admin_zonas.py ya existe')
    else:
        plan.append(('crear', nuevo_py, ADMIN_PY))

    if 'admin_zonas' in s:
        print('OK  las rutas ya estan en api/urls.py')
    elif IMPORT_VIEJO not in s or s.count(ANCLA) != 1:
        print('NO SE TOCA NADA. api/urls.py no es como lo esperaba.', file=sys.stderr)
        return 1
    else:
        plan.append(('editar', urls,
                     s.replace(IMPORT_VIEJO, IMPORT_NUEVO, 1).replace(ANCLA, NUEVAS, 1)))

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

    # No escribir un fichero que no compila: un urls.py roto tumba la API
    # entera, no una pantalla.
    for _a, ruta, contenido in plan:
        if ruta.endswith('.py'):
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
            shutil.copy2(ruta, ruta + '.bak_zonas')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora:')
    print('')
    print('    cd %s' % raiz)
    print('    sudo docker compose up -d --build')
    return 0


if __name__ == '__main__':
    sys.exit(main())
