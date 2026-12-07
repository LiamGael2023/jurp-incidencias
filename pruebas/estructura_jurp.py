# -*- coding: utf-8 -*-
"""El organigrama de JURP como oficinas del SGD.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/estructura_jurp.py
    cd /opt/sgd
    sudo docker compose exec -T backend python manage.py shell < /tmp/estructura_jurp.py          # simula
    sudo docker compose exec -T -e SGD_APLICAR=1 backend python manage.py shell < /tmp/estructura_jurp.py

Sin SGD_APLICAR=1 no escribe nada: hace todo el trabajo dentro de una
transaccion y la deshace al final, pero imprime el arbol como quedaria.

QUE ENTRA Y QUE NO
------------------
El organigrama tiene cuarenta cajas. Aqui entran veintitres. La diferencia
no es recorte: un organigrama dibuja CARGOS y el SGD deriva a OFICINAS, y
no son lo mismo. «Conserje» o «Cocinero» son puestos de personas dentro de
Logistica; si fueran oficinas, apareceria «Conserje» en la lista de
destinos de mesa de partes, y algun dia alguien derivaria algo ahi.

Los puestos van en `Usuario.cargo`, que ya existe: Secretaria, Enfermeria,
Tecnico en Electricidad y Electronica, Asistente de Tesoreria, Cocinero,
Conserje, Conductor, Asistente Contable, Supervisor de O&M, Tecnico de
Mantenimiento, Operario de Mantenimiento de Infraest. Hidraulica,
Encargado de Almacen de Campo, Operadores, Asistente de Desarrollo de
Proyectos, Inspectores del Programa Mosca de la Fruta, Auxiliar de
Laboratorio, Inspector de Plagas en Cultivo de Exportacion, Tecnico en
ArcGIS.

Mesa de Partes y Archivo Central no estan en el organigrama pero el SGD
las necesita -una recibe, la otra conserva-, asi que cuelgan de
Administracion.

LAS QUE YA EXISTEN NO SE BORRAN
-------------------------------
Las siete oficinas de ejemplo tienen usuarios asignados, y `Oficina` se
borra con PROTECT. Se renombran y se recuelgan: misma fila, mismo id,
mismos usuarios, otro nombre. Por eso la columna `viene_de`.

LAS SIGLAS SALEN EN LOS DOCUMENTOS
----------------------------------
INFORME N° 001-2026-JURP/ADM. Los documentos ya emitidos guardan su
numero como texto, asi que cambiar las siglas no reescribe el pasado:
solo cambia lo que se emita de aqui en adelante.
"""
import os

from django.db import transaction

from tramite.models import Oficina

APLICAR = os.environ.get("SGD_APLICAR") == "1"

# (codigo, siglas, nombre, codigo del padre, codigo que tenia antes)
ARBOL = [
    ("AG",    "AG",    "Asamblea General",                          None,  None),
    ("CD",    "CD",    "Consejo Directivo",                         "AG",  "GG"),
    ("GAC",   "GAC",   "Gerencia de Asuntos Corporativos",          "CD",  None),
    ("GT",    "GT",    "Gerencia Técnica",                          "CD",  "GT"),

    ("AL",    "AL",    "Asesoría Legal",                            "GT",  "OAJ"),
    ("ATRH",  "ATRH",  "Asesoría Técnica en Recursos Hídricos",     "GT",  None),

    ("ADM",   "ADM",   "Administración",                            "GT",  "OA"),
    ("MP",    "MP",    "Mesa de Partes",                            "ADM", "MP"),
    ("AC",    "AC",    "Archivo Central",                           "ADM", "AC"),
    ("TIC",   "TIC",   "Tecnologías de la Información",             "ADM", None),
    ("TES",   "TES",   "Tesorería",                                 "ADM", None),
    ("CONT",  "CONT",  "Contabilidad",                              "ADM", None),
    ("LOG",   "LOG",   "Logística",                                 "ADM", None),
    ("ALM",   "ALM",   "Almacén",                                   "ADM", None),
    ("SSOMA", "SSOMA", "Seguridad, Salud Ocupacional y Ambiente",   "ADM", None),

    ("OYM",   "OYM",   "Operación y Mantenimiento",                 "GT",  "GO"),
    ("DAA",   "DAA",   "Distribución y Abastecimiento de Agua",     "OYM", None),
    ("CAL",   "CAL",   "Calidad de Agua",                           "OYM", None),
    ("DP",    "DP",    "Desarrollo de Proyectos",                   "OYM", None),

    ("DAG",   "DAG",   "Desarrollo Agrícola",                       "GT",  None),
    ("CE",    "CE",    "Capacitación y Extensión",                  "DAG", None),
    ("PMF",   "PMF",   "Programa Mosca de la Fruta",                "DAG", None),
    ("LAB",   "LAB",   "Laboratorio",                               "DAG", None),
]


