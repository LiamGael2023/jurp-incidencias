# -*- coding: utf-8 -*-
"""La suplantacion es de solo lectura: comprobarlo sin levantar Django.

    python3 pruebas/suplantacion_auth.prueba.py [ruta/a/auth_suplantacion.py]
"""
import io
import os
import sys
import tempfile

RUTA = sys.argv[1] if len(sys.argv) > 1 else \
    'pruebas/.replica/sgd/backend/tramite/auth_suplantacion.py'
if not os.path.exists(RUTA):
    print('no encuentro %s' % RUTA, file=sys.stderr)
    print('monta antes la replica y aplicale el parche:', file=sys.stderr)
    print('  python3 pruebas/suplantacion_replica.py', file=sys.stderr)
    print('  python3 pruebas/parche_sgd_suplantar.py pruebas/.replica/sgd',
          file=sys.stderr)
    sys.exit(2)

# Django y DRF no hacen falta para probar la regla: lo unico que se hereda
# es una clase con un metodo. Se finge, y asi la prueba corre en cualquier
# sitio y no depende de la version de nadie.
FINGIDOS = {
    'rest_framework/__init__.py': '',
    'rest_framework/exceptions.py':
        'class PermissionDenied(Exception):\n    status_code = 403\n',
    'rest_framework_simplejwt/__init__.py': '',
    'rest_framework_simplejwt/authentication.py':
        'class JWTAuthentication(object):\n'
        '    resultado = None\n\n'
        '    def authenticate(self, request):\n'
        '        return JWTAuthentication.resultado\n',
}
tmp = tempfile.mkdtemp(prefix='fingidos-')
for rel, texto in FINGIDOS.items():
    destino = os.path.join(tmp, rel)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with io.open(destino, 'w', encoding='utf-8') as f:
        f.write(texto)

sys.path.insert(0, tmp)
sys.path.insert(0, os.path.dirname(os.path.abspath(RUTA)))

from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
import auth_suplantacion as mod


class Token(object):
    def __init__(self, **kw):
        self.payload = kw


class Usuario(object):
    username = 'rdiaz'


class Peticion(object):
    def __init__(self, metodo):
        self.method = metodo


fallos = []


def comprobar(que, cond):
    print(('ok   ' if cond else 'FALLO') + '  ' + que)
    if not cond:
        fallos.append(que)


def intentar(metodo, payload):
    JWTAuthentication.resultado = (Usuario(), Token(**payload))
    try:
        return mod.JWTConSuplantacion().authenticate(Peticion(metodo)), None
    except PermissionDenied as e:
        return None, str(e)


# Sesion normal: pasa todo.
for m in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE'):
    r, err = intentar(m, {'user_id': 3})
    comprobar('sesion normal, %-6s pasa' % m, err is None and r is not None)

# Sesion suplantada: solo mirar.
for m in ('GET', 'HEAD', 'OPTIONS'):
    r, err = intentar(m, {'user_id': 3, 'sup': 1})
    comprobar('suplantando, %-7s pasa' % m, err is None and r is not None)

for m in ('POST', 'PUT', 'PATCH', 'DELETE'):
    r, err = intentar(m, {'user_id': 3, 'sup': 1})
    comprobar('suplantando, %-7s se rechaza' % m, err is not None)

r, err = intentar('DELETE', {'user_id': 3, 'sup': 1})
comprobar('el mensaje dice como salir', 'vuelva a su cuenta' in (err or ''))
comprobar('el mensaje dice a quien se ve', 'rdiaz' in (err or ''))

# Sin credenciales, no se inventa usuario.
JWTAuthentication.resultado = None
comprobar('sin token, sigue sin token',
          mod.JWTConSuplantacion().authenticate(Peticion('POST')) is None)

# Un token sin payload no debe reventar.
JWTAuthentication.resultado = (Usuario(), object())
try:
    mod.JWTConSuplantacion().authenticate(Peticion('POST'))
    comprobar('un token raro no revienta', True)
except Exception as e:
    comprobar('un token raro no revienta (%s)' % e, False)

print('')
print('%d FALLO(S)' % len(fallos) if fallos else 'todo bien')
sys.exit(1 if fallos else 0)
