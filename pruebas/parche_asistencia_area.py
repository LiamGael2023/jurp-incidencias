# -*- coding: utf-8 -*-
"""Asistencia: el supervisor ve a su area, para poder mirarla desde NEXHYDRO.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_asistencia_area.py
    python3 /tmp/parche_asistencia_area.py ~/proyectos/asistencia/backend --dry-run
    python3 /tmp/parche_asistencia_area.py ~/proyectos/asistencia/backend
    cd ~/proyectos/asistencia/backend && sudo docker compose up -d --build

QUE FALTABA
-----------
La API de asistencia es toda personal: mis marcaciones, mis turnos, mi
legajo. No habia nada que respondiera «quien de mi area esta en turno
hoy, quien llego tarde, quien no marco», que es lo que hace falta para
el control de horario desde PLUVIRA.

Esto lo anade. Un endpoint de lectura: no cambia marcaciones, no toca
turnos, no escribe nada.

    GET /api/area/asistencia/?fecha=YYYY-MM-DD[&area=<id>]

QUIEN PUEDE
-----------
Supervisor: su propia area, la de su campo `area`. Administrador de
empresa y superadmin: todas las areas de SU empresa, o una sola con
`?area=`. Un trabajador recibe 403.

El filtro por empresa va SIEMPRE, ademas del de area. En un sistema
multiempresa, un endpoint que publica a quien tienes a cargo es el
primer sitio por donde se escapa la asistencia de otra junta.

DE DONDE SALE «NO MARCO»
------------------------
No de la ausencia de marcacion -eso pintaria de rojo a todo el que no
ficha un domingo-, sino de `core.turnos.Resolutor`, que ya resuelve si a
alguien le tocaba trabajar: la asignacion del dia manda sobre el horario
fijo, y una asignacion con horario vacio es descanso programado. Esa
regla ya estaba escrita y aqui se reusa; no se vuelve a implementar.

La tardanza tampoco se recalcula: `Marcacion.tardanza_min` ya viene
resuelta desde que se marco, con la tolerancia que tocara entonces.
Recalcularla hoy daria otro numero si alguien cambia la tolerancia del
horario, y la planilla dejaria de cuadrar con lo que el trabajador vio
en su telefono.

FICHEROS
--------
    api/area.py    nuevo
    api/urls.py    una linea de import y una ruta
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys

AREA_PY = u'''# -*- coding: utf-8 -*-
"""Lo que ve un supervisor de su area: quien trabaja hoy y quien marco.

Es el unico endpoint de la API que no es personal, y por eso es el unico
donde hay que tener cuidado con el alcance: filtra siempre por la empresa
de quien pregunta, ademas de por el area.