class Simulacion(Exception):
    pass


def pintar(oficina=None, nivel=0):
    hijas = Oficina.objects.filter(padre=oficina).order_by("codigo")
    for o in hijas:
        n = o.usuarios.count()
        print("    %s%-6s %s%s%s" % (
            "   " * nivel, o.siglas, o.nombre,
            "  [mesa de partes]" if o.es_mesa_partes else "",
            "  (%d usuario%s)" % (n, "" if n == 1 else "s") if n else "",
        ))
        pintar(o, nivel + 1)


def correr():
    print("")
    print("ANTES: %d oficinas" % Oficina.objects.count())
    pintar()

    creadas, convertidas, iguales = [], [], []

    # Primera pasada: crear o renombrar. El padre se deja para despues,
    # porque una oficina puede colgar de otra que aun no existe.
    for codigo, siglas, nombre, _padre, viejo in ARBOL:
        o = Oficina.objects.filter(codigo=codigo).first()
        origen = None
        if o is None and viejo:
            o = Oficina.objects.filter(codigo=viejo).first()
            origen = o
        if o is None:
            Oficina.objects.create(codigo=codigo, siglas=siglas, nombre=nombre, activo=True)
            creadas.append("%-6s %s" % (siglas, nombre))
            continue
        antes = "%s - %s" % (o.siglas, o.nombre)
        o.codigo, o.siglas, o.nombre, o.activo = codigo, siglas, nombre, True
        o.save(update_fields=["codigo", "siglas", "nombre", "activo"])
        if origen is not None or antes != "%s - %s" % (siglas, nombre):
            convertidas.append("%-28s  ->  %-6s %s" % (antes, siglas, nombre))
        else:
            iguales.append("%-6s %s" % (siglas, nombre))

    # Segunda pasada: colgar cada una de su padre.
    por_codigo = {o.codigo: o for o in Oficina.objects.all()}
    for codigo, _s, _n, padre, _v in ARBOL:
        o = por_codigo[codigo]
        nuevo = por_codigo[padre] if padre else None
        if o.padre_id != (nuevo.pk if nuevo else None):
            o.padre = nuevo
            o.save(update_fields=["padre"])

    # Lo que no estaba en el organigrama y nadie reclamo.
    sobran = Oficina.objects.exclude(codigo__in=[c for c, *_ in ARBOL])

    print("")
    if creadas:
        print("SE CREAN (%d):" % len(creadas))
        for x in creadas:
            print("    " + x)
    if convertidas:
        print("")
        print("SE CONVIERTEN (%d) -los usuarios se quedan donde estan-:" % len(convertidas))
        for x in convertidas:
            print("    " + x)
    if iguales:
        print("")
        print("YA ESTABAN BIEN (%d):" % len(iguales))
        for x in iguales:
            print("    " + x)
    if sobran.exists():
        print("")
        print("NO ESTAN EN EL ORGANIGRAMA Y SE DEJAN COMO ESTAN (%d):" % sobran.count())
        for o in sobran:
            print("    %-6s %s  (%d usuarios)" % (o.siglas, o.nombre, o.usuarios.count()))
        print("    Si sobran de verdad, desactivalas desde la pantalla de")
        print("    administracion; borrarlas arrastraria sus expedientes.")

    print("")
    print("DESPUES: %d oficinas" % Oficina.objects.count())
    pintar()

    sin_mesa = not Oficina.objects.filter(es_mesa_partes=True, activo=True).exists()
    if sin_mesa:
        print("")
        print("AVISO: ninguna oficina tiene es_mesa_partes. La mesa virtual no")
        print("       sabria donde dejar lo que llega.")


try:
    with transaction.atomic():
        correr()
        if not APLICAR:
            raise Simulacion
except Simulacion:
    print("")
    print("SIMULACION: no se ha guardado nada.")
    print("Para aplicarlo, repite el comando con  -e SGD_APLICAR=1  despues de exec.")
else:
    print("")
    print("Guardado.")
