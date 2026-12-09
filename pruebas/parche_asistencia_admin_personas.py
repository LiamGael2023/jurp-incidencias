#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alta de trabajadores, horarios y turnos desde NEXHYDRO.

Crea api/admin_personas.py y engancha sus rutas en api/urls.py.

QUE RESUELVE
    Hasta ahora, para dar de alta a un operario o cambiarle el turno habia
    que salir de NEXHYDRO e ir al panel de asistencia. Esto pone esa parte
    donde esta el resto del trabajo. El panel sigue existiendo: esto no lo
    sustituye, lo acompaña, porque asistencia es un producto y NEXHYDRO es
    uno de sus clientes.

POR QUE EL ALTA DEVUELVE UNA CLAVE
    En asistencia, Usuario ES la cuenta de login (tiene password, groups,
    is_superuser). Dar de alta a un trabajador y crearle el acceso es la
    misma operacion, no dos. Y con la app de PLUVIRA marcando asistencia,
    esa clave es justo lo que la persona teclea una vez para conectar su
    cuenta en el celular.

    La clave la genera el servidor y se devuelve UNA sola vez, en la
    respuesta del alta. No se guarda en claro, no se escribe en el log y no
    hay forma de volver a verla: si se pierde, se genera otra. Es el mismo
    trato que ya usa la pantalla de usuarios de NEXHYDRO.

CUATRO CUIDADOS
    1. QUE NADIE SE SALGA DE SU EMPRESA. Cada consulta filtra por empresa, y
       el detalle vuelve a filtrar al buscar por id -no basta con el id-.
       Un id que viene de fuera no prueba nada sobre a quien pertenece.

    2. QUE NADIE SE ASCIENDA. Un admin puede crear trabajadores, supervisores
       y otros admin, pero NO superadmin, y no puede editar ni desactivar a un
       superadmin. is_staff, is_superuser, empresa y password no se tocan
       nunca desde aqui: no estan en la lista de campos editables, asi que no
       hay forma de colarlos en el cuerpo de la peticion.

    3. QUE UN TURNO NO SE COMA LA BASE DE DATOS. Programar turnos es la unica
       operacion que escribe muchas filas de una vez (trabajadores x dias).
       Va limitada a 92 dias y 200 trabajadores por llamada, y dentro de una
       transaccion.

    4. QUE NO SE BORRE A NADIE. Desactivar, nunca borrar: las marcaciones de
       un trabajador son su historial laboral y cuelgan de su ficha.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


