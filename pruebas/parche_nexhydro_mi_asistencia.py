#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""«Mi asistencia»: marcar desde PLUVIRA con la sesion de NEXHYDRO.

Tercera pieza del cambio a una sola cuenta. La primera
(parche_asistencia_marcar_proxy.py) tiene que estar aplicada y respondiendo
401 antes de esto.

LA REGLA QUE SOSTIENE TODO ESTO
    Estas vistas marcan SIEMPRE por `request.user`, y NO aceptan ningun
    trabajador en la peticion. Nunca. Ni como campo del cuerpo, ni como
    parametro de consulta.

    Si lo aceptaran, cualquiera con una sesion de PLUVIRA podria marcarle la
    entrada a otro: bastaria con cambiar un nombre en la llamada. Como la
    cuenta de servicio tiene permiso para marcar por cualquiera al otro lado,
    ESTA ES LA UNICA LINEA que impide eso. Por eso el nombre del trabajador
    se pone aqui, a partir de la sesion, y lo que venga del cliente con ese
    nombre se ignora.

QUIEN PUEDE
    Cualquiera con sesion de PLUVIRA, no solo gerencia: marcar su propia
    asistencia no es administrar nada. Por eso estas vistas NO llevan
    EsGerencia, al contrario que las de zonas y personal.

    Quien no tenga ficha de asistencia recibe un 404 con un mensaje que lo
    dice -«pide a administracion que te de de alta»- y no un error tecnico.

EL EMPAREJAMIENTO
    Por nombre de usuario. `cherrera` en NEXHYDRO es `cherrera` en
    asistencia, que es justo lo que deja igual el importador de la pantalla
    de Personal. No hay tabla de correspondencias que mantener ni DNI que
    rellenar, y eso es lo que hace que esto funcione hoy y no cuando alguien
    termine de cargar documentos.
