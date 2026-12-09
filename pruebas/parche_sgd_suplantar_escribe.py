#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Suplantar deja de ser de solo lectura, y cada escritura queda firmada.

QUE SE PIDIO Y POR QUE
    Entrar al perfil de otra persona servia para VER lo que ve y entender su
    problema, pero no para hacer nada. Para demostrar el sistema -recorrer
    un expediente de principio a fin desde cada rol- eso no basta.

LO QUE CAMBIA, Y LO QUE NO
    Cambia: se permiten POST, PUT, PATCH y DELETE mientras se suplanta.
    NO cambia: sigue siendo solo para el superusuario, sigue caducando en
    una hora, sigue sin poder entrar al perfil de otro superusuario, y la
    banda ambar sigue en pantalla todo el rato.

EL PROBLEMA DE VERDAD, QUE NO ES EL PERMISO
    En un sistema de tramite documentario el producto ES el rastro. Si
    suplantando se deriva un expediente, el movimiento queda a nombre de la
    persona suplantada: un registro que dice que Rosa Quispe hizo algo que
    Rosa Quispe no hizo. Eso no es un permiso de mas, es un registro falso,
    y en un sistema de expedientes es precisamente lo que no puede pasar.

    Por eso esto no se limita a quitar la comprobacion. CADA escritura hecha
    suplantando se anota en la auditoria con la accion SUPLANTA_ESCRIBE, a
    nombre del administrador de verdad, con el metodo y la ruta.

    El expediente seguira diciendo «Rosa Quispe» -asi funciona el sistema, y
    cambiarlo seria rehacer medio modulo-, pero existira una segunda linea
    que dice quien lo hizo realmente. Con eso el rastro se puede reconstruir;
    sin eso, no.

DONDE SE ANOTA
    En `JWTConSuplantacion.authenticate`, que es el unico sitio por donde
    pasan TODAS las peticiones. Anotarlo en cada vista seria olvidarse de
    una tarde o la siguiente.

    Si la auditoria fallara por lo que sea, la peticion NO se cae: se
    registra en el log de la aplicacion y se sigue. Un fallo al escribir la
    nota no puede dejar al administrador sin poder trabajar.

PARA VOLVER AL MODO ESTRICTO
    El parche deja copia en .bak_escribe. Restaurarla y reconstruir.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


AUTH_PY = '''"""Autenticacion que sabe si la sesion es suplantada.

El token de una sesion suplantada lleva `sup` (id del administrador que
entro) y `sup_nombre`. Mientras ese campo este, la sesion PUEDE escribir
-hace falta para dar soporte y para demostrar el sistema de punta a punta-
pero cada escritura queda anotada en la auditoria a nombre del
administrador de verdad.

POR QUE SE ANOTA AQUI Y NO EN CADA VISTA
    Porque por aqui pasan todas las peticiones. En cada vista habria que
    acordarse, y bastaria olvidarlo una vez para que un movimiento quedara
    solo a nombre de la persona suplantada.

LO QUE ESTO NO ARREGLA, DICHO CLARO
    El expediente sigue registrando el movimiento a nombre de la persona
    suplantada: asi funciona el modulo de tramite y cambiarlo seria
    rehacerlo. Lo que esta nota aporta es una segunda linea, en otro sitio,
    que dice quien lo hizo realmente. Con las dos se reconstruye el rastro.
"""
import logging

from rest_framework_simplejwt.authentication import JWTAuthentication

log = logging.getLogger(__name__)

METODOS_SEGUROS = ("GET", "HEAD", "OPTIONS")


def _ip(request):
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if reenviada:
        return reenviada.split(",")[0].strip()[:45]
    return (request.META.get("REMOTE_ADDR") or "")[:45]


class JWTConSuplantacion(JWTAuthentication):
    """La de SimpleJWT, mas la nota de auditoria cuando se suplanta."""

    def authenticate(self, request):
        resultado = super(JWTConSuplantacion, self).authenticate(request)
        if resultado is None:
            return None

        usuario, token = resultado
        payload = getattr(token, "payload", None) or {}
        sup = payload.get("sup")
        if sup and request.method not in METODOS_SEGUROS:
            self._anotar(request, usuario, sup, payload.get("sup_nombre") or "")
        return resultado

    @staticmethod
    def _anotar(request, suplantado, admin_pk, admin_nombre):
        """Deja constancia de quien escribio de verdad.

        Nunca lanza: si la auditoria falla, se registra en el log y la
        peticion sigue. Un fallo al escribir la nota no puede dejar al
        administrador sin poder trabajar.
        """
        try:
            from django.contrib.auth import get_user_model

            from .services.flujo import auditar

            admin = get_user_model().objects.filter(pk=admin_pk).first()
            if admin is None:
                raise ValueError("el administrador %r ya no existe" % (admin_pk,))
            auditar(
                admin,
                "SUPLANTA_ESCRIBE",
                suplantado,
                _ip(request),
                metodo=request.method,
                ruta=request.get_full_path()[:300],
            )
        except Exception as e:                      # noqa: BLE001
            log.warning(
                "No se pudo auditar una escritura suplantada: %s=%s %s %s (%s)",
                admin_nombre or admin_pk,
                getattr(suplantado, "username", "?"),
                request.method,
                request.get_full_path()[:200],
                e,
            )
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend del SGD (…/sgd/backend)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = os.path.expanduser(args.raiz.rstrip('/') or '.')
    auth = os.path.join(raiz, 'tramite/auth_suplantacion.py')
    flujo = os.path.join(raiz, 'tramite/services/flujo.py')

    if not os.path.exists(auth):
        print('no encuentro %s: aplica antes parche_sgd_suplantar.py' % auth,
              file=sys.stderr)
        return 2
    if not os.path.exists(flujo):
        print('no encuentro %s' % flujo, file=sys.stderr)
        return 2

    with io.open(flujo, encoding='utf-8') as f:
        if 'def auditar(' not in f.read():
            print('NO SE TOCA NADA. No veo `auditar` en %s' % flujo, file=sys.stderr)
            return 1

    with io.open(auth, encoding='utf-8') as f:
        actual = f.read()

    if 'SUPLANTA_ESCRIBE' in actual:
        print('OK  ya esta aplicado')
        return 0
    if 'class JWTConSuplantacion' not in actual:
        print('NO SE TOCA NADA. %s no es el que esperaba.' % auth, file=sys.stderr)
        return 1

    try:
        compile(AUTH_PY, auth, 'exec')
    except SyntaxError as e:
        print('NO SE TOCA NADA. Quedaria roto: linea %s, %s' % (e.lineno, e.msg),
              file=sys.stderr)
        return 1

    print('')
    print('editar  %s' % auth)
    print('')
    print('  antes : suplantar es de solo lectura')
    print('  ahora : suplantar puede escribir, y cada escritura se anota')
    print('          en la auditoria como SUPLANTA_ESCRIBE a nombre del')
    print('          administrador de verdad, con metodo y ruta')

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(auth, auth + '.bak_escribe')
    with io.open(auth, 'w', encoding='utf-8') as f:
        f.write(AUTH_PY)
    print('')
    print('escrito %s' % auth)
    print('')
    print('Para volver al modo estricto:')
    print('    cp %s.bak_escribe %s' % (auth, auth))
    print('')
    print('Ahora:')
    print('    cd %s && sudo docker compose up -d --build'
          % os.path.dirname(raiz.rstrip('/')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
