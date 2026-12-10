#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Revisa si la estacion YUGOSLAVIA esta mandando datos.

Solo lee. No escribe nada, no toca ninguna tabla.

Uso, dentro del contenedor de NEXHYDRO:

    sudo docker exec -i jurp_web python - < revisar_yugoslavia.py

o, si el archivo ya esta dentro del contenedor:

    sudo docker exec jurp_web python /tmp/revisar_yugoslavia.py

Se le puede pasar otro nombre:

    ... python - yugoslav < revisar_yugoslavia.py
"""

import os
import re
import sys

BUSCADO = 'yugoslav'
for arg in sys.argv[1:]:
    if not arg.startswith('-'):
        BUSCADO = arg.lower()
        break


def arrancar_django():
    """Levanta Django leyendo el settings del propio manage.py."""
    import django
    aqui = os.getcwd()
    sys.path.insert(0, aqui)
    ruta = os.path.join(aqui, 'manage.py')
    if not os.path.exists(ruta):
        raise SystemExit(
            'No encuentro manage.py en %s. Corre esto desde el directorio '
            'del proyecto dentro del contenedor.' % aqui)
    texto = open(ruta).read()
    hallazgo = re.search(
        r"""DJANGO_SETTINGS_MODULE["']\s*,\s*["']([^"']+)""", texto)
    if not hallazgo:
        raise SystemExit('manage.py no declara DJANGO_SETTINGS_MODULE.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', hallazgo.group(1))
    django.setup()


def etiqueta(modelo):
    """Devuelve 'app.Modelo'. Django 1.8 no trae ese atajo en _meta."""
    meta = modelo._meta
    return '%s.%s' % (meta.app_label, meta.object_name)


def hijos_de(modelo):
    """Modelos que apuntan a este, en Django 1.8 y en los nuevos."""
    salida = []
    meta = modelo._meta
    if hasattr(meta, 'get_fields'):
        for campo in meta.get_fields():
            if getattr(campo, 'auto_created', False) and not campo.concrete:
                salida.append((campo.related_model, campo.field.name))
    else:                                    # Django viejo
        for rel in meta.get_all_related_objects():
            salida.append((rel.model, rel.field.name))
    return salida


def main():
    arrancar_django()

    from django.apps import apps
    from django.db import models as M
    from django.utils import timezone

    ahora = timezone.now()

    encontrados = []
    for modelo in apps.get_models():
        if not hasattr(modelo, 'objects'):
            continue
        for campo in modelo._meta.fields:
            if not isinstance(campo, (M.CharField, M.TextField)):
                continue
            try:
                filtro = {campo.name + '__icontains': BUSCADO}
                objetos = list(modelo.objects.filter(**filtro)[:5])
            except Exception:
                continue
            if objetos:
                for obj in objetos:
                    encontrados.append((modelo, campo.name, obj))
                break

    if not encontrados:
        print('NADA: ningun registro contiene %r en un campo de texto.'
              % BUSCADO)
        return

    for modelo, campo, obj in encontrados:
        print('')
        print('== %s  pk=%s  (%s)  %s'
              % (etiqueta(modelo), obj.pk, campo, str(obj)[:60]))

        hubo = False
        for hijo, nombre_fk in hijos_de(modelo):
            fechas = [c.name for c in hijo._meta.fields
                      if isinstance(c, (M.DateTimeField, M.DateField))]
            if not fechas:
                continue
            # Si hay varias fechas, la de la medicion suele llamarse asi.
            preferidas = [f for f in fechas
                          if any(p in f for p in
                                 ('fecha', 'hora', 'time', 'medicion',
                                  'lectura', 'registro'))]
            columna = (preferidas or fechas)[0]
            try:
                qs = hijo.objects.filter(**{nombre_fk: obj})
                cuantos = qs.count()
                ultimo = qs.order_by('-' + columna).first()
            except Exception as e:
                print('   %-40s no se pudo consultar: %s'
                      % (etiqueta(hijo), e))
                continue
            if not cuantos:
                continue
            hubo = True
            valor = getattr(ultimo, columna, None)
            atraso = ''
            try:
                if valor is not None:
                    dif = ahora - valor if timezone.is_aware(valor) else None
                    if dif is not None:
                        horas = dif.days * 24 + dif.seconds // 3600
                        atraso = '  (hace %d d %d h)' % (horas // 24, horas % 24)
            except Exception:
                pass
            print('   %-40s %8d reg.  ultimo %s = %s%s'
                  % (etiqueta(hijo), cuantos, columna, valor, atraso))

            # Las ultimas cinco, para ver si llegan o si llegan vacias.
            for fila in qs.order_by('-' + columna)[:5]:
                numeros = []
                for c in fila._meta.fields:
                    if isinstance(c, (M.FloatField, M.DecimalField,
                                      M.IntegerField)) and c.name != 'id':
                        numeros.append('%s=%s' % (c.name,
                                                  getattr(fila, c.name, None)))
                print('        %s  %s' % (getattr(fila, columna, None),
                                          ' '.join(numeros[:6])))

        if not hubo:
            print('   sin tablas de lecturas asociadas a este registro')


if __name__ == '__main__':
    main()
