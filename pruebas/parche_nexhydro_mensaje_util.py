#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Que el motivo de asistencia llegue a la pantalla, y no un numero.

EL FALLO
    Al traer personal salia «El sistema de asistencia respondio 400». El
    motivo de verdad era «El usuario cherrera ya existe. Prueba con otro.»,
    y se perdia por el camino.

    `_llamar` busca el texto en `detail`, que es la clave que usa Django REST
    Framework. Pero los endpoints de administracion que escribimos devuelven
    `mensaje`, que es la clave que usa el resto de la API de asistencia. Dos
    convenciones, y el proxy solo conocia una.

    No es cosmetico. Un 400 sin texto es indistinguible de un fallo de
    integracion: quien lo ve no sabe si tiene que cambiar un dato o llamar a
    alguien.

EL ARREGLO
    Mirar las dos. Primero `mensaje` -que es mas especifico, lo pone nuestra
    validacion- y si no, `detail`.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


VIEJO = """    if res.status_code >= 400:
        detalle = ''
        if isinstance(datos, dict):
            detalle = datos.get('detail') or ''"""

NUEVO = """    if res.status_code >= 400:
        detalle = ''
        if isinstance(datos, dict):
            # `mensaje` lo pone la validacion de los endpoints de
            # administracion; `detail`, Django REST Framework. Mirar solo una
            # de las dos convierte «el usuario ya existe» en «respondio 400».
            detalle = datos.get('mensaje') or datos.get('detail') or ''"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del proyecto NEXHYDRO (la que tiene src/)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    ruta = os.path.join(args.raiz.rstrip('/') or '.',
                        'src/apps/core/asistencia_remota.py')
    if not os.path.exists(ruta):
        print('no encuentro %s' % ruta, file=sys.stderr)
        return 2

    with io.open(ruta, encoding='utf-8') as f:
        s = f.read()

    # OJO CON ESTA COMPROBACION. La primera version buscaba solo la linea
    # `datos.get('mensaje') or datos.get('detail')`, y esa linea ya existia en
    # `_mio` -la funcion de «mi asistencia»-. El parche se dio por aplicado sin
    # tocar `_llamar`, que era justo lo que habia que arreglar, y lo dijo con
    # un OK. Se comprueba el bloque entero, que si es unico.
    if NUEVO in s:
        print('OK  ya esta aplicado')
        return 0
    if s.count(VIEJO) != 1:
        print('NO SE TOCA NADA. _llamar no es como lo esperaba (encontrado %d '
              'veces).' % s.count(VIEJO), file=sys.stderr)
        return 1

    nuevo = s.replace(VIEJO, NUEVO, 1)
    try:
        compile(nuevo, ruta, 'exec')
    except SyntaxError as e:
        print('NO SE TOCA NADA. Quedaria roto: linea %s, %s' % (e.lineno, e.msg),
              file=sys.stderr)
        return 1

    print('')
    print('editar  %s' % ruta)
    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(ruta, ruta + '.bak_mensaje')
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(nuevo)
    print('escrito %s' % ruta)
    return 0


if __name__ == '__main__':
    sys.exit(main())
