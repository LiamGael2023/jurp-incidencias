#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prueba de «mi asistencia»: que nadie pueda marcar por otro.

QUE PRUEBA
    Lo unico que de verdad importa de esta capa. Al otro lado, la cuenta de
    servicio puede marcar en nombre de cualquiera; la UNICA cosa que impide
    que Fulano le marque la entrada a Mengano es que estas vistas pongan el
    trabajador a partir de la sesion y descarten el que venga del cliente.

    Si esta prueba falla, cualquiera con la app puede falsear la asistencia
    de un compañero cambiando un campo del formulario.

QUE NO PRUEBA
    Que Django arranque, ni que las rutas respondan. Eso lo dice el
    contenedor.

    Se ejecuta tal cual:  python3 parche_nexhydro_mi_asistencia.prueba.py
"""
from __future__ import print_function

import os
import re
import sys
import types


FALLOS = []


def comprobar(titulo, condicion, detalle=''):
    print(('  ok   %s' if condicion else '  FALLA %s') % titulo, detalle or '')
    if not condicion:
        FALLOS.append(titulo)


class Respuesta(object):
    """Lo que devuelve `requests`, de mentira."""

    def __init__(self, status=200, datos=None):
        self.status_code = status
        self._datos = datos if datos is not None else {'ok': True}

    def json(self):
        return self._datos


class Peticion(object):
    def __init__(self, usuario='cherrera', post=None, files=None, get=None):
        self.user = types.SimpleNamespace(get_username=lambda: usuario)
        self.POST = post or {}
        self.FILES = files or {}
        self.GET = get or {}
        self.META = {'HTTP_X_DEVICE_ID': 'abc123',
                     'HTTP_X_DEVICE_MODEL': 'samsung SM-S928B',
                     'HTTP_X_DEVICE_PLATFORM': 'android'}


def cargar():
    aqui = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(aqui, 'parche_nexhydro_mi_asistencia.py'),
               encoding='utf-8').read()
    cuerpo = re.search(r"VISTAS = u'''(.*?)^'''", src, re.S | re.M).group(1)

    enviado = {}

    class _Req(object):
        RequestException = Exception

        @staticmethod
        def request(metodo, url, **kw):
            enviado.clear()
            enviado.update(metodo=metodo, url=url, **kw)
            return Respuesta()

    mod = types.ModuleType('vistas')
    mod.__dict__.update({
        'api_view': lambda m: (lambda f: f),
        'permission_classes': lambda c: (lambda f: f),
        'Response': lambda datos=None, status=200: types.SimpleNamespace(
            data=datos, status_code=status),
        '_config': lambda: ('https://asistencia.example', 'TOKENSECRETO'),
        '_llamar': lambda *a, **k: None,
        'requests': _Req,
        'TIEMPO_MAXIMO': 12,
    })
    # `from rest_framework.permissions import IsAuthenticated` dentro del
    # cuerpo: se finge el modulo para que el import no reviente.
    sys.modules.setdefault('rest_framework', types.ModuleType('rest_framework'))
    perms = types.ModuleType('rest_framework.permissions')
    perms.IsAuthenticated = object
    sys.modules['rest_framework.permissions'] = perms

    exec(compile(cuerpo, 'asistencia_remota.py', 'exec'), mod.__dict__)
    return mod, enviado


def main():
    M, enviado = cargar()

    print('\nNADIE MARCA POR OTRO')
    # Alguien con sesion de `cherrera` intenta marcar como `jchavez`.
    M.mi_marcar(Peticion(usuario='cherrera',
                         post={'trabajador': 'jchavez', 'tipo': 'entrada'}))
    comprobar('el trabajador sale de la sesion, no del formulario',
              enviado['data']['trabajador'] == 'cherrera',
              '-> %r' % enviado['data']['trabajador'])
    comprobar('el resto del formulario si pasa',
              enviado['data'].get('tipo') == 'entrada')

    M.mi_perfil(Peticion(usuario='cherrera', get={'trabajador': 'jchavez'}))
    comprobar('el perfil tampoco acepta un trabajador de fuera',
              enviado['params']['trabajador'] == 'cherrera',
              '-> %r' % enviado['params']['trabajador'])

    M.mi_historial(Peticion(usuario='cherrera',
                            get={'trabajador': 'jchavez', 'desde': '2026-12-01'}))
    comprobar('el historial tampoco',
              enviado['params']['trabajador'] == 'cherrera')
    comprobar('pero si respeta las fechas',
              enviado['params'].get('desde') == '2026-12-01')

    print('\nEL CELULAR VIAJA')
    M.mi_marcar(Peticion(post={'tipo': 'salida'}))
    cab = enviado['headers']
    comprobar('X-Device-Id llega a asistencia', cab.get('X-Device-Id') == 'abc123')
    comprobar('modelo y plataforma tambien',
              cab.get('X-Device-Model') and cab.get('X-Device-Platform'))
    comprobar('X-Actor dice quien es', cab.get('X-Actor') == 'cherrera')
    comprobar('el token de servicio va en la cabecera',
              cab.get('Authorization') == 'Token TOKENSECRETO')

    print('\nLAS RESPUESTAS QUE IMPORTAN')
    for codigo, espera, texto in (
            (201, 201, 'una marca aceptada pasa tal cual'),
            (422, 422, 'una marca rechazada pasa tal cual, con su motivo'),
            (404, 404, 'sin ficha de asistencia -> 404 con mensaje propio'),
            (403, 502, 'un 403 es la cuenta de servicio, no la persona'),
            (500, 502, 'asistencia caida no parece fallo de PLUVIRA')):
        M.requests.request = staticmethod(
            lambda metodo, url, _c=codigo, **kw: Respuesta(_c, {'ok': False}))
        r = M.mi_marcar(Peticion(post={'tipo': 'entrada'}))
        comprobar(texto, r.status_code == espera, '-> %s' % r.status_code)

    # El mensaje de «sin ficha» tiene que ser legible, no tecnico
    M.requests.request = staticmethod(
        lambda metodo, url, **kw: Respuesta(404, {'mensaje': 'x'}))
    r = M.mi_marcar(Peticion(post={'tipo': 'entrada'}))
    comprobar('y el texto de «sin ficha» lo entiende una persona',
              'administracion' in str(r.data).lower(), '-> %s' % r.data)

    print('')
    if FALLOS:
        print('%d comprobacion(es) fallaron:' % len(FALLOS))
        for f in FALLOS:
            print('  - %s' % f)
        return 1
    print('Todo bien. Esto NO prueba que Django arranque.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
