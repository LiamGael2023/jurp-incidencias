#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""De donde salen las alertas de lluvia de una estacion.

Solo lee. No escribe nada.

Hay dos caminos que crean un RainAlerts:

  a) el servicio que lee la telemetria Davis
     (davis/services/rain_alerts.py), y
  b) una vista donde un ESP32 las postea el mismo
     (api/views/telemetry_jurp.py, ruta esp32-rain-alerts).

Cual de los dos creo las alertas recientes decide si hay que
mandar un tecnico al campo o no: si fue el ESP32, ese aparato
esta vivo y con senal, y lo unico muerto es la consola Davis.

Este script imprime las ultimas alertas con TODOS sus campos,
para que se vea cual camino las hizo, y de paso cuenta alertas
por dia frente a lecturas crudas por dia.

Uso:

    sudo docker exec -i jurp_web python - < origen_alertas.py
    sudo docker exec -i jurp_web python - 912 < origen_alertas.py
"""

import os
import re
import sys

MEDIDOR = 899
for arg in sys.argv[1:]:
    if arg.isdigit():
        MEDIDOR = int(arg)
        break


def arrancar_django():
    import django
    aqui = os.getcwd()
    sys.path.insert(0, aqui)
    ruta = os.path.join(aqui, 'manage.py')
    if not os.path.exists(ruta):
        raise SystemExit('No encuentro manage.py en %s.' % aqui)
    hallazgo = re.search(
        r"""DJANGO_SETTINGS_MODULE["']\s*,\s*["']([^"']+)""",
        open(ruta).read())
    if not hallazgo:
        raise SystemExit('manage.py no declara DJANGO_SETTINGS_MODULE.')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', hallazgo.group(1))
    django.setup()


def titulo(texto):
    print('')
    print(texto)
    print('-' * len(texto))


def main():
    arrancar_django()

    from django.apps import apps
    from django.db.models import Max, Count

    Alerta = apps.get_model('davis', 'RainAlerts')
    Raw = apps.get_model('davis', 'RawDavis')
    Medidor = apps.get_model('core', 'Medidor')

    def fk_a_medidor(modelo):
        for campo in modelo._meta.fields:
            if campo.is_relation and campo.related_model is Medidor:
                return campo.name
        return None

    fkA = fk_a_medidor(Alerta)
    fkR = fk_a_medidor(Raw)
    if fkA is None or fkR is None:
        raise SystemExit('No encuentro la FK a core.Medidor.')

    ultimoRaw = (Raw.objects.filter(**{fkR: MEDIDOR})
                 .aggregate(x=Max('collect_time'))['x'])

    titulo('Campos que tiene una alerta')
    for campo in Alerta._meta.fields:
        print('  %-28s %s' % (campo.name, campo.__class__.__name__))

    titulo('Ultimas 8 alertas del medidor %s, enteras' % MEDIDOR)
    print('  (el ultimo dato crudo real es de %s)' % ultimoRaw)

    for fila in (Alerta.objects.filter(**{fkA: MEDIDOR})
                 .order_by('-occurred_at')[:8]):
        print('')
        for campo in Alerta._meta.fields:
            if campo.is_relation:
                valor = getattr(fila, campo.name + '_id', None)
            else:
                valor = getattr(fila, campo.name, None)
            print('    %-26s %s' % (campo.name, valor))
        # El estado, si lo tiene, suele decir como se proceso.
        estado = getattr(fila, 'status', None)
        if estado is not None:
            try:
                for campo in estado._meta.fields:
                    print('    status.%-19s %s'
                          % (campo.name, getattr(estado, campo.name, None)))
            except Exception:
                pass

    titulo('Alertas por dia frente a lecturas crudas por dia')
    print('  dia          alertas   lecturas crudas')

    def porDia(qs, columna):
        cuenta = {}
        for valor in qs.values_list(columna, flat=True):
            if valor is None:
                continue
            cuenta[valor.strftime('%Y-%m-%d')] = \
                cuenta.get(valor.strftime('%Y-%m-%d'), 0) + 1
        return cuenta

    import datetime
    from django.utils import timezone
    desde = timezone.now() - datetime.timedelta(days=12)

    alertasDia = porDia(
        Alerta.objects.filter(**{fkA: MEDIDOR, 'occurred_at__gte': desde}),
        'occurred_at')
    crudasDia = porDia(
        Raw.objects.filter(**{fkR: MEDIDOR, 'collect_time__gte': desde}),
        'collect_time')

    for dia in sorted(set(list(alertasDia) + list(crudasDia))):
        print('  %s %9d %17d'
              % (dia, alertasDia.get(dia, 0), crudasDia.get(dia, 0)))

    print('')
    print('  Dias con alertas pero CERO lecturas crudas = alertas fantasma.')


if __name__ == '__main__':
    main()
