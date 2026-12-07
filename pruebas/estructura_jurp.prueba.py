# -*- coding: utf-8 -*-
"""Prueba de estructura_jurp.py contra una base de datos de verdad (sqlite).

    python3 pruebas/estructura_jurp.prueba.py

Levanta un Django minimo con el mismo modelo `Oficina` del SGD, siembra
las siete oficinas de ejemplo que hay hoy en el servidor con sus usuarios,
y corre el script dos veces: en simulacion -que no debe guardar nada- y
aplicandolo -que no debe perder ningun usuario ni dejar nada colgando-.
"""
import io
import os
import sys
import tempfile

import django
from django.conf import settings

AQUI = os.path.dirname(os.path.abspath(__file__))
GUION = os.path.join(AQUI, 'estructura_jurp.py')

# Una app `tramite` de verdad en una carpeta temporal, con lo justo del
# modelo real: asi el ORM se comporta como en el servidor.
MODELOS = """
from django.db import models


class Oficina(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=200)
    siglas = models.CharField(max_length=30)
    padre = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT,
                              related_name='hijas')
    es_mesa_partes = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['nombre']


class Usuario(models.Model):
    username = models.CharField(max_length=50)
    oficina = models.ForeignKey(Oficina, null=True, on_delete=models.PROTECT,
                                related_name='usuarios')
"""

raiz = tempfile.mkdtemp(prefix='sgd-prueba-')
os.makedirs(os.path.join(raiz, 'tramite'))
for nombre, texto in (('__init__.py', ''), ('models.py', MODELOS)):
    with io.open(os.path.join(raiz, 'tramite', nombre), 'w', encoding='utf-8') as f:
        f.write(texto)
sys.path.insert(0, raiz)

settings.configure(
    DEBUG=True,
    DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
    INSTALLED_APPS=['tramite'],
    USE_TZ=True,
    DEFAULT_AUTO_FIELD='django.db.models.AutoField',
)
django.setup()

from tramite.models import Oficina, Usuario  # noqa: E402

from django.core.management import call_command  # noqa: E402
call_command('migrate', run_syncdb=True, verbosity=0)

# Lo que hay hoy en el servidor, tal cual lo imprimio el shell.
SEMILLA = [
    ('GG', 'GG', 'Gerencia General', None, False, 1),
    ('GO', 'GO', 'Gerencia de Operaciones', 'GG', False, 3),
    ('GT', 'GT', 'Gerencia Técnica', 'GG', False, 2),
    ('MP', 'MP', 'Mesa de Partes', 'GG', True, 1),
    ('OA', 'OA', 'Oficina de Administración', 'GG', False, 2),
    ('OAJ', 'OAJ', 'Oficina de Asesoría Jurídica', 'GG', False, 2),
    ('AC', 'AC', 'Archivo Central', 'OA', False, 1),
]


def sembrar():
    Usuario.objects.all().delete()
    Oficina.objects.update(padre=None)  # el padre es PROTECT: soltarlo antes
    Oficina.objects.all().delete()
    for codigo, siglas, nombre, padre, mesa, cuantos in SEMILLA:
        o = Oficina.objects.create(codigo=codigo, siglas=siglas, nombre=nombre,
                                   es_mesa_partes=mesa)
        for i in range(cuantos):
            Usuario.objects.create(username='%s%d' % (codigo.lower(), i + 1), oficina=o)
    for codigo, _s, _n, padre, _m, _c in SEMILLA:
        if padre:
            o = Oficina.objects.get(codigo=codigo)
            o.padre = Oficina.objects.get(codigo=padre)
            o.save()


def correr_guion(aplicar):
    os.environ.pop('SGD_APLICAR', None)
    if aplicar:
        os.environ['SGD_APLICAR'] = '1'
    salida = io.StringIO()
    antes = sys.stdout
    sys.stdout = salida
    try:
        codigo = compile(io.open(GUION, encoding='utf-8').read(), GUION, 'exec')
        exec(codigo, {'__name__': '__main__'})
    finally:
        sys.stdout = antes
    return salida.getvalue()


fallos = []


def comprobar(que, cond):
    print(('ok   ' if cond else 'FALLO') + '  ' + que)
    if not cond:
        fallos.append(que)


