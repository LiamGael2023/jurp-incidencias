# -*- coding: utf-8 -*-
"""Registra la pantalla «Asistencia» en el catálogo de permisos de NEXHYDRO.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_nexhydro_permiso_asistencia.py
    sudo python3 /tmp/parche_nexhydro_permiso_asistencia.py /var/www/envs/prod/src --dry-run
    sudo python3 /tmp/parche_nexhydro_permiso_asistencia.py /var/www/envs/prod/src
    sudo docker restart jurp_web

POR QUE HACE FALTA
------------------
El menu de la web se filtra con la rejilla que sirve el servidor, y una
clave que el catalogo no conoce se oculta sin decir nada. Sin esta linea,
despliegas el front y la opcion no sale: parece que fallo el despliegue
cuando en realidad es la rejilla escondiendola.

El orden es este: primero esto y reiniciar, despues desplegar el front.

NO HACE FALTA REGLA DE RUTA. Las entradas de mas abajo del fichero -las
de `^/api/v1/mobile/...`- atan una URL de la API a una pantalla. La de
asistencia no llama a la API de NEXHYDRO: habla con el sistema de
asistencia por el proxy /api-asistencia/, y alli el candado es el token
de asistencia y su propio 403. Anadir una regla aqui no guardaria nada.

DE PASO, COMPRUEBA EL RESTO DEL MENU
------------------------------------
El comentario del propio fichero avisa de que una pantalla que este en el
menu y no aqui «nace sin candado y nadie se entera». El parche compara
las dos listas y dice cuales faltan, sin tocarlas: anadir a ciegas
pantallas que quiza se quitaron a proposito seria peor.

DEJA COPIA con sufijo .bak_asistencia.
"""
from __future__ import print_function

import argparse
import io
import os
import re
import shutil
import sys

RELATIVA = 'apps/core/permisos_pantalla.py'

ANCLA = "    ('equipos', 'Usuarios y equipos', 'pluvira'),"
NUEVA = "    ('asistencia', 'Asistencia del area', 'pluvira'),"

# Las claves del menu de la web (src/App.jsx), sin los rotulos de seccion.
MENU_WEB = [
    'mapa', 'lista', 'hallazgos', 'monitoreos', 'vigilancia', 'usuarios-sentria',
    'distribucion', 'calidad-agua', 'estadisticas', 'reportes', 'maquinaria',
    'partes', 'proyectos', 'actividades', 'obra', 'reporte-obra', 'rendicion',
    'equipos', 'asistencia', 'inv-mapa', 'inv-campanias', 'inv-altas',
    'inv-laminas', 'inv-reportes',
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta src del proyecto (…/prod/src)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    ruta = os.path.join(args.raiz.rstrip('/') or '.', RELATIVA)
    if not os.path.exists(ruta):
        print('no encuentro %s' % ruta, file=sys.stderr)
        return 2

    with io.open(ruta, encoding='utf-8') as f:
        s = f.read()

    # Las claves que el catalogo conoce hoy.
    catalogo = re.findall(r"^\s*\('([a-z0-9-]+)',\s*'[^']*',\s*'[a-z]+'\),", s, re.M)
    faltan = [c for c in MENU_WEB if c not in catalogo and c != 'asistencia']
    sobran = [c for c in catalogo if c not in MENU_WEB]

    print('catálogo: %d pantallas' % len(catalogo))
    if faltan:
        print('')
        print('EN EL MENÚ Y NO EN EL CATÁLOGO (se esconden al cargar la rejilla):')
        for c in faltan:
            print('    %s' % c)
        print('    No las toco: añadirlas a ciegas sería peor si se quitaron aposta.')
    if sobran:
        print('')
        print('EN EL CATÁLOGO Y NO EN EL MENÚ (sobran, o el menú cambió):')
        for c in sobran:
            print('    %s' % c)

    if "('asistencia'," in s:
        print('')
        print('OK  la pantalla de asistencia ya está registrada.')
        return 0
    if s.count(ANCLA) != 1:
        print('', file=sys.stderr)
        print('NO SE TOCA NADA. Esperaba la línea de «equipos» una vez y aparece '
              '%d veces.' % s.count(ANCLA), file=sys.stderr)
        return 1

    nuevo = s.replace(ANCLA, ANCLA + '\n' + NUEVA, 1)

    print('')
    print('%s' % ruta)
    print('  + %s' % NUEVA.strip())

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(ruta, ruta + '.bak_asistencia')
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(nuevo)
    print('')
    print('escrito. copia en %s.bak_asistencia' % ruta)
    print('')
    print('Ahora:')
    print('')
    print('    sudo docker restart jurp_web')
    print('')
    print('y después, en «Permisos por rol», dale ver a los roles que deban')
    print('entrar. Hasta entonces la opción sigue escondida, que es lo correcto.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
