# -*- coding: utf-8 -*-
"""Los avisos del SGD dejan de ser los del navegador.

    cd /opt/sgd/frontend
    curl -sO https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_sweetalert.py
    python3 parche_sgd_sweetalert.py src --dry-run
    sudo python3 parche_sgd_sweetalert.py src
    cd /opt/sgd
    sudo docker compose build frontend && sudo docker compose up -d --force-recreate frontend

QUE CAMBIA
----------
Siete `confirm()` del navegador pasan a SweetAlert2, a traves de un
modulo propio -`src/aviso.js`- en vez de llamar a la libreria desde cada
pantalla.

POR QUE UN MODULO EN MEDIO. Porque son siete hoy y seran treinta dentro
de un ano. Si cada pantalla llama a SweetAlert directamente, el dia que
haya que cambiar un color, un texto de boton o la libreria entera, hay
que abrir treinta ficheros y acertar en los treinta. Asi se toca uno.

Y porque un `confirm()` repartido por el codigo no tiene criterio: cada
uno acaba preguntando de una forma. Con una funcion comun, las
preguntas destructivas se ven todas igual, en rojo, y las demas no.

EL DIALOGO DEL NAVEGADOR NO SE PODIA ARREGLAR
---------------------------------------------
El aviso nativo pone «sgd.jriegopresurizado.org.pe dice» encima del
texto -es el navegador avisando de que eso viene de una web- y no hay
forma de quitarlo. Sus botones dicen «Aceptar» y «Cancelar» y tampoco se
tocan. Para una accion que cambia una credencial, un boton que diga
«Generar contraseña» en lugar de «Aceptar» evita pulsaciones por
inercia; con el dialogo nativo eso no es posible.

LO QUE OBLIGA A TOCAR MAS DE UNA LINEA
--------------------------------------
`confirm()` es sincrono y SweetAlert devuelve una promesa, asi que cada
llamada necesita un `await` y su funcion tiene que ser `async`.

Seis de las siete ya lo eran. La septima -`usarPlantilla` en
Redactor.jsx- no, y este parche la convierte. Es seguro: la llama un
manejador de evento, que no usa lo que devuelva.

DEPENDENCIA
-----------
Hace falta sweetalert2 en package.json. Si no esta, este parche se niega
a tocar nada y te dice como instalarlo sin necesitar Node en el host:

    cd /opt/sgd/frontend && sudo docker run --rm -v "$PWD":/app -w /app \\
      node:22-alpine npm install sweetalert2 --no-audit --no-fund

DEJA COPIA de cada fichero tocado, con sufijo .bak_swal.
"""
from __future__ import print_function

import argparse
import io
import os
import re
import shutil
import sys