ADMIN_PY = '''"""Trabajadores, horarios y turnos administrados desde NEXHYDRO.

Es la cara de escritura de lo que ya hace el panel. El panel se queda.

TRES COSAS QUE ESTE FICHERO NO HACE NUNCA, Y CONVIENE QUE SIGA ASI:
  - No borra trabajadores. Los desactiva. Sus marcaciones son su historial.
  - No crea superadmin, ni toca a uno. Quien administra no se asciende.
  - No devuelve claves salvo en el momento de generarlas, y no las registra.
"""
import logging
from datetime import date, time, timedelta

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import get_random_string
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.models import Area, AsignacionTurno, Horario, Usuario

log = logging.getLogger(__name__)

MANDOS = (Usuario.ROL_ADMIN, Usuario.ROL_SUPERADMIN)

# Lo que un administrador puede repartir. SUPERADMIN no esta, a proposito.
ROLES_ASIGNABLES = (
    Usuario.ROL_TRABAJADOR,
    Usuario.ROL_SUPERVISOR,
    Usuario.ROL_ADMIN,
)

# Sin I, l, 1, O, 0: la clave se dicta por telefono a gente en campo.
ALFABETO_CLAVE = 'ABCDEFGHJKMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789'
LARGO_CLAVE = 10

# Programar turnos es lo unico que escribe muchas filas de golpe.
MAX_DIAS = 92
MAX_TRABAJADORES = 200


def _roles():
    """Los roles que se pueden repartir, con su nombre legible si lo hay."""
    nombres = dict(getattr(Usuario, 'ROL_CHOICES', None) or ())
    return [{'clave': r, 'nombre': nombres.get(r) or r.replace('_', ' ').capitalize()}
            for r in ROLES_ASIGNABLES]


def _puede(user):
    """¿Esta cuenta puede administrar personal?

    OJO CON QUE ESTO NO ES LO QUE PARECE cuando la llamada viene de NEXHYDRO.
    Ahi quien firma es la cuenta de servicio, no la persona: este rol es el de
    la cuenta de servicio, y la cabecera X-Actor -que solo vale para el log-
    no esta autenticada. Quien decide de verdad si Fulano puede dar de alta
    personal es NEXHYDRO, con su permiso EsGerencia, antes de llegar aqui.
    Esta comprobacion es el segundo cerrojo, no el primero.
    """
    return user.rol in MANDOS and user.empresa_id


def _quien(request):
    """Quien esta actuando al otro lado de NEXHYDRO.

    La cuenta de servicio firma la peticion, pero no es quien dio de alta al
    trabajador. Sin esto, la auditoria diria «svc_nexhydro» para todo.
    """
    fuera = (request.META.get('HTTP_X_ACTOR') or '').strip()[:120]
    return fuera or request.user.username


def _no(mensaje, codigo=status.HTTP_400_BAD_REQUEST):
    return Response({'mensaje': mensaje}, status=codigo)


def _prohibido():
    return _no('No tienes permiso para administrar personal.',
               status.HTTP_403_FORBIDDEN)


def _texto(datos, campo, largo, por_defecto=''):
    v = datos.get(campo, por_defecto)
    if v is None:
        v = ''
    return str(v).strip()[:largo]


def _entero(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Trabajadores
# ---------------------------------------------------------------------------
def _dict_persona(u):
    return {
        'id': u.pk,
        'username': u.username,
        'nombre': (u.get_full_name() or u.username).strip(),
        'first_name': u.first_name,
        'last_name': u.last_name,
        'email': u.email,
        'rol': u.rol,
        'documento': u.documento,
        'cargo': u.cargo,
        'celular': u.celular,
        'area': u.area_id,
        'area_nombre': u.area.nombre if u.area_id else '',
        'horario': u.horario_id,
        'horario_nombre': u.horario.nombre if u.horario_id else '',
        'fecha_ingreso': u.fecha_ingreso.isoformat() if u.fecha_ingreso else None,
        'saldo_vacaciones': u.saldo_vacaciones,
        'activo': u.is_active,
        'ultimo_acceso': u.last_login.isoformat() if u.last_login else None,
        'nunca_entro': u.last_login is None,
        'tiene_rostro': bool(u.foto_referencia),
    }


def _base_personas(request):
    return (Usuario.objects
            .filter(empresa_id=request.user.empresa_id)
            .exclude(rol=Usuario.ROL_SUPERADMIN)
            .select_related('area', 'horario'))


def _leer_persona(request, datos, usuario=None):
    """Valida lo que viene de fuera. Devuelve (campos, error).

    Solo salen de aqui los campos que se pueden escribir. empresa, password,
    is_staff, is_superuser y rostro_embedding no estan, asi que nadie los
    cuela metiendolos en el JSON.
    """
    campos = {}
    nuevo = usuario is None

    rol = _texto(datos, 'rol', 30, '' if not nuevo else Usuario.ROL_TRABAJADOR)
    if rol:
        if rol not in ROLES_ASIGNABLES:
            return None, 'Ese rol no se puede asignar desde aqui.'
        campos['rol'] = rol
    elif nuevo:
        campos['rol'] = Usuario.ROL_TRABAJADOR

    for campo, largo in (('first_name', 150), ('last_name', 150),
                         ('documento', 20), ('cargo', 120), ('celular', 30)):
        if campo in datos or nuevo:
            campos[campo] = _texto(datos, campo, largo,
                                   getattr(usuario, campo, '') if usuario else '')

    if 'email' in datos or nuevo:
        campos['email'] = _texto(datos, 'email', 254,
                                 usuario.email if usuario else '')

    if nuevo and not (campos.get('first_name') or campos.get('last_name')):
        return None, 'Escribe al menos el nombre o los apellidos.'

    # Area y horario: el id no basta, tienen que ser de la misma empresa.
    for campo, modelo in (('area', Area), ('horario', Horario)):
        if campo not in datos:
            continue
        valor = datos.get(campo)
        if valor in (None, '', 'null'):
            campos[campo + '_id'] = None
            continue
        pk = _entero(valor)
        if pk is None:
            return None, 'El %s no es valido.' % campo
        existe = modelo.objects.filter(
            pk=pk, empresa_id=request.user.empresa_id).exists()
        if not existe:
            return None, 'Ese %s no es de tu empresa.' % campo
        campos[campo + '_id'] = pk

    if 'fecha_ingreso' in datos:
        v = datos.get('fecha_ingreso')
        campos['fecha_ingreso'] = v if v not in ('', None, 'null') else None

    if 'saldo_vacaciones' in datos:
        n = _entero(datos.get('saldo_vacaciones'))
        if n is None or n < 0:
            return None, 'El saldo de vacaciones debe ser un numero de dias.'
        campos['saldo_vacaciones'] = n

    if 'activo' in datos:
        campos['is_active'] = bool(datos.get('activo'))

    return campos, None


def _username_libre(base):
    """Un usuario que no exista ya. Se intenta el propuesto y luego con sufijo."""
    base = (base or 'usuario').lower()
    limpio = ''.join(c for c in base if c.isalnum() or c in '._-')[:140] or 'usuario'
    if not Usuario.objects.filter(username=limpio).exists():
        return limpio
    for n in range(2, 100):
        intento = '%s%d' % (limpio, n)
        if not Usuario.objects.filter(username=intento).exists():
            return intento
    return '%s%s' % (limpio, get_random_string(4, '0123456789'))


@api_view(['GET', 'POST'])
def personas(request):
    if not _puede(request.user):
        return _prohibido()

    if request.method == 'GET':
        qs = _base_personas(request)
        if request.GET.get('activos') == '1':
            qs = qs.filter(is_active=True)
        area = _entero(request.GET.get('area'))
        if area:
            qs = qs.filter(area_id=area)
        texto = (request.GET.get('q') or '').strip()
        if texto:
            from django.db.models import Q
            qs = qs.filter(Q(first_name__icontains=texto) |
                           Q(last_name__icontains=texto) |
                           Q(username__icontains=texto) |
                           Q(documento__icontains=texto))
        qs = qs.order_by('last_name', 'first_name')[:500]
        return Response({
            'trabajadores': [_dict_persona(u) for u in qs],
            'areas': [{'id': a.pk, 'nombre': a.nombre}
                      for a in Area.objects.filter(
                          empresa_id=request.user.empresa_id).order_by('nombre')],
            'horarios': [_dict_horario(h) for h in Horario.objects.filter(
                empresa_id=request.user.empresa_id, activo=True).order_by('nombre')],
            'roles': _roles(),
        })

    datos = request.data or {}
    campos, error = _leer_persona(request, datos)
    if error:
        return _no(error)

    pedido = _texto(datos, 'username', 150)
    if pedido:
        # Si lo escribes tu, se respeta tal cual y se avisa si esta cogido.
        # Inventar una variante en silencio seria darle a la persona un
        # usuario distinto del que le dijiste por telefono.
        if Usuario.objects.filter(username__iexact=pedido).exists():
            return _no('El usuario «%s» ya existe. Prueba con otro.' % pedido)
        username = pedido
    else:
        username = _username_libre('%s%s' % (campos.get('first_name', '')[:1],
                                             campos.get('last_name', '').split(' ')[0]))

    clave = get_random_string(LARGO_CLAVE, ALFABETO_CLAVE)
    u = Usuario(username=username, empresa_id=request.user.empresa_id, **campos)
    u.set_password(clave)
    u.is_staff = False
    u.is_superuser = False
    u.save()

    log.info('trabajador dado de alta: %s (%s) por %s',
             u.username, u.pk, _quien(request))
    salida = _dict_persona(u)
    # La unica vez que esta clave existe en texto. No va al log.
    salida['clave'] = clave
    return Response(salida, status=status.HTTP_201_CREATED)


@api_view(['GET', 'PATCH', 'DELETE'])
def persona(request, pk):
    if not _puede(request.user):
        return _prohibido()
    u = get_object_or_404(_base_personas(request), pk=pk)

    if request.method == 'GET':
        return Response(_dict_persona(u))

    if request.method == 'DELETE':
        if u.pk == request.user.pk:
            return _no('No puedes desactivarte a ti mismo.')
        u.is_active = False
        u.save(update_fields=['is_active'])
        log.info('trabajador desactivado: %s (%s) por %s',
                 u.username, u.pk, _quien(request))
        return Response(_dict_persona(u))

    campos, error = _leer_persona(request, request.data or {}, usuario=u)
    if error:
        return _no(error)
    if campos.get('is_active') is False and u.pk == request.user.pk:
        return _no('No puedes desactivarte a ti mismo.')
    for campo, valor in campos.items():
        setattr(u, campo, valor)
    u.save()
    log.info('trabajador editado: %s (%s) por %s',
             u.username, u.pk, _quien(request))
    return Response(_dict_persona(u))


@api_view(['POST'])
def clave(request, pk):
    """Genera una clave nueva y la devuelve una sola vez."""
    if not _puede(request.user):
        return _prohibido()
    u = get_object_or_404(_base_personas(request), pk=pk)
    nueva = get_random_string(LARGO_CLAVE, ALFABETO_CLAVE)
    u.set_password(nueva)
    u.save(update_fields=['password'])
    log.info('clave regenerada para %s (%s) por %s',
             u.username, u.pk, _quien(request))
    return Response({'id': u.pk, 'username': u.username, 'clave': nueva})


# ---------------------------------------------------------------------------
# Horarios
# ---------------------------------------------------------------------------
def _dict_horario(h):
    return {
        'id': h.pk,
        'nombre': h.nombre,
        'codigo': h.codigo,
        'color': h.color,
        'dias': h.dias or [],
        'hora_entrada': h.hora_entrada.strftime('%H:%M') if h.hora_entrada else None,
        'hora_salida': h.hora_salida.strftime('%H:%M') if h.hora_salida else None,
        'tolerancia_min': h.tolerancia_min,
        'entrada_antes_min': h.entrada_antes_min,
        'entrada_despues_min': h.entrada_despues_min,
        'salida_antes_min': h.salida_antes_min,
        'salida_despues_min': h.salida_despues_min,
        'activo': h.activo,
    }


VENTANAS = ('tolerancia_min', 'entrada_antes_min', 'entrada_despues_min',
            'salida_antes_min', 'salida_despues_min')


def _leer_horario(datos, horario=None):
    campos = {}
    nuevo = horario is None

    if 'nombre' in datos or nuevo:
        nombre = _texto(datos, 'nombre', 120, horario.nombre if horario else '')
        if not nombre:
            return None, 'El horario necesita un nombre.'
        campos['nombre'] = nombre

    for campo, largo in (('codigo', 20), ('color', 20)):
        if campo in datos or nuevo:
            campos[campo] = _texto(datos, campo, largo,
                                   getattr(horario, campo, '') if horario else '')

    for campo in ('hora_entrada', 'hora_salida'):
        if campo in datos or nuevo:
            v = _texto(datos, campo, 5)
            if not v:
                return None, 'Faltan la hora de entrada y la de salida.'
            partes = v.split(':')
            if len(partes) != 2 or not all(p.isdigit() for p in partes):
                return None, 'Las horas se escriben como HH:MM.'
            hh, mm = int(partes[0]), int(partes[1])
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                return None, 'Esa hora no existe.'
            campos[campo] = time(hh, mm)

    if 'dias' in datos or nuevo:
        dias = datos.get('dias')
        if dias is None:
            dias = horario.dias if horario else []
        if not isinstance(dias, list):
            return None, 'Los dias laborables deben ser una lista.'
        limpios = sorted({d for d in (_entero(x) for x in dias)
                          if d is not None and 0 <= d <= 6})
        if not limpios:
            return None, 'Marca al menos un dia laborable.'
        campos['dias'] = limpios

    for campo in VENTANAS:
        if campo in datos:
            n = _entero(datos.get(campo))
            if n is None or n < 0 or n > 1440:
                return None, 'Los minutos de «%s» deben ir entre 0 y 1440.' % campo
            campos[campo] = n

    if 'activo' in datos:
        campos['activo'] = bool(datos.get('activo'))

    return campos, None


@api_view(['GET', 'POST'])
def horarios(request):
    if not _puede(request.user):
        return _prohibido()

    if request.method == 'GET':
        qs = Horario.objects.filter(empresa_id=request.user.empresa_id)
        if request.GET.get('activos') == '1':
            qs = qs.filter(activo=True)
        return Response({'horarios': [_dict_horario(h) for h in qs.order_by('nombre')]})

    campos, error = _leer_horario(request.data or {})
    if error:
        return _no(error)
    h = Horario.objects.create(empresa_id=request.user.empresa_id, **campos)
    log.info('horario creado: %s (%s) por %s', h.nombre, h.pk, _quien(request))
    return Response(_dict_horario(h), status=status.HTTP_201_CREATED)


@api_view(['PATCH', 'DELETE'])
def horario(request, pk):
    if not _puede(request.user):
        return _prohibido()
    h = get_object_or_404(Horario, pk=pk, empresa_id=request.user.empresa_id)

    if request.method == 'DELETE':
        # Desactivar, no borrar: hay marcaciones y turnos colgando de el.
        h.activo = False
        h.save(update_fields=['activo'])
        log.info('horario desactivado: %s (%s) por %s', h.nombre, h.pk, _quien(request))
        return Response(_dict_horario(h))

    campos, error = _leer_horario(request.data or {}, horario=h)
    if error:
        return _no(error)
    for campo, valor in campos.items():
        setattr(h, campo, valor)
    h.save()
    log.info('horario editado: %s (%s) por %s', h.nombre, h.pk, _quien(request))
    return Response(_dict_horario(h))


# ---------------------------------------------------------------------------
# Turnos
# ---------------------------------------------------------------------------
def _fecha(texto):
    try:
        a, m, d = (int(x) for x in str(texto).split('-'))
        return date(a, m, d)
    except (ValueError, TypeError):
        return None


@api_view(['GET', 'POST'])
def turnos(request):
    """Programacion de turnos de un rango de fechas.

    GET  ?desde=&hasta=&area=   lo programado, mas el horario fijo de cada uno
    POST                        programa, da descanso o limpia un rango

    El horario fijo del trabajador es lo que rige cuando no hay asignacion;
    una asignacion lo pisa, y una asignacion con horario vacio es descanso.
    Por eso «limpiar» (borrar las filas) y «descanso» (fila con horario
    vacio) son cosas distintas y las dos hacen falta.
    """
    if not _puede(request.user):
        return _prohibido()
    empresa = request.user.empresa_id

    if request.method == 'GET':
        desde = _fecha(request.GET.get('desde'))
        hasta = _fecha(request.GET.get('hasta'))
        if not desde or not hasta or hasta < desde:
            return _no('Indica «desde» y «hasta» como AAAA-MM-DD.')
        if (hasta - desde).days + 1 > MAX_DIAS:
            return _no('El rango no puede pasar de %d dias.' % MAX_DIAS)

        gente = _base_personas(request).filter(is_active=True)
        area = _entero(request.GET.get('area'))
        if area:
            gente = gente.filter(area_id=area)
        gente = list(gente.order_by('last_name', 'first_name')[:MAX_TRABAJADORES])

        asignaciones = (AsignacionTurno.objects
                        .filter(empresa_id=empresa, fecha__gte=desde, fecha__lte=hasta,
                                trabajador__in=gente)
                        .values('trabajador_id', 'fecha', 'horario_id'))
        return Response({
            'desde': desde.isoformat(),
            'hasta': hasta.isoformat(),
            'trabajadores': [{
                'id': u.pk,
                'nombre': (u.get_full_name() or u.username).strip(),
                'area_nombre': u.area.nombre if u.area_id else '',
                'horario_fijo': u.horario_id,
            } for u in gente],
            'horarios': [_dict_horario(h) for h in Horario.objects.filter(
                empresa_id=empresa, activo=True).order_by('nombre')],
            'asignaciones': [{
                'trabajador': a['trabajador_id'],
                'fecha': a['fecha'].isoformat(),
                'horario': a['horario_id'],
            } for a in asignaciones],
        })

    datos = request.data or {}
    desde = _fecha(datos.get('desde'))
    hasta = _fecha(datos.get('hasta'))
    if not desde or not hasta or hasta < desde:
        return _no('Indica «desde» y «hasta» como AAAA-MM-DD.')
    dias_rango = (hasta - desde).days + 1
    if dias_rango > MAX_DIAS:
        return _no('No se pueden programar mas de %d dias de una vez.' % MAX_DIAS)

    ids = datos.get('trabajadores') or []
    if not isinstance(ids, list) or not ids:
        return _no('Elige al menos un trabajador.')
    if len(ids) > MAX_TRABAJADORES:
        return _no('No se pueden programar mas de %d trabajadores de una vez.'
                   % MAX_TRABAJADORES)
    # El id no basta: tienen que ser de la misma empresa.
    gente = list(_base_personas(request).filter(pk__in=ids))
    if len(gente) != len(set(ids)):
        return _no('Alguno de esos trabajadores no es de tu empresa.')

    accion = _texto(datos, 'accion', 20, 'turno')
    if accion not in ('turno', 'descanso', 'limpiar'):
        return _no('La accion debe ser «turno», «descanso» o «limpiar».')

    horario_id = None
    if accion == 'turno':
        horario_id = _entero(datos.get('horario'))
        if horario_id is None:
            return _no('Elige el horario del turno.')
        if not Horario.objects.filter(pk=horario_id, empresa_id=empresa).exists():
            return _no('Ese horario no es de tu empresa.')

    # Dias de la semana a los que aplica (0 = lunes). Vacio = todos.
    semana = datos.get('dias')
    if semana is not None:
        if not isinstance(semana, list):
            return _no('Los dias de la semana deben ser una lista.')
        semana = {d for d in (_entero(x) for x in semana)
                  if d is not None and 0 <= d <= 6}
    fechas = []
    for n in range(dias_rango):
        f = desde + timedelta(days=n)
        if semana and f.weekday() not in semana:
            continue
        fechas.append(f)
    if not fechas:
        return _no('Ese rango no tiene ningun dia de los que marcaste.')

    with transaction.atomic():
        if accion == 'limpiar':
            borradas, _ = (AsignacionTurno.objects
                           .filter(empresa_id=empresa, trabajador__in=gente,
                                   fecha__in=fechas)
                           .delete())
            log.info('turnos limpiados: %d filas, %d personas, %s..%s por %s',
                     borradas, len(gente), desde, hasta, _quien(request))
            return Response({'escritas': 0, 'borradas': borradas})

        # Tres consultas, no una por celda. Un update_or_create dentro de dos
        # bucles son dos consultas por cada combinacion de persona y dia: con
        # los topes de arriba, 200 x 92 x 2 = 36.800 consultas en una sola
        # peticion. Se lee lo que ya hay de una vez, se crea en bloque lo que
        # falta y se actualiza en bloque lo que cambia.
        ya = {(a.trabajador_id, a.fecha): a
              for a in AsignacionTurno.objects.filter(
                  empresa_id=empresa, trabajador__in=gente, fecha__in=fechas)}

        nuevas, cambiar = [], []
        for u in gente:
            for f in fechas:
                hay = ya.get((u.pk, f))
                if hay is None:
                    nuevas.append(AsignacionTurno(
                        empresa_id=empresa, trabajador=u, fecha=f,
                        horario_id=horario_id, asignado_por=request.user))
                elif hay.horario_id != horario_id:
                    cambiar.append(hay.pk)

        if nuevas:
            AsignacionTurno.objects.bulk_create(nuevas, batch_size=500)
        if cambiar:
            # `actualizado` se pone a mano: un .update() no dispara auto_now,
            # y un campo de auditoria con la fecha vieja miente.
            AsignacionTurno.objects.filter(pk__in=cambiar).update(
                horario_id=horario_id, asignado_por=request.user,
                actualizado=timezone.now())
        escritas = len(nuevas) + len(cambiar)

    log.info('turnos programados: %d filas, %d personas, %s..%s, accion %s por %s',
             escritas, len(gente), desde, hasta, accion, _quien(request))
    return Response({'escritas': escritas, 'borradas': 0})
'''

