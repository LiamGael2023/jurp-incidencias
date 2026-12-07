# -*- coding: utf-8 -*-
"""Suplantar a quien no ha estrenado su cuenta deja de ser un callejon sin salida.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_suplantar_clave.py
    python3 /tmp/parche_sgd_suplantar_clave.py /opt/sgd --dry-run
    sudo python3 /tmp/parche_sgd_suplantar_clave.py /opt/sgd
    cd /opt/sgd && sudo docker compose build frontend && sudo docker compose up -d --force-recreate frontend

EL FALLO
--------
Un usuario con la clave temporal todavia sin estrenar tiene
`debe_cambiar_clave`, y App.jsx lo manda a /mi-cuenta y no lo deja salir
de ahi hasta que la cambie. Al suplantarlo, el de soporte cae en esa
pantalla: no puede pasar -no es lo que iba a hacer- y tampoco puede
guardar, porque la suplantacion es de solo lectura. No se ve nada de esa
cuenta y no hay mas salida que volver.

Es un fallo del parche de suplantacion, no del SGD: la pantalla esta
bien puesta para el dueno de la cuenta.

LA SALIDA NO ES PERMITIR LA ESCRITURA
-------------------------------------
Dejar que el soporte cambie esa contrasena seria precisamente lo que la
suplantacion debe impedir: dejaria al dueno fuera de su cuenta sin que
se entere. Lo que sobra es la pantalla, no el candado. El de soporte no
es el dueno y no tiene nada que cambiar ahi.

Asi que mientras se suplanta no se obliga a cambiarla, y el formulario
de «Mi cuenta» deja de salir en modo obligatorio. Para el dueno de la
cuenta todo sigue igual: entra, se le exige, la cambia.

DEJA COPIA con sufijo .bak_clave.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys

CAMBIOS = [
    (
        'frontend/src/App.jsx',
        "import { suplantando } from './lib/suplantacion'",
        "  if (user.debe_cambiar_clave && loc.pathname !== '/mi-cuenta') return <Navigate to=\"/mi-cuenta\" replace />",
        "  // Suplantando no: el de soporte no es el dueño de esa cuenta, no tiene\n"
        "  // nada que cambiar ahí, y como la sesión es de solo lectura la pantalla\n"
        "  // sería un callejón sin salida.\n"
        "  if (user.debe_cambiar_clave && !suplantando() && loc.pathname !== '/mi-cuenta') return <Navigate to=\"/mi-cuenta\" replace />",
    ),
    (
        'frontend/src/pages/Cuenta.jsx',
        "import { suplantando } from '../lib/suplantacion'",
        "  const obligado = user.debe_cambiar_clave",
        "  // Obligatorio para el dueño de la cuenta; para quien la está viendo de\n"
        "  // soporte, ni obligatorio ni posible.\n"
        "  const obligado = user.debe_cambiar_clave && !suplantando()",
    ),
]


def leer(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


def meter_import(texto, linea):
    if linea in texto:
        return texto
    lineas = texto.split('\n')
    ultimo = None
    for i, l in enumerate(lineas):
        if l.startswith('import '):
            ultimo = i
    if ultimo is None:
        return linea + '\n' + texto
    lineas.insert(ultimo + 1, linea)
    return '\n'.join(lineas)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del SGD')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = args.raiz.rstrip('/') or '.'

    modulo = os.path.join(raiz, 'frontend/src/lib/suplantacion.js')
    if not os.path.exists(modulo):
        print('falta %s: aplica antes parche_sgd_suplantar.py' % modulo, file=sys.stderr)
        return 2

    plan, quejas = [], []
    for rel, imp, viejo, nuevo in CAMBIOS:
        ruta = os.path.join(raiz, rel)
        if not os.path.exists(ruta):
            quejas.append('%s: no existe' % rel)
            continue
        s = leer(ruta)
        if 'suplantando()' in s:
            print('OK  %-34s ya aplicado' % rel)
            continue
        if s.count(viejo) != 1:
            quejas.append('%s: esperaba esta linea una vez y aparece %d:\n      %s'
                          % (rel, s.count(viejo), viejo.strip()))
            continue
        plan.append(('editar', ruta, meter_import(s.replace(viejo, nuevo, 1), imp)))

    if quejas:
        print('', file=sys.stderr)
        print('NO SE TOCA NADA:', file=sys.stderr)
        for q in quejas:
            print('  - %s' % q, file=sys.stderr)
        return 1

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

    print('')
    for _a, ruta, _c in plan:
        print('editar  %s' % ruta)

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    print('')
    for _a, ruta, contenido in plan:
        shutil.copy2(ruta, ruta + '.bak_clave')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora:')
    print('')
    print('    cd /opt/sgd')
    print('    sudo docker compose build frontend')
    print('    sudo docker compose up -d --force-recreate frontend')
    return 0


if __name__ == '__main__':
    sys.exit(main())
