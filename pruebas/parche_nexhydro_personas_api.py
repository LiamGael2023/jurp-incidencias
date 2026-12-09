#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ventana de NEXHYDRO al alta de personal, horarios y turnos de asistencia.

Segunda de las tres capas. La primera (api/admin_personas.py en asistencia)
tiene que estar aplicada y respondiendo 401 antes de esto.

QUE HACE
    Añade seis vistas a src/apps/core/asistencia_remota.py y sus rutas a
    src/apps/api/urls.py. Las vistas no deciden nada: reenvian a asistencia
    con la cuenta de servicio y la cabecera X-Actor. Las reglas -quien puede
    ser que rol, que horario es valido, los topes de turnos- se quedan donde
    estan, en asistencia, porque son suyas.

POR QUE AÑADE Y NO REESCRIBE
    El parche de zonas reescribia asistencia_remota.py entero. Si desde
    entonces alguien toco ese fichero, reescribirlo se lo lleva por delante
    sin avisar. Este lee lo que hay, comprueba que sea lo que espera, y
    añade al final.

EL CUIDADO DE SIEMPRE, Y ESTA VEZ POR PARTIDA DOBLE
    Un urls.py roto no tumba una pantalla: tumba la API entera de NEXHYDRO.
    Anoche paso dos veces. Las dos causas estan cubiertas aqui:

      1. Insertar dentro de un import de varias lineas -> SyntaxError.
         Por eso solo se toca el bloque de urls, nunca los imports, y se
         compila el resultado antes de escribirlo.

      2. Escribir el prefijo de import a mano (apps. vs src.apps.) ->
         RuntimeError de modelos duplicados al arrancar, que COMPILA BIEN.
         Por eso este parche no escribe ningun import nuevo: usa `asis`,
         que el parche de zonas ya dejo puesto.

    Aun asi, compilar no es arrancar. Despues del despliegue hay que mirar
    que la API responda, y para eso esta la vuelta atras que deja el parche.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


VISTAS = u'''

# ---------------------------------------------------------------------------
# Personal, horarios y turnos
# ---------------------------------------------------------------------------
# Estas vistas no validan nada. Reenvian. Si manana asistencia cambia el tope
# de dias de un turno o deja de admitir un rol, aqui no hay que tocar nada:
# el mensaje de error de asistencia llega tal cual al navegador.
#
# El unico cuidado propio es el de siempre: EsGerencia. Al otro lado, quien
# firma es la cuenta de servicio, asi que asistencia no puede saber si quien
# esta detras es gerencia o el vigilante. Lo decide NEXHYDRO aqui, y por eso
# este decorador no es decorativo: es la unica puerta.


def _filtros(request, nombres):
    """Los parametros de consulta que se dejan pasar, y solo esos."""
    fuera = {}
    for nombre in nombres:
        valor = request.GET.get(nombre)
        if valor:
            fuera[nombre] = valor
    return fuera


@api_view(['GET', 'POST'])
@permission_classes([EsGerencia])
def personas(request):
    if request.method == 'GET':
        return _llamar(request, 'GET', '/admin/personas/',
                       _filtros(request, ('q', 'area', 'activos')))
    # La respuesta del alta trae la clave recien generada. Pasa por aqui y se
    # va al navegador sin tocarse: _llamar no escribe cuerpos en el log, y
    # nginx solo registra URLs. Que siga asi.
    return _llamar(request, 'POST', '/admin/personas/', cuerpo=request.data)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([EsGerencia])
def persona(request, pk):
    ruta = '/admin/personas/%s/' % int(pk)
    if request.method == 'GET':
        return _llamar(request, 'GET', ruta)
    if request.method == 'DELETE':
        return _llamar(request, 'DELETE', ruta)
    return _llamar(request, 'PATCH', ruta, cuerpo=request.data)


@api_view(['POST'])
@permission_classes([EsGerencia])
def clave(request, pk):
    """Genera una clave nueva. La respuesta la trae una sola vez."""
    return _llamar(request, 'POST', '/admin/personas/%s/clave/' % int(pk))


@api_view(['GET', 'POST'])
@permission_classes([EsGerencia])
def horarios(request):
    if request.method == 'GET':
        return _llamar(request, 'GET', '/admin/horarios/',
                       _filtros(request, ('activos',)))
    return _llamar(request, 'POST', '/admin/horarios/', cuerpo=request.data)


@api_view(['PATCH', 'DELETE'])
@permission_classes([EsGerencia])
def horario(request, pk):
    ruta = '/admin/horarios/%s/' % int(pk)
    if request.method == 'DELETE':
        return _llamar(request, 'DELETE', ruta)
    return _llamar(request, 'PATCH', ruta, cuerpo=request.data)


@api_view(['GET', 'POST'])
@permission_classes([EsGerencia])
def turnos(request):
    if request.method == 'GET':
        return _llamar(request, 'GET', '/admin/turnos/',
                       _filtros(request, ('desde', 'hasta', 'area')))
    return _llamar(request, 'POST', '/admin/turnos/', cuerpo=request.data)
'''


