#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Marcar desde PLUVIRA con la sesion de NEXHYDRO, sin segunda clave.

QUE RESUELVE
    Hasta ahora, para marcar desde PLUVIRA la persona tenia que conectar una
    cuenta de asistencia -usuario y clave propios-. Dos cuentas para la misma
    persona. Esto permite que marque con la que ya usa para entrar a la web y
    a PLUVIRA: una sola.

LO QUE ESTO SIGNIFICA, DICHO SIN ADORNOS
    Asistencia deja de comprobar quien marco. Lo dice NEXHYDRO con su cuenta
    de servicio, y asistencia lo da por bueno. Quien tenga ese token puede
    fabricar la asistencia de cualquiera.

    Dos cosas lo hacen menos grave de lo que suena:

      - Ese token ya podia crear trabajadores y regenerar claves (parche
        anterior). Quien lo tuviera ya podia crear un usuario y marcar como
        el. Lo que se amplia es menos de lo que parece.

      - Marcacion lleva `huella` y `huella_anterior`: una cadena de hashes.
        Una marca falsa se puede crear, pero el historial no se puede
        reescribir despues sin romper la cadena.

    Lo que NO hay es un campo donde anotar «esta marca entro por el proxy».
    Se deja en el log de la aplicacion. La solucion buena es un campo
    `origen` en Marcacion, que es una migracion de diez lineas; no se hace
    aqui porque tocar el esquema de la base de asistencia a las dos de la
    manana, sin poder probarlo, es exactamente como se rompen las cosas.

LO QUE NO SE TOCA, Y ES LO IMPORTANTE
    Ni una linea de la validacion. Zona, horario, precision, foto, deteccion
    de vida, antiduplicado: todo sigue en `registrar_marcacion`, que es a
    donde entra esto. La unica diferencia con la app de asistencia suelta es
    QUIEN va en el primer argumento.

    Si manana cambia una regla, cambia en un sitio y vale para los dos
    caminos. Copiar esa logica aqui habria sido la forma segura de que un dia
    la app y el panel discreparan sobre si una marca vale.

POR QUE EL QUIOSCO NO SERVIA
    Se penso reusar `quiosco/marcar/`, que ya marca en nombre de otro. No
    vale: identifica por DNI y PIN -los operarios de campo no tienen DNI
    cargado-, y un Quiosco esta atado a una zona fija, mientras que esta
    gente se mueve. Pasar un `quiosco` en DatosMarca ademas podria hacer que
    la validacion de zona use la del quiosco en vez de las del trabajador, y
    eso romperia el piloto sin que nadie lo viera.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


MARCAR_PY = '''"""Marcar, consultar perfil e historial en nombre de un trabajador.

Para NEXHYDRO, que autentica a la persona con su sesion de PLUVIRA y luego
pide aqui la operacion. Asistencia no ve a la persona: ve la cuenta de
servicio diciendo de quien es la marca.

TRES REGLAS QUE NO HAY QUE AFLOJAR:

  1. El trabajador se busca SIEMPRE dentro de la empresa de quien llama, y
     ademas activo. Un nombre de usuario que viene de fuera no prueba nada.

  2. No se duplica ni una linea de validacion. Todo entra por
     `registrar_marcacion`, igual que la app de asistencia suelta.

  3. Queda escrito en el log quien marco y por quien. Es la unica traza que
     hay hasta que Marcacion tenga un campo de origen.
"""
import logging

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.models import Usuario
from core.services import (DatosMarca, Rechazo, registrar_marcacion,
                           verificar_dispositivo)

from . import views as vistas_app
from .serializers import MarcacionSerializer, MarcarSerializer

log = logging.getLogger(__name__)

MANDOS = (Usuario.ROL_ADMIN, Usuario.ROL_SUPERADMIN)


def _puede(user):
    """Si la cuenta que llama puede operar en nombre de otros.

    Es la cuenta de servicio de NEXHYDRO. Quien decide si la PERSONA de
    detras puede marcar es NEXHYDRO, antes de llegar aqui: alli se sabe quien
    inicio sesion y aqui no.
    """
    return user.rol in MANDOS and user.empresa_id


def _trabajador(request):
    """A quien pertenece esta operacion. De la empresa de quien llama.

    Se acepta `trabajador` como nombre de usuario o como id. El emparejamiento
    de NEXHYDRO con asistencia es por nombre de usuario, que es lo que deja
    igual el importador al dar de alta.
    """
    quien = str(request.data.get('trabajador')
                or request.GET.get('trabajador') or '').strip()
    if not quien:
        return None, Response(
            {'ok': False, 'mensaje': 'Falta indicar el trabajador.'},
            status=status.HTTP_400_BAD_REQUEST)

    base = Usuario.objects.filter(empresa_id=request.user.empresa_id,
                                  is_active=True)
    u = (base.filter(pk=int(quien)).first() if quien.isdigit()
         else base.filter(username__iexact=quien).first())
    if u is None:
        return None, Response(
            {'ok': False, 'codigo': 'SIN_FICHA',
             'mensaje': 'Esta persona no tiene ficha de asistencia activa. '
                        'Pide a administracion que la de de alta.'},
            status=status.HTTP_404_NOT_FOUND)
    return u, None


@api_view(['GET'])
def perfil(request):
    """El mismo perfil que ve la app de asistencia, para otro trabajador."""
    if not _puede(request.user):
        return Response({'mensaje': 'Sin permiso.'}, status=status.HTTP_403_FORBIDDEN)
    u, error = _trabajador(request)
    if error:
        return error
    # La misma funcion que usa /api/perfil/: zonas, reglas de la empresa,
    # turno de hoy y marcas recientes. Sin copiar nada.
    return Response(vistas_app._perfil(request, u))


@api_view(['POST'])
def marcar(request):
    if not _puede(request.user):
        return Response({'mensaje': 'Sin permiso.'}, status=status.HTTP_403_FORBIDDEN)
    u, error = _trabajador(request)
    if error:
        return error

    ser = MarcarSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    v = ser.validated_data

    try:
        disp = verificar_dispositivo(u, *vistas_app._device(request, request.data))
    except Rechazo as r:
        return Response({'ok': False, 'codigo': r.codigo, 'mensaje': r.mensaje},
                        status=status.HTTP_403_FORBIDDEN)

    try:
        res = registrar_marcacion(u, DatosMarca(
            tipo=v['tipo'], lat=v.get('lat'), lng=v.get('lng'),
            precision=v.get('precision'),
            ubicacion_simulada=v.get('ubicacion_simulada', False),
            fecha_hora_dispositivo=v.get('fecha_hora_dispositivo'),
            offline=v.get('offline', False),
            client_uuid=str(v['client_uuid']) if v.get('client_uuid') else None,
            foto=v.get('foto'), foto_reto=v.get('foto_reto'), dispositivo=disp,
        ))
    except ValueError:
        return Response({'ok': False, 'mensaje': 'Identificador de marca no valido.'},
                        status=status.HTTP_400_BAD_REQUEST)

    # La unica traza de que esto entro por el proxy y no desde la app de
    # asistencia. Hasta que Marcacion tenga un campo de origen, esto es lo
    # que hay; por eso dice tambien el estado y el dispositivo.
    log.info('marcacion por proxy: trabajador=%s tipo=%s estado=%s '
             'dispositivo=%s firmada_por=%s',
             u.username, v['tipo'], res.marcacion.estado,
             getattr(disp, 'pk', None), request.user.username)

    return Response({
        'ok': res.ok,
        'estado': res.marcacion.estado,
        'codigo': res.codigo,
        'mensaje': res.mensaje,
        'observaciones': res.observaciones,
        'marcacion': MarcacionSerializer(res.marcacion,
                                         context={'request': request}).data,
    }, status=status.HTTP_201_CREATED if res.ok
       else status.HTTP_422_UNPROCESSABLE_ENTITY)


@api_view(['GET'])
def marcaciones(request):
    """El historial de un trabajador. Mismo formato que /api/marcaciones/."""
    from datetime import timedelta

    from django.utils import timezone
    from django.utils.dateparse import parse_date

    from core.models import Marcacion

    if not _puede(request.user):
        return Response({'mensaje': 'Sin permiso.'}, status=status.HTTP_403_FORBIDDEN)
    u, error = _trabajador(request)
    if error:
        return error

    hoy = timezone.localdate()
    desde = parse_date(request.GET.get('desde') or '') or hoy - timedelta(days=30)
    hasta = parse_date(request.GET.get('hasta') or '') or hoy
    qs = (Marcacion.objects
          .filter(trabajador=u, fecha__range=(desde, hasta))
          .order_by('-fecha_hora')[:300])
    return Response(MarcacionSerializer(qs, many=True,
                                        context={'request': request}).data)
'''