AVISO_JS = '''/* LOS AVISOS DEL SISTEMA, EN UN SOLO SITIO.
 *
 * Antes cada pantalla llamaba a `confirm()` del navegador. Eso traia tres
 * problemas que no se arreglan con CSS:
 *
 *   - El navegador antepone «<dominio> dice» al texto, avisando de que
 *     viene de una web. No se puede quitar y en un sistema interno
 *     desconcierta mas que tranquiliza.
 *   - Los botones dicen «Aceptar» y «Cancelar», siempre. En una accion
 *     que revoca una credencial, un boton que diga lo que va a hacer
 *     evita la pulsacion por inercia.
 *   - El dialogo bloquea el navegador entero mientras esta abierto.
 *
 * POR QUE ESTE MODULO Y NO LLAMAR A SweetAlert DIRECTAMENTE. Para que el
 * dia que haya que cambiar un color, un texto o la libreria, se toque un
 * fichero y no treinta. Y para que las preguntas destructivas se vean
 * todas igual sin que nadie tenga que acordarse de ponerlas en rojo.
 */
import Swal from 'sweetalert2'

const AZUL = '#1b6ec2'
const ROJO = '#d63939'

/**
 * Pregunta y devuelve true si confirman.
 *
 * @param titulo   la pregunta, tal cual
 * @param texto    una linea mas, para decir que se pierde o que deja de
 *                 funcionar. Solo cuando aporte: un subtitulo que repite
 *                 el titulo con otras palabras se deja de leer.
 * @param accion   lo que hara el boton. «Eliminar firma», no «Aceptar».
 * @param peligro  true si borra, revoca o reemplaza algo. Pinta el boton
 *                 de rojo y pone el foco en Cancelar, para que la tecla
 *                 Intro no confirme sin querer.
 */
export async function confirmar(titulo, { texto, accion = 'Aceptar', peligro = false } = {}) {
  const r = await Swal.fire({
    icon: peligro ? 'warning' : 'question',
    title: titulo,
    text: texto,
    showCancelButton: true,
    confirmButtonText: accion,
    cancelButtonText: 'Cancelar',
    confirmButtonColor: peligro ? ROJO : AZUL,
    cancelButtonColor: '#6c7a91',
    focusCancel: peligro,
    reverseButtons: true,
  })
  return r.isConfirmed
}

/** Un aviso sin pregunta. `tipo`: 'success', 'error', 'warning', 'info'. */
export async function avisar(titulo, { texto, tipo = 'info' } = {}) {
  await Swal.fire({
    icon: tipo,
    title: titulo,
    text: texto,
    confirmButtonText: 'Entendido',
    confirmButtonColor: AZUL,
  })
}
'''

# (fichero, import, linea vieja, linea nueva)
CAMBIOS = [
    (
        'components/ActivosNexhydro.jsx',
        "import { confirmar } from '../aviso'",
        "    if (!confirm(`¿Quitar ${a.nombre}?`)) return",
        "    if (!await confirmar(`¿Quitar ${a.nombre}?`,\n"
        "      { accion: 'Quitar', peligro: true })) return",
    ),
    (
        'components/Redactor.jsx',
        "import { confirmar } from '../aviso'",
        "    if (texto(value.cuerpo) && !window.confirm('¿Reemplazar el texto actual por la plantilla?')) return",
        "    if (texto(value.cuerpo) && !await confirmar('¿Reemplazar el texto actual por la plantilla?',\n"
        "      { texto: 'Se perderá lo que haya escrito.', accion: 'Reemplazar', peligro: true })) return",
    ),
    (
        'pages/Encargos.jsx',
        "import { confirmar } from '../aviso'",
        "    if (!confirm(`¿Terminar hoy el encargo de ${x.encargado_det.nombre}?`)) return",
        "    if (!await confirmar(`¿Terminar hoy el encargo de ${x.encargado_det.nombre}?`,\n"
        "      { accion: 'Terminar' })) return",
    ),
    (
        'pages/admin/Usuarios.jsx',
        "import { confirmar } from '../../aviso'",
        "    if (!confirm(`¿Generar una nueva contraseña temporal para ${u.username}?`)) return",
        "    if (!await confirmar(`¿Generar una nueva contraseña temporal para ${u.username}?`,\n"
        "      { texto: 'La contraseña actual dejará de funcionar.',\n"
        "        accion: 'Generar contraseña', peligro: true })) return",
    ),
    (
        'pages/admin/Feriados.jsx',
        "import { confirmar } from '../../aviso'",
        "    if (!confirm(`¿Quitar ${x.descripcion}?`)) return",
        "    if (!await confirmar(`¿Quitar ${x.descripcion}?`,\n"
        "      { accion: 'Quitar', peligro: true })) return",
    ),
    (
        'pages/ExpedienteDetalle.jsx',
        "import { confirmar } from '../aviso'",
        "    if (!confirm(`¿Quitar el vínculo con ${numero}?`)) return",
        "    if (!await confirmar(`¿Quitar el vínculo con ${numero}?`,\n"
        "      { accion: 'Quitar vínculo', peligro: true })) return",
    ),
    (
        'pages/MiFirma.jsx',
        "import { confirmar } from '../aviso'",
        "    if (!confirm('¿Eliminar su firma registrada?')) return",
        "    if (!await confirmar('¿Eliminar su firma registrada?',\n"
        "      { texto: 'Tendrá que volver a registrarla para firmar documentos.',\n"
        "        accion: 'Eliminar firma', peligro: true })) return",
    ),
]