# --- en simulacion no se guarda nada ------------------------------------
sembrar()
antes = {(o.codigo, o.siglas, o.nombre, o.padre_id) for o in Oficina.objects.all()}
texto = correr_guion(aplicar=False)
despues = {(o.codigo, o.siglas, o.nombre, o.padre_id) for o in Oficina.objects.all()}
comprobar('la simulacion no toca la base', antes == despues)
comprobar('la simulacion lo dice', 'SIMULACION' in texto)
comprobar('la simulacion ensena el arbol que quedaria', 'Desarrollo Agrícola' in texto)
comprobar('avisa de las que convierte', 'Oficina de Administración' in texto and '->' in texto)

# --- aplicado -----------------------------------------------------------
sembrar()
usuarios_antes = {u.username: u.oficina.codigo for u in Usuario.objects.select_related('oficina')}
texto = correr_guion(aplicar=True)
comprobar('dice que guardo', 'Guardado.' in texto)
comprobar('quedan 23 oficinas', Oficina.objects.count() == 23)

por_codigo = {o.codigo: o for o in Oficina.objects.all()}
comprobar('la raiz es la Asamblea General',
          por_codigo['AG'].padre_id is None and
          Oficina.objects.filter(padre__isnull=True).count() == 1)
comprobar('Gerencia Técnica cuelga del Consejo Directivo',
          por_codigo['GT'].padre_id == por_codigo['CD'].pk)
comprobar('Administración cuelga de Gerencia Técnica',
          por_codigo['ADM'].padre_id == por_codigo['GT'].pk)
comprobar('Mesa de Partes cuelga de Administración',
          por_codigo['MP'].padre_id == por_codigo['ADM'].pk)
comprobar('Archivo Central sigue bajo Administración',
          por_codigo['AC'].padre_id == por_codigo['ADM'].pk)
comprobar('Laboratorio cuelga de Desarrollo Agrícola',
          por_codigo['LAB'].padre_id == por_codigo['DAG'].pk)
comprobar('Mesa de Partes sigue marcada como tal', por_codigo['MP'].es_mesa_partes)
comprobar('no quedo ninguna oficina de ejemplo',
          not Oficina.objects.filter(codigo__in=['GG', 'GO', 'OA', 'OAJ']).exists())

# Nadie se queda sin oficina, y los trece siguen donde estaban.
equivale = {'GG': 'CD', 'GO': 'OYM', 'OA': 'ADM', 'OAJ': 'AL', 'GT': 'GT', 'MP': 'MP', 'AC': 'AC'}
movidos = {u.username: u.oficina.codigo for u in Usuario.objects.select_related('oficina')}
# En el servidor hay 13 usuarios, pero uno no tiene oficina (el del sistema);
# la semilla reproduce los 12 que si la tienen.
comprobar('los 12 usuarios con oficina la conservan',
          len(movidos) == 12 and all(movidos.values()))
comprobar('cada usuario quedo en la oficina equivalente',
          all(movidos[n] == equivale[c] for n, c in usuarios_antes.items()))

# Nada huerfano: todas llegan a la raiz.
def llega_a_la_raiz(o, vistos=None):
    vistos = vistos or set()
    while o.padre_id:
        if o.pk in vistos:
            return False
        vistos.add(o.pk)
        o = por_codigo_pk[o.padre_id]
    return o.codigo == 'AG'


por_codigo_pk = {o.pk: o for o in Oficina.objects.all()}
comprobar('ninguna oficina queda suelta ni en bucle',
          all(llega_a_la_raiz(o) for o in Oficina.objects.all()))

# --- correrlo dos veces no cambia nada ----------------------------------
estado = {(o.codigo, o.siglas, o.nombre, o.padre_id) for o in Oficina.objects.all()}
texto = correr_guion(aplicar=True)
comprobar('correrlo otra vez no cambia nada',
          estado == {(o.codigo, o.siglas, o.nombre, o.padre_id) for o in Oficina.objects.all()})
comprobar('y la segunda vez no dice que crea nada', 'SE CREAN' not in texto)

# --- una oficina ajena no se toca ---------------------------------------
Oficina.objects.create(codigo='XYZ', siglas='XYZ', nombre='Oficina de otro sistema')
texto = correr_guion(aplicar=True)
comprobar('una oficina ajena se deja y se avisa',
          Oficina.objects.filter(codigo='XYZ').exists() and 'NO ESTAN EN EL ORGANIGRAMA' in texto)

print('')
print('%d FALLO(S)' % len(fallos) if fallos else 'todo bien')
sys.exit(1 if fallos else 0)
