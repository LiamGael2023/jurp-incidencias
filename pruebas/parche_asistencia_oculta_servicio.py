#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La cuenta de servicio no es un trabajador: fuera del listado de personal.

EL FALLO
    En la pantalla de Personal salia «Servicio NEXHYDRO / svc_nexhydro»
    entre los trabajadores, con sus botones de Editar, Clave y Desactivar.
    No es una persona: es la cuenta con la que NEXHYDRO firma las llamadas.
    Se estaba listando a si misma.

    No es solo feo. Alguien podia desactivarla desde ahi -y con eso tumbar
    la integracion entera- creyendo que daba de baja a un trabajador.

COMO SE ARREGLA, Y POR QUE ASI
    Excluyendo del listado a la cuenta que hace la peticion, por su clave
    primaria. Es exacto: el servidor sabe quien firma, no hay que adivinarlo.

    Lo que NO se hace es filtrar por el nombre -«fuera los que empiecen por
    svc_»-. Eso es una convencion, y una convencion se rompe el dia que
    alguien crea una cuenta de servicio llamada de otra forma; el filtro
    seguiria pareciendo que funciona.

    EL PRECIO, dicho claro: si manana un administrador de verdad usa esta
    API con su propia cuenta en vez de a traves de NEXHYDRO, no se vera a si
    mismo en la lista. Es raro pero inofensivo -para eso esta el panel-, y
    es mejor que lo contrario, que es dejar a mano un boton para apagar la
    integracion.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


VIEJO = '''def _base_personas(request):
    return (Usuario.objects
            .filter(empresa_id=request.user.empresa_id)
            .exclude(rol=Usuario.ROL_SUPERADMIN)
            .select_related('area', 'horario'))'''

NUEVO = '''def _base_personas(request):
    """El personal de la empresa. Ni superadmin, ni quien firma la peticion.

    Quien firma es la cuenta de servicio de NEXHYDRO, y no es un trabajador:
    si se listara, saldria en la pantalla de personal con su boton de
    desactivar al lado, y apagarla tumba la integracion entera. Se excluye
    por clave primaria y no por el nombre, porque el nombre es una
    convencion y las convenciones se rompen en silencio.
    """
    return (Usuario.objects
            .filter(empresa_id=request.user.empresa_id)
            .exclude(rol=Usuario.ROL_SUPERADMIN)
            .exclude(pk=request.user.pk)
            .select_related('area', 'horario'))'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta backend de asistencia')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    ruta = os.path.join(os.path.expanduser(args.raiz.rstrip('/') or '.'),
                        'api/admin_personas.py')
    if not os.path.exists(ruta):
        print('no encuentro %s: aplica antes parche_asistencia_admin_personas.py'
              % ruta, file=sys.stderr)
        return 2

    with io.open(ruta, encoding='utf-8') as f:
        s = f.read()

    if '.exclude(pk=request.user.pk)' in s:
        print('OK  ya esta aplicado')
        return 0
    if s.count(VIEJO) != 1:
        print('NO SE TOCA NADA. _base_personas no es como lo esperaba '
              '(encontrado %d veces).' % s.count(VIEJO), file=sys.stderr)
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

    shutil.copy2(ruta, ruta + '.bak_servicio')
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(nuevo)
    print('escrito %s' % ruta)
    print('')
    print('Ahora:')
    print('')
    print('    cd %s' % os.path.dirname(os.path.dirname(ruta)))
    print('    sudo docker compose up -d --build')
    return 0


if __name__ == '__main__':
    sys.exit(main())