# La unica funcion que no era async.
ASYNC_VIEJO = "  const usarPlantilla = (id) => {"
ASYNC_NUEVO = "  const usarPlantilla = async (id) => {"


def leer(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


def escribir(p, s):
    with io.open(p, 'w', encoding='utf-8') as f:
        f.write(s)


def meter_import(texto, linea_import):
    """Coloca el import despues del ultimo que ya haya."""
    if linea_import in texto:
        return texto
    lineas = texto.split('\n')
    ultimo = None
    for i, l in enumerate(lineas):
        if l.startswith('import '):
            ultimo = i
    if ultimo is None:
        return linea_import + '\n' + texto
    lineas.insert(ultimo + 1, linea_import)
    return '\n'.join(lineas)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('src', help='carpeta src del frontend del SGD')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    src = args.src.rstrip('/')
    if not os.path.isdir(src):
        print('no encuentro la carpeta %s' % src, file=sys.stderr)
        return 2

    # La dependencia primero: sin ella el build falla y el SGD se queda
    # sin frontend hasta que alguien lo note.
    pkg = os.path.join(os.path.dirname(src) or '.', 'package.json')
    if os.path.exists(pkg) and 'sweetalert2' not in leer(pkg):
        print('FALTA sweetalert2 en package.json. Instalalo antes con:',
              file=sys.stderr)
        print('', file=sys.stderr)
        print('  cd /opt/sgd/frontend && sudo docker run --rm -v "$PWD":/app '
              '-w /app node:22-alpine npm install sweetalert2 --no-audit --no-fund',
              file=sys.stderr)
        return 1
    print('OK  sweetalert2 esta en package.json')

    aviso = os.path.join(src, 'aviso.js')
    plan = []

    if os.path.exists(aviso):
        print('OK  src/aviso.js ya existe, no se toca')
    else:
        plan.append(('crear', aviso, AVISO_JS))

    faltan = []
    for rel, imp, viejo, nuevo in CAMBIOS:
        ruta = os.path.join(src, rel)
        if not os.path.exists(ruta):
            faltan.append('%s: no existe' % rel)
            continue
        s = leer(ruta)
        if 'from \'../aviso\'' in s or 'from \'../../aviso\'' in s:
            print('OK  %-38s ya aplicado' % rel)
            continue
        if s.count(viejo) != 1:
            faltan.append('%s: no encuentro la linea esperada (aparece %d veces)'
                          % (rel, s.count(viejo)))
            continue
        n = s.replace(viejo, nuevo)
        n = meter_import(n, imp)
        if rel.endswith('Redactor.jsx'):
            if n.count(ASYNC_VIEJO) != 1:
                faltan.append('%s: no encuentro usarPlantilla para hacerla async' % rel)
                continue
            n = n.replace(ASYNC_VIEJO, ASYNC_NUEVO)
        plan.append(('editar', ruta, n))

    if faltan:
        print('', file=sys.stderr)
        print('NO SE TOCA NADA. Estos ficheros no son como esperaba:', file=sys.stderr)
        for f in faltan:
            print('  - %s' % f, file=sys.stderr)
        print('', file=sys.stderr)
        print('Puede que ya se hayan cambiado a mano. Revisalos y vuelve a '
              'correr esto.', file=sys.stderr)
        return 1

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

    print('')
    for accion, ruta, _ in plan:
        print('%-7s %s' % (accion, ruta))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    print('')
    for accion, ruta, contenido in plan:
        if accion == 'editar':
            shutil.copy2(ruta, ruta + '.bak_swal')
        escribir(ruta, contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora hay que reconstruir la imagen:')
    print('')
    print('    cd /opt/sgd')
    print('    sudo docker compose build frontend')
    print('    sudo docker compose up -d --force-recreate frontend')
    return 0


if __name__ == '__main__':
    sys.exit(main())