IMPORT_VIEJO = ("from . import (admin_personas, admin_zonas, area, comunicados, legajo,\n"
                "               onboarding, quiosco, views)")
IMPORT_NUEVO = ("from . import (admin_marcar, admin_personas, admin_zonas, area,\n"
                "               comunicados, legajo, onboarding, quiosco, views)")

ANCLA = "    path('admin/turnos/', admin_personas.turnos, name='admin_turnos'),"
NUEVAS = ANCLA + """

    # Marcar con la sesion de NEXHYDRO, sin segunda clave. Entra por
    # `registrar_marcacion`, igual que la app suelta: la unica diferencia es
    # quien va en el primer argumento.
    path('admin/marcar/', admin_marcar.marcar, name='admin_marcar'),
    path('admin/marcar/perfil/', admin_marcar.perfil, name='admin_marcar_perfil'),
    path('admin/marcar/historial/', admin_marcar.marcaciones,
         name='admin_marcar_historial'),"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = os.path.expanduser(args.raiz.rstrip('/') or '.')
    nuevo_py = os.path.join(raiz, 'api/admin_marcar.py')
    urls = os.path.join(raiz, 'api/urls.py')

    if not os.path.exists(urls):
        print('no encuentro %s' % urls, file=sys.stderr)
        return 2

    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    if 'admin_personas' not in s:
        print('NO SE TOCA NADA. Faltan las rutas de personal: aplica antes '
              'parche_asistencia_admin_personas.py', file=sys.stderr)
        return 1

    plan = []
    if os.path.exists(nuevo_py):
        print('OK  api/admin_marcar.py ya existe')
    else:
        plan.append(('crear', nuevo_py, MARCAR_PY))

    if 'admin_marcar' in s:
        print('OK  las rutas ya estan en api/urls.py')
    elif IMPORT_VIEJO not in s or s.count(ANCLA) != 1:
        print('NO SE TOCA NADA. api/urls.py no es como lo esperaba.', file=sys.stderr)
        print('  import esperado: %s' % ('SI' if IMPORT_VIEJO in s else 'NO'),
              file=sys.stderr)
        print('  ancla encontrada %d vez/veces (se esperaba 1)' % s.count(ANCLA),
              file=sys.stderr)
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
            shutil.copy2(ruta, ruta + '.bak_marcar')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora:')
    print('')
    print('    cd %s && sudo docker compose up -d --build && sleep 6' % raiz)
    print("    curl -s -o /dev/null -w 'marcar: %{http_code}\\n' \\")
    print('      https://asistencia.jriegopresurizado.org.pe/api/admin/marcar/perfil/')
    print('')
    print('401 es la respuesta buena.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