# El bloque de rutas que dejo el parche de zonas, y que sirve de ancla.
ANCLA = """    url(r'^v1/mobile/asistencia/trabajadores/$',
        asis.trabajadores, name='asistencia_trabajadores'),"""

NUEVAS = ANCLA + """

    # Alta de personal, horarios y turnos. Mismo camino que las zonas:
    # NEXHYDRO decide quien entra, asistencia decide que es valido.
    url(r'^v1/mobile/asistencia/personas/$',
        asis.personas, name='asistencia_personas'),
    url(r'^v1/mobile/asistencia/personas/(?P<pk>[0-9]+)/$',
        asis.persona, name='asistencia_persona'),
    url(r'^v1/mobile/asistencia/personas/(?P<pk>[0-9]+)/clave/$',
        asis.clave, name='asistencia_persona_clave'),
    url(r'^v1/mobile/asistencia/horarios/$',
        asis.horarios, name='asistencia_horarios'),
    url(r'^v1/mobile/asistencia/horarios/(?P<pk>[0-9]+)/$',
        asis.horario, name='asistencia_horario'),
    url(r'^v1/mobile/asistencia/turnos/$',
        asis.turnos, name='asistencia_turnos'),"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del proyecto NEXHYDRO (la que tiene src/)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = args.raiz.rstrip('/') or '.'
    vista = os.path.join(raiz, 'src/apps/core/asistencia_remota.py')
    urls = os.path.join(raiz, 'src/apps/api/urls.py')

    for r in (vista, urls):
        if not os.path.exists(r):
            print('no encuentro %s: aplica antes parche_nexhydro_zonas_api.py' % r,
                  file=sys.stderr)
            return 2

    with io.open(vista, encoding='utf-8') as f:
        v = f.read()
    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    plan = []

    # --- la vista ---------------------------------------------------------
    if 'def personas(request)' in v:
        print('OK  las vistas ya estan en asistencia_remota.py')
    elif 'def _llamar(' not in v or 'def trabajadores(request)' not in v:
        print('NO SE TOCA NADA. asistencia_remota.py no es el que dejo el '
              'parche de zonas: no veo _llamar o trabajadores.', file=sys.stderr)
        return 1
    else:
        plan.append(('editar', vista, v.rstrip('\n') + '\n' + VISTAS))

    # --- las rutas --------------------------------------------------------
    if 'asistencia_personas' in s:
        print('OK  las rutas ya estan en api/urls.py')
    elif s.count(ANCLA) != 1:
        print('NO SE TOCA NADA. Esperaba encontrar una vez la ruta de '
              'trabajadores y la encontre %d.' % s.count(ANCLA), file=sys.stderr)
        print('  (aplica antes parche_nexhydro_zonas_api.py)', file=sys.stderr)
        return 1
    else:
        plan.append(('editar', urls, s.replace(ANCLA, NUEVAS, 1)))

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

    # Compilar antes de escribir. Esto NO prueba que Django arranque -los
    # fallos de import no se ven aqui, y anoche uno de esos tumbo la API-,
    # pero descarta el otro fallo, que fue un SyntaxError.
    for _a, ruta, contenido in plan:
        try:
            compile(contenido, ruta, 'exec')
        except SyntaxError as e:
            print('NO SE TOCA NADA. %s no seria Python valido: linea %s, %s'
                  % (ruta, e.lineno, e.msg), file=sys.stderr)
            return 1

    print('')
    for accion, ruta, _c in plan:
        print('%-7s %s' % (accion, ruta))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    print('')
    for accion, ruta, contenido in plan:
        shutil.copy2(ruta, ruta + '.bak_personas')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora, y ojo: up -d --force-recreate, NO restart.')
    print('Un restart no vuelve a leer el .env.')
    print('')
    print('    cd %s' % raiz)
    print('    sudo docker compose up -d --force-recreate jurp_web')
    print('')
    print('Y en cuanto termine, ANTES de nada mas:')
    print('')
    print("    curl -s -o /dev/null -w '%{http_code}\\n' \\")
    print('      https://sistema.jriegopresurizado.org.pe/api/v1/mobile/asistencia/personas/')
    print('')
    print('401 es la respuesta buena. Si sale 500 o 502, la vuelta atras:')
    print('')
    print('    cp %s.bak_personas %s' % (urls, urls))
    print('    cp %s.bak_personas %s' % (vista, vista))
    print('    cd %s && sudo docker compose up -d --force-recreate jurp_web' % raiz)
    return 0


if __name__ == '__main__':
    sys.exit(main())
