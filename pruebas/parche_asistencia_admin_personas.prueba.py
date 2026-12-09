#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prueba de la validacion de api/admin_personas.py, sin Django ni base de datos.

QUE PRUEBA Y QUE NO
    Prueba lo unico que se puede probar sin levantar nada: que los datos que
    llegan de fuera se filtran como deben. Ahi es donde vive la seguridad de
    este endpoint -que nadie se ascienda a superadmin, que nadie use el area
    de otra empresa, que un horario con horas imposibles no entre-.

    NO prueba que Django arranque, ni que las consultas sean correctas, ni
    que las rutas respondan. Eso solo lo dice el contenedor levantandose.
    Anoche aprendimos que compilar no es arrancar.

    Se ejecuta tal cual:  python3 parche_asistencia_admin_personas.prueba.py
"""
from __future__ import print_function

import datetime
import os
import re
import sys
import types


# ---------------------------------------------------------------------------
# Doble de Django y DRF: lo justo para que el modulo se pueda importar
# ---------------------------------------------------------------------------
class _Consulta(object):
    """Un queryset de mentira al que se le dice de antemano que existe."""

    def __init__(self, existentes):
        self.existentes = existentes

    def filter(self, **kw):
        pk = kw.get('pk')
        empresa = kw.get('empresa_id')
        return _Consulta([(pk, empresa)] if (pk, empresa) in self.existentes else [])

    def exists(self):
        return bool(self.existentes)


class _Modelo(object):
    def __init__(self, existentes=()):
        self.objects = _Consulta(list(existentes))


def _montar_stubs():
    def modulo(nombre, **cosas):
        m = types.ModuleType(nombre)
        for k, v in cosas.items():
            setattr(m, k, v)
        sys.modules[nombre] = m
        return m

    class _Atomic(object):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    modulo('django')
    modulo('django.db', transaction=types.SimpleNamespace(atomic=lambda *a, **k: _Atomic()))
    modulo('django.db.models', Q=lambda **kw: kw)
    modulo('django.shortcuts', get_object_or_404=lambda *a, **k: None)
    modulo('django.utils')
    modulo('django.utils.timezone', now=lambda: datetime.datetime(2026, 12, 9, 1, 0))
    modulo('django.utils.crypto',
           get_random_string=lambda n, alf: (alf * n)[:n])
    modulo('rest_framework', status=types.SimpleNamespace(
        HTTP_400_BAD_REQUEST=400, HTTP_403_FORBIDDEN=403, HTTP_201_CREATED=201))
    modulo('rest_framework.status', HTTP_400_BAD_REQUEST=400,
           HTTP_403_FORBIDDEN=403, HTTP_201_CREATED=201)
    modulo('rest_framework.decorators', api_view=lambda m: (lambda f: f))
    modulo('rest_framework.response', Response=lambda *a, **k: (a, k))

    class Usuario(object):
        ROL_ADMIN = 'admin'
        ROL_SUPERADMIN = 'superadmin'
        ROL_SUPERVISOR = 'supervisor'
        ROL_TRABAJADOR = 'trabajador'
        objects = _Consulta([])

    # Area 7 y horario 3 son de la empresa 1. Nada mas existe.
    modulo('core')
    modulo('core.models',
           Usuario=Usuario,
           Area=_Modelo([(7, 1)]),
           Horario=_Modelo([(3, 1)]),
           AsignacionTurno=_Modelo())


def _cargar_modulo():
    aqui = os.path.dirname(os.path.abspath(__file__))
    ruta = os.path.join(aqui, 'parche_asistencia_admin_personas.py')
    with open(ruta, encoding='utf-8') as f:
        src = f.read()
    m = re.search(r"ADMIN_PY = '''(.*?)'''", src, re.S)
    if not m:
        raise SystemExit('no encuentro ADMIN_PY en el parche')
    mod = types.ModuleType('admin_personas')
    exec(compile(m.group(1), 'api/admin_personas.py', 'exec'), mod.__dict__)
    return mod


# ---------------------------------------------------------------------------
# Comprobaciones
# ---------------------------------------------------------------------------
FALLOS = []


def comprobar(titulo, condicion, detalle=''):
    if condicion:
        print('  ok   %s' % titulo)
    else:
        print('  FALLA %s %s' % (titulo, detalle))
        FALLOS.append(titulo)


class Peticion(object):
    """Lo minimo que miran las funciones de lectura."""

    def __init__(self, empresa=1, datos=None, actor=''):
        self.user = types.SimpleNamespace(empresa_id=empresa, rol='admin',
                                          username='svc_nexhydro', pk=99)
        self.data = datos or {}
        self.META = {'HTTP_X_ACTOR': actor} if actor else {}


def main():
    _montar_stubs()
    M = _cargar_modulo()
    pet = Peticion()

    print('\nQUIEN PUEDE Y QUIEN NO')
    comprobar('admin puede', M._puede(pet.user))
    comprobar('sin empresa no puede',
              not M._puede(types.SimpleNamespace(rol='admin', empresa_id=None)))
    comprobar('un supervisor no administra personal',
              not M._puede(types.SimpleNamespace(rol='supervisor', empresa_id=1)))
    comprobar('X-Actor manda en la auditoria',
              M._quien(Peticion(actor='cherrera')) == 'cherrera')
    comprobar('sin X-Actor queda la cuenta de servicio',
              M._quien(pet) == 'svc_nexhydro')

    print('\nNADIE SE ASCIENDE')
    _, e = M._leer_persona(pet, {'first_name': 'Ana', 'rol': 'superadmin'})
    comprobar('no se puede crear un superadmin', e is not None, '-> %s' % e)
    c, e = M._leer_persona(pet, {'first_name': 'Ana', 'rol': 'supervisor'})
    comprobar('un supervisor si', e is None and c['rol'] == 'supervisor')
    c, e = M._leer_persona(pet, {'first_name': 'Ana'})
    comprobar('por defecto, trabajador', e is None and c['rol'] == 'trabajador')
    c, _ = M._leer_persona(pet, {'first_name': 'Ana', 'is_superuser': True,
                                 'is_staff': True, 'empresa': 2, 'password': 'x'})
    comprobar('is_superuser no se cuela', 'is_superuser' not in c)
    comprobar('is_staff no se cuela', 'is_staff' not in c)
    comprobar('empresa no se cuela', 'empresa' not in c and 'empresa_id' not in c)
    comprobar('password no se cuela', 'password' not in c)

    print('\nNADIE USA LO DE OTRA EMPRESA')
    _, e = M._leer_persona(pet, {'first_name': 'Ana', 'area': 999})
    comprobar('un area de otra empresa se rechaza', e is not None, '-> %s' % e)
    c, e = M._leer_persona(pet, {'first_name': 'Ana', 'area': 7})
    comprobar('el area propia pasa', e is None and c['area_id'] == 7)
    _, e = M._leer_persona(pet, {'first_name': 'Ana', 'horario': 999})
    comprobar('un horario de otra empresa se rechaza', e is not None)
    c, e = M._leer_persona(pet, {'first_name': 'Ana', 'horario': None})
    comprobar('horario vacio = sin horario fijo', e is None and c['horario_id'] is None)

    print('\nDATOS QUE NO TIENEN SENTIDO')
    _, e = M._leer_persona(pet, {'first_name': '', 'last_name': ''})
    comprobar('alguien sin nombre no entra', e is not None, '-> %s' % e)
    _, e = M._leer_persona(pet, {'first_name': 'Ana', 'saldo_vacaciones': -3})
    comprobar('vacaciones negativas no', e is not None)
    c, _ = M._leer_persona(pet, {'first_name': 'A' * 500})
    comprobar('un nombre larguisimo se recorta', len(c['first_name']) == 150)

    print('\nHORARIOS')
    base = {'nombre': 'Campo', 'hora_entrada': '07:00', 'hora_salida': '15:00',
            'dias': [0, 1, 2, 3, 4]}
    c, e = M._leer_horario(dict(base))
    comprobar('un horario normal pasa', e is None)
    comprobar('la hora se guarda como hora, no como texto',
              isinstance(c['hora_entrada'], datetime.time)
              and c['hora_entrada'].hour == 7)
    _, e = M._leer_horario(dict(base, hora_entrada='25:00'))
    comprobar('las 25:00 no existen', e is not None, '-> %s' % e)
    _, e = M._leer_horario(dict(base, hora_entrada='7h'))
    comprobar('«7h» no es una hora', e is not None)
    _, e = M._leer_horario(dict(base, dias=[]))
    comprobar('un horario sin dias no', e is not None)
    c, e = M._leer_horario(dict(base, dias=[3, 1, 1, 9, 0, -2]))
    comprobar('los dias se limpian y ordenan',
              e is None and c['dias'] == [0, 1, 3], '-> %s' % c.get('dias'))
    _, e = M._leer_horario(dict(base, tolerancia_min=5000))
    comprobar('una tolerancia de 5000 minutos no', e is not None)
    c, e = M._leer_horario(dict(base, tolerancia_min=0))
    comprobar('tolerancia cero si', e is None and c['tolerancia_min'] == 0)
    _, e = M._leer_horario({'hora_entrada': '07:00', 'hora_salida': '15:00',
                            'dias': [0]})
    comprobar('un horario sin nombre no', e is not None)

    print('\nFECHAS')
    comprobar('fecha normal', M._fecha('2026-12-09') == datetime.date(2026, 12, 9))
    comprobar('mes 13 no existe', M._fecha('2026-13-01') is None)
    comprobar('texto que no es fecha', M._fecha('manana') is None)
    comprobar('vacio', M._fecha('') is None and M._fecha(None) is None)

    print('\nLOS TOPES DE TURNOS ESTAN PUESTOS')
    comprobar('tope de dias razonable', 0 < M.MAX_DIAS <= 366,
              '-> %s' % M.MAX_DIAS)
    comprobar('tope de trabajadores razonable', 0 < M.MAX_TRABAJADORES <= 1000,
              '-> %s' % M.MAX_TRABAJADORES)

    print('\nLA CLAVE')
    comprobar('sin caracteres que se confunden al dictarla',
              not (set('Il1O0') & set(M.ALFABETO_CLAVE)))
    comprobar('largo suficiente', M.LARGO_CLAVE >= 8)
    comprobar('superadmin no esta entre los roles que se reparten',
              'superadmin' not in [r['clave'] for r in M._roles()])

    print('')
    if FALLOS:
        print('%d comprobacion(es) fallaron:' % len(FALLOS))
        for f in FALLOS:
            print('  - %s' % f)
        return 1
    print('Todo bien. Recuerda: esto NO prueba que Django arranque.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