Solo lee. No crea ni modifica marcaciones: la marcacion sigue naciendo
unicamente en la app, con su dispositivo, su geocerca y su foto.
"""
from datetime import timedelta

from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core import turnos as svc_turnos
from core.models import Area, Marcacion, Usuario

MANDOS = (Usuario.ROL_SUPERVISOR, Usuario.ROL_ADMIN, Usuario.ROL_SUPERADMIN)


def _hhmm(dt):
    if not dt:
        return None
    return timezone.localtime(dt).strftime('%H:%M')


def _marca(m):
    if not m:
        return None
    return {
        'hora': _hhmm(m.fecha_hora),
        'tardanza_min': m.tardanza_min,
        'estado': m.estado,
        'zona': m.zona_nombre or None,
        'dentro_zona': m.dentro_zona,
        'offline': m.offline,
        'exento': m.exento,
    }


def _areas_visibles(user, pedida):
    """Las areas que este usuario puede mirar. None = no puede mirar ninguna."""
    if user.rol == Usuario.ROL_SUPERVISOR:
        if not user.area_id:
            return []
        if pedida and str(pedida) != str(user.area_id):
            return []
        return [user.area_id]
    qs = Area.objects.filter(empresa=user.empresa)
    if pedida:
        qs = qs.filter(pk=pedida)
    return list(qs.values_list('pk', flat=True))


@api_view(['GET'])
def asistencia_area(request):
    user = request.user
    if user.rol not in MANDOS:
        return Response({'detail': 'Solo un supervisor o un administrador puede ver el área.'},
                        status=status.HTTP_403_FORBIDDEN)
    if not user.empresa_id:
        return Response({'detail': 'Su cuenta no está asociada a ninguna empresa.'},
                        status=status.HTTP_400_BAD_REQUEST)

    fecha = parse_date(request.GET.get('fecha') or '') or timezone.localdate()
    areas = _areas_visibles(user, request.GET.get('area'))
    if not areas:
        if user.rol == Usuario.ROL_SUPERVISOR and not user.area_id:
            return Response({'detail': 'Su cuenta no tiene área asignada.'},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response({'detail': 'No tiene acceso a esa área.'},
                        status=status.HTTP_403_FORBIDDEN)

    # El filtro por empresa va ademas del de area, no en su lugar.
    trabajadores = list(
        Usuario.objects.filter(empresa_id=user.empresa_id, area_id__in=areas, is_active=True)
        .select_related('area', 'horario', 'exencion')
        .order_by('last_name', 'first_name'))

    resolver = svc_turnos.Resolutor(trabajadores, fecha, fecha)

    # Una sola consulta para todas las marcas del dia. Se excluyen las
    # rechazadas, igual que hace el perfil del trabajador.
    marcas = {}
    for m in (Marcacion.objects
              .filter(trabajador__in=trabajadores, fecha=fecha)
              .exclude(estado=Marcacion.ESTADO_RECHAZADA)
              .order_by('fecha_hora')):
        d = marcas.setdefault(m.trabajador_id, {'entrada': None, 'salida': None})
        if m.tipo == Marcacion.TIPO_ENTRADA:
            # La primera entrada: si alguien marco dos veces, vale la de llegada.
            if d['entrada'] is None:
                d['entrada'] = m
        else:
            # La ultima salida: la jornada termina cuando se fue de verdad.
            d['salida'] = m

    filas = []
    resumen = {'esperados': 0, 'presentes': 0, 'tarde': 0, 'sin_marcar': 0,
               'descanso': 0, 'sin_turno': 0}

    for t in trabajadores:
        jornada = resolver(t, fecha)
        horario = jornada.horario
        laborable = bool(jornada.laborable)
        asignacion = resolver.asignacion(t.pk, fecha)
        d = marcas.get(t.pk) or {'entrada': None, 'salida': None}
        entrada, salida = d['entrada'], d['salida']

        if not laborable:
            # Descanso programado y «ese dia no le toca» se parecen, pero no
            # son lo mismo: uno lo decidio alguien y el otro es su horario.
            estado = 'descanso' if asignacion is not None else 'sin_turno'
            resumen['descanso' if asignacion is not None else 'sin_turno'] += 1
        else:
            resumen['esperados'] += 1
            if entrada is None:
                estado = 'sin_marcar'
                resumen['sin_marcar'] += 1
            else:
                resumen['presentes'] += 1
                if entrada.tardanza_min:
                    estado = 'tarde'
                    resumen['tarde'] += 1
                elif salida is None:
                    estado = 'en_turno'
                else:
                    estado = 'completo'

        ex = getattr(t, 'exencion', None)
        filas.append({
            'id': t.pk,
            'nombre': t.nombre_completo,
            'documento': t.documento,
            'cargo': t.cargo,
            'area': t.area.nombre if t.area else None,
            'laborable': laborable,
            'turno': ({'codigo': horario.etiqueta, 'nombre': horario.nombre,
                       'entrada': horario.hora_entrada.strftime('%H:%M'),
                       'salida': horario.hora_salida.strftime('%H:%M'),
                       'color': horario.color,
                       'cruza_medianoche': horario.cruza_medianoche}
                      if horario else None),
            'entrada': _marca(entrada),
            'salida': _marca(salida),
            'exento': bool(ex and ex.vigente(fecha)),
            'estado': estado,
        })

    return Response({
        'fecha': fecha.isoformat(),
        'empresa': user.empresa.nombre if hasattr(user.empresa, 'nombre') else str(user.empresa),
        'areas': [{'id': a.pk, 'nombre': a.nombre}
                  for a in Area.objects.filter(pk__in=areas).order_by('nombre')],
        'resumen': resumen,
        'trabajadores': filas,
    })
'''

IMPORT_VIEJO = "from . import comunicados, legajo, onboarding, quiosco, views"
IMPORT_NUEVO = "from . import area, comunicados, legajo, onboarding, quiosco, views"

RUTA_ANCLA = "    path('companeros/', views.companeros, name='companeros'),"
RUTA_NUEVA = (
    "    path('companeros/', views.companeros, name='companeros'),\n"
    "\n"
    "    # Lo unico de la API que no es personal: lo que un supervisor ve de\n"
    "    # su area. Solo lectura.\n"
    "    path('area/asistencia/', area.asistencia_area, name='area_asistencia'),"
)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = os.path.expanduser(args.raiz.rstrip('/') or '.')
    nuevo_py = os.path.join(raiz, 'api/area.py')
    urls = os.path.join(raiz, 'api/urls.py')
    turnos = os.path.join(raiz, 'core/turnos.py')

    for r in (urls, turnos):
        if not os.path.exists(r):
            print('no encuentro %s' % r, file=sys.stderr)
            return 2

    with io.open(turnos, encoding='utf-8') as f:
        if 'class Resolutor' not in f.read():
            print('NO SE TOCA NADA. core/turnos.py no tiene Resolutor, que es '
                  'de donde sale si a alguien le tocaba trabajar.', file=sys.stderr)
            return 1

    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    plan = []
    if os.path.exists(nuevo_py):
        print('OK  api/area.py ya existe')
    else:
        plan.append(('crear', nuevo_py, AREA_PY))

    if 'area/asistencia/' in s:
        print('OK  la ruta ya esta en api/urls.py')
    else:
        if IMPORT_VIEJO not in s or RUTA_ANCLA not in s:
            print('NO SE TOCA NADA. api/urls.py no es como lo esperaba.',
                  file=sys.stderr)
            return 1
        plan.append(('editar', urls,
                     s.replace(IMPORT_VIEJO, IMPORT_NUEVO, 1)
                      .replace(RUTA_ANCLA, RUTA_NUEVA, 1)))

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

    print('')
    for accion, ruta, contenido in plan:
        if accion == 'editar':
            shutil.copy2(ruta, ruta + '.bak_area')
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