"""
from __future__ import print_function

import argparse
import io
import os
import shutil
import sys


VISTAS = u'''

# ---------------------------------------------------------------------------
# Mi asistencia: lo que marca la persona desde PLUVIRA
# ---------------------------------------------------------------------------
# AQUI NO VA EsGerencia. Marcar lo propio no es administrar: lo hace
# cualquiera con sesion. Lo que sustituye al permiso es algo mas estricto:
# estas vistas solo pueden operar sobre QUIEN LLAMA.
from rest_framework.permissions import IsAuthenticated   # noqa: E402

TIEMPO_FOTO = 60  # segundos: una marca lleva dos fotos


def _yo(request):
    """El nombre de usuario de quien tiene la sesion. Nunca el que mande el cliente.

    Es la unica linea que impide que alguien le marque la entrada a otro: al
    otro lado, la cuenta de servicio puede marcar por cualquiera.
    """
    return (request.user.get_username() or '')[:150]


def _sin_ficha():
    return Response(
        {'ok': False, 'codigo': 'SIN_FICHA',
         'mensaje': 'Todavia no tienes ficha de asistencia. Pide a '
                    'administracion de la JURP que te de de alta.'},
        status=404)


def _mio(request, metodo, ruta, parametros=None, campos=None, archivos=None):
    """Una llamada a asistencia en nombre de quien tiene la sesion.

    Camino unico para las tres vistas de «mi asistencia», para que el 404 de
    «no tienes ficha» se traduzca igual en todas. `_llamar` no sirve aqui:
    convierte cualquier 4xx en un 400 generico, y esa respuesta llegaria a la
    persona como «El sistema de asistencia respondio 404», que no le dice
    nada a nadie.
    """
    base, token = _config()
    if not base or not token:
        return Response(
            {'ok': False,
             'detail': 'La integracion con asistencia no esta configurada en '
                       'este servidor (ASISTENCIA_URL / ASISTENCIA_TOKEN).'},
            status=503)

    cabeceras = {'Authorization': 'Token ' + token, 'X-Actor': _yo(request)}
    # El celular se identifica igual que en la app de asistencia suelta: son
    # las cabeceras que mira `verificar_dispositivo` al otro lado.
    for cab in ('HTTP_X_DEVICE_ID', 'HTTP_X_DEVICE_MODEL', 'HTTP_X_DEVICE_PLATFORM'):
        valor = request.META.get(cab)
        if valor:
            cabeceras[cab[5:].replace('_', '-').title()] = valor[:200]

    try:
        res = requests.request(metodo, base + ruta, params=parametros or None,
                               data=campos or None, files=archivos or None,
                               headers=cabeceras,
                               timeout=TIEMPO_FOTO if archivos else TIEMPO_MAXIMO)
    except requests.RequestException:
        return Response({'ok': False,
                         'detail': 'No se pudo contactar con el sistema de '
                                   'asistencia.'}, status=502)

    try:
        datos = res.json()
    except ValueError:
        datos = None

    # 201 (aceptada) y 422 (rechazada por una regla) son las dos respuestas
    # normales de una marca: las dos llevan cuerpo y las dos pasan tal cual
    # para que la app enseñe el motivo.
    if res.status_code in (200, 201, 422) and datos is not None:
        return Response(datos, status=res.status_code)
    if res.status_code == 404:
        return _sin_ficha()
    if res.status_code in (401, 403):
        # Aqui no es que a la persona le falte permiso -ya paso por la sesion
        # de PLUVIRA-: es que la cuenta de servicio esta mal.
        return Response({'ok': False,
                         'detail': 'La cuenta de servicio de asistencia no '
                                   'tiene acceso: revise ASISTENCIA_TOKEN.'},
                        status=502)
    detalle = ''
    if isinstance(datos, dict):
        detalle = datos.get('mensaje') or datos.get('detail') or ''
    return Response({'ok': False,
                     'detail': detalle or ('El sistema de asistencia respondio '
                                           '%s.' % res.status_code)},
                    status=502 if res.status_code >= 500 else 400)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def mi_perfil(request):
    """Mi ficha: zonas donde puedo marcar, reglas, turno de hoy y marcas."""
    return _mio(request, 'GET', '/admin/marcar/perfil/',
                {'trabajador': _yo(request)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def mi_historial(request):
    parametros = {'trabajador': _yo(request)}
    for nombre in ('desde', 'hasta'):
        valor = request.GET.get(nombre)
        if valor:
            parametros[nombre] = valor
    return _mio(request, 'GET', '/admin/marcar/historial/', parametros)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mi_marcar(request):
    """Registrar mi entrada o salida.

    `trabajador` lo pone esta vista con la sesion. Si el cliente manda uno,
    se descarta: ese campo se construye aqui, no se copia.
    """
    campos = {'trabajador': _yo(request)}
    for clave in request.POST:
        if clave == 'trabajador':
            continue
        campos[clave] = request.POST[clave]

    archivos = {}
    for clave in request.FILES:
        f = request.FILES[clave]
        archivos[clave] = (f.name, f, getattr(f, 'content_type', None))

    return _mio(request, 'POST', '/admin/marcar/', campos=campos, archivos=archivos)
'''


ANCLA = """    url(r'^v1/mobile/asistencia/turnos/$',
        asis.turnos, name='asistencia_turnos'),"""

NUEVAS = ANCLA + """

    # Mi asistencia: lo que marca la persona desde PLUVIRA, con su sesion de
    # siempre. Sin EsGerencia -marcar lo propio no es administrar- y sin
    # aceptar nunca un trabajador en la peticion.
    url(r'^v1/mobile/asistencia/mi/perfil/$',
        asis.mi_perfil, name='asistencia_mi_perfil'),
    url(r'^v1/mobile/asistencia/mi/historial/$',
        asis.mi_historial, name='asistencia_mi_historial'),
    url(r'^v1/mobile/asistencia/mi/marcar/$',
        asis.mi_marcar, name='asistencia_mi_marcar'),"""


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
            print('no encuentro %s: aplica antes parche_nexhydro_personas_api.py' % r,
                  file=sys.stderr)
            return 2

    with io.open(vista, encoding='utf-8') as f:
        v = f.read()
    with io.open(urls, encoding='utf-8') as f:
        s = f.read()

    plan = []

    if 'def mi_marcar(request)' in v:
        print('OK  las vistas ya estan en asistencia_remota.py')
    elif 'def turnos(request)' not in v or 'def _llamar(' not in v:
        print('NO SE TOCA NADA. asistencia_remota.py no es el que dejo el '
              'parche de personal.', file=sys.stderr)
        return 1
    else:
        plan.append(('editar', vista, v.rstrip('\n') + '\n' + VISTAS))

    if 'asistencia_mi_marcar' in s:
        print('OK  las rutas ya estan en api/urls.py')
    elif s.count(ANCLA) != 1:
        print('NO SE TOCA NADA. Esperaba encontrar una vez la ruta de turnos '
              'y la encontre %d.' % s.count(ANCLA), file=sys.stderr)
        return 1
    else:
        plan.append(('editar', urls, s.replace(ANCLA, NUEVAS, 1)))

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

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
        shutil.copy2(ruta, ruta + '.bak_mi')
        with io.open(ruta, 'w', encoding='utf-8') as f:
            f.write(contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora -up -d --force-recreate, NO restart-:')
    print('')
    print('    cd %s && sudo docker compose up -d --force-recreate jurp_web' % raiz)
    print('    sleep 8')
    print("    curl -s -o /dev/null -w 'area: %{http_code}\\n' \\")
    print('      https://sistema.jriegopresurizado.org.pe/api/v1/mobile/asistencia/area/')
    print("    curl -s -o /dev/null -w 'mi:   %{http_code}\\n' \\")
    print('      https://sistema.jriegopresurizado.org.pe/api/v1/mobile/asistencia/mi/perfil/')
    print('')
    print('Las dos 401. `area` es el canario: ya funcionaba antes.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