IMPORT_VIEJO = ("from . import (admin_zonas, area, comunicados, legajo, onboarding,\n"
                "               quiosco, views)")
IMPORT_NUEVO = ("from . import (admin_personas, admin_zonas, area, comunicados, legajo,\n"
                "               onboarding, quiosco, views)")

ANCLA = "    path('admin/trabajadores/', admin_zonas.trabajadores, name='admin_trabajadores'),"
NUEVAS = """    path('admin/trabajadores/', admin_zonas.trabajadores, name='admin_trabajadores'),

    # Alta de personal, horarios y turnos desde NEXHYDRO. El panel sigue
    # estando: esto no lo sustituye, lo acompaña.
    path('admin/personas/', admin_personas.personas, name='admin_personas'),
    path('admin/personas/<int:pk>/', admin_personas.persona, name='admin_persona'),
    path('admin/personas/<int:pk>/clave/', admin_personas.clave, name='admin_persona_clave'),
    path('admin/horarios/', admin_personas.horarios, name='admin_horarios'),
    path('admin/horarios/<int:pk>/', admin_personas.horario, name='admin_horario'),
    path('admin/turnos/', admin_personas.turnos, name='admin_turnos'),"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = os.path.expanduser(args.raiz.rstrip('/') or '.')
    nuevo_py = os.path.join(raiz, 'api/admin_personas.py')
    urls = os.path.join(raiz, 'api/urls.py')

    if not os.path.exists(urls):
        print('no encuentro %s' % urls, file=sys.stderr)
        return 2

    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    if 'admin_zonas' not in s:
        print('NO SE TOCA NADA. Faltan las rutas de zonas: aplica antes '
              'parche_asistencia_admin_zonas.py', file=sys.stderr)
        return 1

    plan = []
    if os.path.exists(nuevo_py):
        print('OK  api/admin_personas.py ya existe')
    else:
        plan.append(('crear', nuevo_py, ADMIN_PY))

    if 'admin_personas' in s:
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

    # Un urls.py roto tumba la API entera, no una pantalla. Antes de escribir,
    # que al menos sea Python valido. Esto NO prueba que Django arranque: los
    # fallos de import no se ven aqui.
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
            shutil.copy2(ruta, ruta + '.bak_personas')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora:')
    print('')
    print('    cd %s' % raiz)
    print('    sudo docker compose up -d --build')
    print('')
    print('Si la API se cae, el urls.py de antes esta en:')
    print('    %s.bak_personas' % urls)
    return 0


if __name__ == '__main__':
    sys.exit(main())
