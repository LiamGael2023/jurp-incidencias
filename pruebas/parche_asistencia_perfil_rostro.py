#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""El perfil dice si la persona tiene foto de referencia.

PARA QUE
    Para que la app pueda avisar ANTES de marcar, y no despues. Hoy la
    persona se entera de que su rostro no esta registrado al terminar de
    marcar, en la lista de observaciones: ya hizo las dos fotos, ya espero, y
    entonces lee que no sirvieron para verificarla. Avisarlo al abrir la
    pantalla le dice a quien tiene que hablar.

POR QUE AQUI Y NO EN views.py
    `_perfil` lo comparten la app de asistencia suelta y el proxy. Tocarlo
    cambia la respuesta de las dos, y la app suelta esta publicada y
    funcionando. Este patch añade el campo SOLO en la respuesta del proxy,
    que es la que consume PLUVIRA.

    Cuesta una linea mas y evita cambiar algo que hoy funciona para nadie
    que lo haya pedido.

LO QUE NO DICE, Y ES DELIBERADO
    No manda la foto ni su URL. La app no necesita verla: necesita saber si
    hay o no, para dar un aviso. Mandar la cara de alguien a un cliente que
    solo va a comprobar un booleano es repartir de mas.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


VIEJO = '''    # La misma funcion que usa /api/perfil/: zonas, reglas de la empresa,
    # turno de hoy y marcas recientes. Sin copiar nada.
    return Response(vistas_app._perfil(request, u))'''

NUEVO = '''    # La misma funcion que usa /api/perfil/: zonas, reglas de la empresa,
    # turno de hoy y marcas recientes. Sin copiar nada.
    datos = vistas_app._perfil(request, u)

    # Si tiene rostro registrado, para que la app pueda avisar ANTES de
    # marcar y no despues. Hoy la persona se entera al terminar, en las
    # observaciones: ya hizo las dos fotos y entonces lee que no sirvieron
    # para verificarla.
    #
    # Va solo aqui y no en `_perfil`, que lo comparte la app de asistencia
    # suelta: esa esta publicada y funcionando, y nadie ha pedido cambiarla.
    #
    # Se manda un booleano, no la foto ni su URL. La app no necesita verla.
    datos['rostro'] = {'tiene_referencia': bool(u.foto_referencia)}
    return Response(datos)'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    ruta = os.path.join(os.path.expanduser(args.raiz.rstrip('/') or '.'),
                        'api/admin_marcar.py')
    if not os.path.exists(ruta):
        print('no encuentro %s: aplica antes parche_asistencia_marcar_proxy.py'
              % ruta, file=sys.stderr)
        return 2

    with io.open(ruta, encoding='utf-8') as f:
        s = f.read()

    if "'tiene_referencia'" in s:
        print('OK  ya esta aplicado')
        return 0
    if s.count(VIEJO) != 1:
        print('NO SE TOCA NADA. La vista `perfil` no es como la esperaba '
              '(encontrada %d veces).' % s.count(VIEJO), file=sys.stderr)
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

    shutil.copy2(ruta, ruta + '.bak_perfilrostro')
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(nuevo)
    print('escrito %s' % ruta)
    print('')
    print('    cd %s && sudo docker compose up -d --build'
          % os.path.dirname(os.path.dirname(ruta)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
