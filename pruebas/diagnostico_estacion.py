#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Diagnostico de una estacion Davis que dejo de enviar datos.

Solo lee. No escribe nada.

Responde tres preguntas, en este orden:

  1. żMurio solo esta estacion, o se cayeron varias a la vez?
     Si varias cortan a la misma hora, el problema es el colector
     o el enlace, y mandar un tecnico al campo no sirve de nada.

  2. żComo murio? De golpe, o fue espaciando los envios?
     Un corte limpio apunta a energia o a modem. Una agonia
     lenta apunta a bateria descargandose o a senal.

  3. żQue decia el ultimo registro completo?
     Todos los campos, por si el equipo guarda voltaje de bateria,
     que es lo que decide si el tecnico lleva bateria o no.

Uso:

    sudo docker exec -i jurp_web python - < diagnostico_estacion.py

Por defecto mira el medidor 899 (YUGOSLAVIA). Para otro:

    sudo docker exec -i jurp_web python - 912 < diagnostico_estacion.py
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
    from django.utils import timezone
    import datetime

    Raw = apps.get_model('davis', 'RawDavis')
    Medidor = apps.get_model('core', 'Medidor')

    # El nombre del campo que apunta al medidor, sin adivinarlo.
    fk = None
    for campo in Raw._meta.fields:
        if campo.is_relation and campo.related_model is Medidor:
            fk = campo.name
            break
    if fk is None:
        raise SystemExit('RawDavis no tiene FK a core.Medidor.')

    ahora = timezone.now()

    def antiguedad(cuando):
        if cuando is None:
            return '-'
        try:
            dif = ahora - cuando
        except TypeError:
            return 'sin zona horaria'
        horas = dif.days * 24 + dif.seconds // 3600
        return '%3d d %2d h' % (horas // 24, horas % 24)

    # ---------------------------------------------------------------
    titulo('1. Ultimo dato de CADA estacion (las mudas, arriba)')

    porEstacion = (Raw.objects
                   .values(fk)
                   .annotate(ultimo=Max('collect_time'), n=Count('id'))
                   .order_by('ultimo'))

    nombres = dict(Medidor.objects.values_list('id', 'nombre'))
    for fila in porEstacion:
        pk = fila[fk]
        marca = '  <<<' if pk == MEDIDOR else ''
        print('  %-28s pk=%-5s %12s reg.  ultimo %s  hace %s%s'
              % (nombres.get(pk, '?')[:28], pk, fila['n'],
                 fila['ultimo'], antiguedad(fila['ultimo']), marca))

    mudas = [f for f in porEstacion
             if f['ultimo'] and (ahora - f['ultimo']).days >= 1]
    print('')
    print('  %d de %d estaciones llevan mas de un dia sin reportar.'
          % (len(mudas), len(porEstacion)))
    if len(mudas) > 1:
        horas = sorted(set(f['ultimo'].strftime('%Y-%m-%d %H')
                           for f in mudas))
        print('  Horas de corte distintas: %s' % ', '.join(horas))
        print('  OJO: si varias cortan a la misma hora, el problema NO')
        print('       esta en el campo sino en quien las lee.')

    # ---------------------------------------------------------------
    titulo('2. Ultimas 48 horas de vida del medidor %s' % MEDIDOR)

    ultimo = (Raw.objects.filter(**{fk: MEDIDOR})
              .aggregate(x=Max('collect_time'))['x'])
    if ultimo is None:
        print('  Ese medidor no tiene ningun registro.')
        return

    desde = ultimo - datetime.timedelta(hours=48)
    recientes = list(Raw.objects
                     .filter(**{fk: MEDIDOR, 'collect_time__gte': desde})
                     .order_by('collect_time'))

    porHora = {}
    for fila in recientes:
        clave = fila.collect_time.strftime('%d/%m %H')
        porHora[clave] = porHora.get(clave, 0) + 1

    print('  envios por hora (lo normal es un numero parejo):')
    for clave in sorted(porHora):
        print('    %s h  %4d  %s' % (clave, porHora[clave],
                                     '#' * min(porHora[clave], 60)))

    # ---------------------------------------------------------------
    titulo('3. El ultimo registro, entero')

    final = (Raw.objects.filter(**{fk: MEDIDOR})
             .order_by('-collect_time').first())
    for campo in final._meta.fields:
        valor = getattr(final, campo.name, None)
        print('  %-28s %s' % (campo.name, valor))

    # ---------------------------------------------------------------
    titulo('4. Alertas emitidas DESPUES del ultimo dato real')

    try:
        Alerta = apps.get_model('davis', 'RainAlerts')
    except LookupError:
        print('  No existe davis.RainAlerts.')
        return

    fkA = None
    for campo in Alerta._meta.fields:
        if campo.is_relation and campo.related_model is Medidor:
            fkA = campo.name
            break
    if fkA is None:
        print('  RainAlerts no apunta a core.Medidor.')
        return

    fantasmas = (Alerta.objects
                 .filter(**{fkA: MEDIDOR, 'occurred_at__gt': ultimo})
                 .order_by('-occurred_at'))
    print('  %d alertas posteriores al ultimo dato real (%s).'
          % (fantasmas.count(), ultimo))
    for fila in fantasmas[:10]:
        print('    %s  rainfall_mm=%s'
              % (fila.occurred_at, getattr(fila, 'rainfall_mm', '?')))


if __name__ == '__main__':
    main()
