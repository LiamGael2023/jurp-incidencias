#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Los superadmin se ven pero no se tocan, y el importador sabe que esta ocupado.

DOS FALLOS QUE SALIERON DEL MISMO SITIO
    Para que nadie pudiera editar a un superadmin, los saque del listado
    entero. Eso tuvo dos consecuencias que no vi:

    1. La pantalla decia «Todavia no hay nadie dado de alta» cuando si lo
       habia. Una lista que miente es peor que una lista incomoda: quien la
       mira toma decisiones con ella.

    2. El importador cruza por nombre de usuario contra esa lista para saber
       quien ya esta. Si un superadmin no sale en la lista, su nombre parece
       libre: se intenta crear, asistencia responde «ese usuario ya existe» y
       la persona ve un error que no entiende, porque en pantalla esa persona
       no aparece por ningun lado.

EL ARREGLO, Y POR QUE ASI
    Esconder no es proteger. Ahora salen todos, y lo que impide tocarlos es
    una comprobacion explicita en cada escritura -editar, desactivar,
    regenerar clave-, que es donde tiene que estar: en la puerta, no en el
    indice.

    Cada ficha lleva `editable`, para que la pantalla no ofrezca botones que
    van a fallar. Y el listado lleva `ocupados`: TODOS los nombres de usuario
    de la empresa, incluida la cuenta de servicio, que es lo unico que sirve
    para saber si un nombre esta libre.

LO QUE SIGUE SIN PODERSE HACER, QUE ERA EL PUNTO DE PARTIDA
    Crear un superadmin, ascender a alguien a superadmin, editar a uno,
    desactivarlo o cambiarle la clave. Nada de eso cambia aqui.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


CAMBIOS = [
    # 1) El listado deja de esconder a los superadmin.
    ("""    return (Usuario.objects
            .filter(empresa_id=request.user.empresa_id)
            .exclude(rol=Usuario.ROL_SUPERADMIN)
            .exclude(pk=request.user.pk)
            .select_related('area', 'horario'))""",
     """    return (Usuario.objects
            .filter(empresa_id=request.user.empresa_id)
            .exclude(pk=request.user.pk)
            .select_related('area', 'horario'))


def _intocable(u):
    \"\"\"Un superadmin se ve, pero no se edita desde aqui.

    Antes esto se conseguia escondiendolo del listado, y esconder no es
    proteger: hacia que la pantalla mintiera y que el importador creyera
    libre un nombre que estaba ocupado. La proteccion va en la puerta -cada
    escritura lo comprueba- y no en el indice.
    \"\"\"
    return u.rol == Usuario.ROL_SUPERADMIN


def _no_se_toca(u):
    return _no('A %s no se le puede tocar desde aqui: es superadministrador. '
               'Usa el panel de asistencia.' % u.username,
               status.HTTP_403_FORBIDDEN)"""),

    # 2) Cada ficha dice si se puede tocar.
    ("""        'activo': u.is_active,
        'ultimo_acceso': u.last_login.isoformat() if u.last_login else None,""",
     """        'activo': u.is_active,
        'editable': not _intocable(u),
        'ultimo_acceso': u.last_login.isoformat() if u.last_login else None,"""),

    # 3) El listado dice que nombres estan ocupados.
    ("""        return Response({
            'trabajadores': [_dict_persona(u) for u in qs],""",
     """        # TODOS los nombres de la empresa, sin filtros: es lo unico que
        # sirve para saber si un nombre esta libre. Incluye a quien llama y a
        # los superadmin, que no aparecen necesariamente en `trabajadores`
        # segun los filtros de busqueda de arriba.
        ocupados = list(Usuario.objects
                        .filter(empresa_id=request.user.empresa_id)
                        .values_list('username', flat=True))
        return Response({
            'ocupados': ocupados,
            'trabajadores': [_dict_persona(u) for u in qs],"""),

    # 4) Las tres escrituras comprueban antes de tocar.
    ("""    u = get_object_or_404(_base_personas(request), pk=pk)

    if request.method == 'GET':
        return Response(_dict_persona(u))

    if request.method == 'DELETE':""",
     """    u = get_object_or_404(_base_personas(request), pk=pk)

    if request.method == 'GET':
        return Response(_dict_persona(u))

    if _intocable(u):
        return _no_se_toca(u)

    if request.method == 'DELETE':"""),

    ("""    u = get_object_or_404(_base_personas(request), pk=pk)
    nueva = get_random_string(LARGO_CLAVE, ALFABETO_CLAVE)""",
     """    u = get_object_or_404(_base_personas(request), pk=pk)
    if _intocable(u):
        return _no_se_toca(u)
    nueva = get_random_string(LARGO_CLAVE, ALFABETO_CLAVE)"""),
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    ruta = os.path.join(os.path.expanduser(args.raiz.rstrip('/') or '.'),
                        'api/admin_personas.py')
    if not os.path.exists(ruta):
        print('no encuentro %s' % ruta, file=sys.stderr)
        return 2

    with io.open(ruta, encoding='utf-8') as f:
        s = f.read()

    if '_intocable' in s:
        print('OK  ya esta aplicado')
        return 0

    for viejo, _n in CAMBIOS:
        if s.count(viejo) != 1:
            print('NO SE TOCA NADA. No encuentro un trozo que esperaba '
                  '(aparece %d veces):' % s.count(viejo), file=sys.stderr)
            print('  %s...' % viejo.strip().split('\n')[0][:70], file=sys.stderr)
            return 1

    nuevo = s
    for viejo, n in CAMBIOS:
        nuevo = nuevo.replace(viejo, n, 1)

    try:
        compile(nuevo, ruta, 'exec')
    except SyntaxError as e:
        print('NO SE TOCA NADA. Quedaria roto: linea %s, %s' % (e.lineno, e.msg),
              file=sys.stderr)
        return 1

    print('')
    print('editar  %s  (%d cambios)' % (ruta, len(CAMBIOS)))
    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(ruta, ruta + '.bak_visibles')
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(nuevo)
    print('escrito %s' % ruta)
    return 0


if __name__ == '__main__':
    sys.exit(main())
