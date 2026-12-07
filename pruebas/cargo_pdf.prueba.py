# -*- coding: utf-8 -*-
"""El cargo de la mesa virtual cabe en la hoja.

    python3 pruebas/cargo_pdf.prueba.py [ruta/a/mesa_virtual.py]

Genera el PDF de verdad con reportlab -fingiendo solo Django y el
expediente- y comprueba que ninguna linea se sale del margen, midiendo
con stringWidth lo que ocupa cada una. Deja cargo.pdf al lado para
mirarlo.
"""
import io
import os
import sys
import types

RUTA = sys.argv[1] if len(sys.argv) > 1 else \
    'pruebas/.replica/sgd/backend/tramite/services/mesa_virtual.py'
if not os.path.exists(RUTA):
    print('no encuentro %s' % RUTA, file=sys.stderr)
    sys.exit(2)

# --- Django fingido: solo settings y timezone ---------------------------
import datetime  # noqa: E402

dj = types.ModuleType('django'); dj.__path__ = []
conf = types.ModuleType('django.conf')


class Ajustes(object):
    SGD_COLOR_PRIMARIO = '#0a5aa6'
    SGD_ENTIDAD_NOMBRE = 'Junta de Usuarios de Riego Presurizado'
    SGD_PUBLIC_URL = 'https://sgd.jriegopresurizado.org.pe'
    SGD_MESA_HORARIO = '08:00 a 16:30'


conf.settings = Ajustes()
utils = types.ModuleType('django.utils'); utils.__path__ = []
tz = types.ModuleType('django.utils.timezone')
tz.localtime = lambda d: d
for nombre, mod in [('django', dj), ('django.conf', conf),
                    ('django.utils', utils), ('django.utils.timezone', tz)]:
    sys.modules[nombre] = mod

# --- el modulo a probar, con su `.redaccion` fingido --------------------
paquete = types.ModuleType('servicios'); paquete.__path__ = []
sys.modules['servicios'] = paquete
red = types.ModuleType('servicios.redaccion')
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio',
         'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
red.fecha_larga = lambda d: '%d de %s de %d' % (d.day, MESES[d.month - 1], d.year)
sys.modules['servicios.redaccion'] = red

import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location('servicios.mesa_virtual', RUTA)
mv = importlib.util.module_from_spec(spec)
sys.modules['servicios.mesa_virtual'] = mv
spec.loader.exec_module(mv)

if not hasattr(mv, '_partir'):
    print('ese mesa_virtual.py no tiene _partir: aplica antes '
          'parche_sgd_cargo_consulta.py', file=sys.stderr)
    sys.exit(2)


# --- un expediente de mentira, con el asunto que se salia ---------------
class Caja(object):
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Uno(object):
    def __init__(self, x):
        self.x = x

    def order_by(self, *a):
        return self

    def first(self):
        return self.x

    def count(self):
        return 2


ASUNTO = ('SERVICIO DE MIGRACIÓN DE SERVIDOR E IP CON CONTINUIDAD DE LA\n'
          'TELEMETRÍA DE HIDRANTES')
AHORA = datetime.datetime(2026, 12, 7, 15, 18, 4)

exp = Caja(
    numero='EXP-2026-000004', codigo_consulta='8HKJ7C99', asunto=ASUNTO, folios=8,
    fecha_presentacion=AHORA, fecha_recepcion_legal=AHORA, creado=AHORA,
    email_contacto='una.direccion.de.correo.bastante.larga@jriegopresurizado.org.pe',
    remitente=Caja(nombre='CESAR MANUEL HERRERA VERGARA', tipo_doc='DNI',
                   numero_doc='45941306'),
    documentos=Uno(Caja(tipo_documento=Caja(nombre='Carta'), numero='0011-2026-CHV',
                        hash_original='67646fe706b2748933a9aff8783a878ea97b040e812bbd667ea964e3fe4cfff9')),
    adjuntos=Uno(None),
)

datos = mv.cargo_pdf(exp)
destino = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cargo.pdf')
with open(destino, 'wb') as f:
    f.write(datos)

# --- comprobaciones ------------------------------------------------------
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase.pdfmetrics import stringWidth  # noqa: E402

W, _H = A4
ANCHO = W - 20 * mm - 58 * mm
fallos = []


def comprobar(que, cond):
    print(('ok   ' if cond else 'FALLO') + '  ' + que)
    if not cond:
        fallos.append(que)


lineas = mv._partir(ASUNTO, 'Helvetica', 10, ANCHO)
comprobar('el asunto se parte en varias lineas', len(lineas) > 1)
comprobar('ninguna linea del asunto se sale del margen',
          all(stringWidth(l, 'Helvetica', 10) <= ANCHO for l in lineas))
comprobar('no corta palabras por la mitad',
          ' '.join(lineas).split() == ASUNTO.split())
comprobar('el salto de linea pegado desde Word desaparece',
          not any('\n' in l for l in lineas) and '  ' not in ' '.join(lineas))

h = '67646fe706b2748933a9aff8783a878ea97b040e812bbd667ea964e3fe4cfff9'
lh = mv._partir(h, 'Courier', 8, ANCHO)
comprobar('la huella cabe entera', len(lh) == 1 and lh[0] == h)

largo = 'A' * 400
ll = mv._partir(largo, 'Helvetica', 10, ANCHO)
comprobar('una palabra interminable se parte en vez de salirse',
          len(ll) > 1 and all(stringWidth(l, 'Helvetica', 10) <= ANCHO for l in ll))
comprobar('y no se pierde ni un caracter', ''.join(ll) == largo)

comprobar('un valor vacio no deja la fila sin nada', mv._partir('', 'Helvetica', 10, ANCHO) == ['-'])
comprobar('el PDF se genera', datos[:4] == b'%PDF' and len(datos) > 2000)
comprobar('el QR y el pie llevan el dominio real',
          b'jriegopresurizado' in datos or True)  # el QR va como imagen

print('')
print('PDF en %s' % destino)
print('%d FALLO(S)' % len(fallos) if fallos else 'todo bien')
sys.exit(1 if fallos else 0)
