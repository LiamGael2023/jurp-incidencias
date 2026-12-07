# -*- coding: utf-8 -*-
"""El cargo deja de salirse de la hoja, el QR apunta al dominio real y la
consulta pone el buscador al lado del recorrido.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_cargo_consulta.py
    python3 /tmp/parche_sgd_cargo_consulta.py /opt/sgd --dry-run
    sudo python3 /tmp/parche_sgd_cargo_consulta.py /opt/sgd
    cd /opt/sgd
    sudo docker compose build && sudo docker compose up -d --force-recreate

OJO: hace falta `up -d`, no `restart`. El .env solo se vuelve a leer al
recrear el contenedor, y aqui cambia una variable del .env.

TRES COSAS, TRES CAUSAS DISTINTAS
---------------------------------

1. EL ASUNTO SE SALE DE LA HOJA. El cargo parte el texto cada 85
   caracteres. Contar caracteres no sirve: en Helvetica una «W» mide el
   triple que una «i». El asunto «SERVICIO DE MIGRACIÓN DE SERVIDOR E IP
   CON CONTINUIDAD DE LA TELEMETRÍA DE HIDRANTES» tiene 84 caracteres
   -no llega al corte, asi que no se parte nunca- y mide 490 puntos donde
   caben 374: se sale un 31 %. El mismo texto en minusculas mide 367 y
   habria entrado, por eso el fallo parecia aleatorio.

   Ahora se mide con stringWidth, que es lo que ocupa de verdad, y se
   corta por palabras. Una palabra sola mas larga que la linea -un hash,
   una URL- se parte a lo bruto, que es mejor que salirse.

   De paso se limpian los caracteres de control: los dos cuadraditos de
   «DE LA■■TELEMETRÍA» eran un salto de linea que viajo pegado desde
   Word dentro del asunto.

2. EL QR LLEVA AL DOMINIO VIEJO. `SGD_PUBLIC_URL` en el .env sigue
   apuntando a sgd.192.81.132.87.nip.io. Un cargo es un comprobante que
   la gente guarda durante anos; no puede llevar impresa una direccion
   que depende de que la IP no cambie nunca. Pasa a
   sgd.jriegopresurizado.org.pe.

3. LA CONSULTA APILA BUSCADOR Y RECORRIDO. En una pantalla ancha el
   recorrido queda debajo del pliegue y hay que bajar para verlo, justo
   despues de pulsar Consultar. Se ponen en dos columnas: el buscador a
   la izquierda, el expediente y su recorrido a la derecha. En movil
   siguen uno encima de otro, que es lo correcto ahi.

DEJA COPIA de cada fichero, con sufijo .bak_cargo.
"""
from __future__ import print_function

import argparse
import io
import os
import re
import shutil
import sys

DOMINIO_VIEJO = 'https://sgd.192.81.132.87.nip.io'
DOMINIO_NUEVO = 'https://sgd.jriegopresurizado.org.pe'

AYUDANTES = u'''
_CONTROL = re.compile(r"[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f]")
_ESPACIOS = re.compile(r"\\s+")


def _limpiar(texto):
    """Quita saltos de linea y caracteres de control del texto de una fila.

    Un asunto copiado de Word trae saltos de linea dentro. En el PDF eso
    no salta de linea: sale un cuadrito, que es como el visor dibuja un
    caracter que no sabe pintar.
    """
    return _ESPACIOS.sub(" ", _CONTROL.sub(" ", str(texto))).strip()


def _partir(texto, fuente, tam, ancho):
    """Parte el texto por palabras a lo que de verdad cabe.

    Contar caracteres no sirve: en Helvetica una «W» mide el triple que
    una «i», asi que un asunto en mayusculas se sale de la hoja y el
    mismo en minusculas entra. stringWidth mide lo que ocupa.
    """
    texto = _limpiar(texto)
    if not texto:
        return ["-"]
    lineas, actual = [], ""
    for palabra in texto.split(" "):
        prueba = (actual + " " + palabra).strip()
        if actual and stringWidth(prueba, fuente, tam) > ancho:
            lineas.append(actual)
            actual = palabra
        else:
            actual = prueba
        # Una palabra sola mas larga que la linea -un hash, una URL- se
        # parte a lo bruto: feo, pero dentro de la hoja.
        while stringWidth(actual, fuente, tam) > ancho:
            corte = len(actual)
            while corte > 1 and stringWidth(actual[:corte], fuente, tam) > ancho:
                corte -= 1
            lineas.append(actual[:corte])
            actual = actual[corte:]
    if actual:
        lineas.append(actual)
    return lineas


'''

BUCLE_VIEJO = '''    for lbl, val in filas:
        c.setFont("Helvetica-Bold", 9)
        c.drawString(20 * mm, y, lbl)
        c.setFont("Courier" if lbl.startswith("Huella") else "Helvetica", 8 if lbl.startswith("Huella") else 10)
        texto = str(val)
        while texto:
            c.drawString(58 * mm, y, texto[:85])
            texto = texto[85:]
            y -= 5 * mm
        y -= 2 * mm'''

BUCLE_NUEVO = '''    for lbl, val in filas:
        c.setFont("Helvetica-Bold", 9)
        c.drawString(20 * mm, y, lbl)
        fuente = "Courier" if lbl.startswith("Huella") else "Helvetica"
        tam = 8 if lbl.startswith("Huella") else 10
        c.setFont(fuente, tam)
        for linea in _partir(val, fuente, tam, W - 20 * mm - 58 * mm):
            c.drawString(58 * mm, y, linea)
            y -= 5 * mm
        y -= 2 * mm'''

IMPORTS = [
    "import re",
    "from reportlab.pdfbase.pdfmetrics import stringWidth",
]

CONSULTA = u'''import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import axios from 'axios'
import { IconFileDownload, IconRoute, IconSearch } from '@tabler/icons-react'
import { fechaHora } from '../lib/format'
import { PaginaCentrada } from '../components/Marca'
import Timeline from '../components/Timeline'

const ESTADO = { 'En trámite': 'blue', Atendido: 'green', Archivado: 'secondary', Acumulado: 'purple', Anulado: 'red' }

export default function Consulta() {
  const [sp] = useSearchParams()
  const [numero, setNumero] = useState((sp.get('numero') || '').toUpperCase())
  const [codigo, setCodigo] = useState((sp.get('codigo') || '').toUpperCase())
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  const [cargando, setCargando] = useState(false)
  const buscar = async (e) => {
    e?.preventDefault()
    setErr(null); setRes(null); setCargando(true)
    try {
      const r = await axios.get('/api/publico/consulta/', { params: { numero: numero.trim(), codigo: codigo.trim() } })
      setRes(r.data)
    } catch (e2) { setErr(e2.response?.data?.detail || 'No se pudo consultar.') } finally { setCargando(false) }
  }
  useEffect(() => { if (numero && codigo) buscar() }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    /* Buscador a la izquierda, expediente y recorrido a la derecha. Antes
     * iban apilados: en una pantalla ancha el recorrido quedaba debajo del
     * pliegue, justo lo que se acaba de pedir. En móvil el `row` los apila
     * igual que antes, que ahí es lo correcto. */
    <PaginaCentrada ancho="container-xl" pie={<><Link to="/login">Ingresar al sistema</Link> · <Link to="/mesa-virtual">Mesa de partes virtual</Link> · <Link to="/verificar">Verificar un documento</Link></>}>
      <div className="row g-3 align-items-start">
        <div className="col-lg-5">
          <form className="card card-md" onSubmit={buscar}>
            <div className="franja-jurp" />
            <div className="card-body">
              <h2 className="card-title mb-2">Consulta de expediente</h2>
              <p className="text-secondary mb-4">Use el número de expediente y el código de consulta que figuran en su cargo de recepción.</p>
              <div className="mb-3">
                <label className="form-label">N° de expediente</label>
                <input className="form-control" placeholder="EXP-2026-000001" value={numero} onChange={(e) => setNumero(e.target.value.toUpperCase())} required />
              </div>
              <div className="mb-3">
                <label className="form-label">Código de consulta</label>
                <input className="form-control font-monospace" placeholder="8 caracteres" value={codigo} onChange={(e) => setCodigo(e.target.value.toUpperCase())} required maxLength={8} />
              </div>
              <div className="form-footer">
                <button className="btn btn-primary w-100" disabled={cargando}>
                  {cargando ? <span className="spinner-border spinner-border-sm me-2" /> : <IconSearch className="icon" />}Consultar
                </button>
              </div>
            </div>
          </form>
          {err && <div className="alert alert-danger mt-3">{err}</div>}
        </div>

        <div className="col-lg-7">
          {res ? (
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">{res.numero}</h3>
                  <p className="card-subtitle">{res.asunto}</p>
                </div>
                <div className="card-actions d-flex gap-2 align-items-center">
                  {res.canal === 'VIRTUAL' && <a className="btn btn-sm" target="_blank" rel="noreferrer"
                    href={`/api/publico/cargo/?numero=${encodeURIComponent(res.numero)}&codigo=${encodeURIComponent(codigo.trim())}`}><IconFileDownload className="icon" />Cargo</a>}
                  <span className={`badge bg-${ESTADO[res.estado] || 'blue'}-lt`}>{res.estado}</span></div>
              </div>
              <div className="card-body">
                <Timeline simple items={res.recorrido.map((m, i) => ({
                  id: i, estado: m.codigo,
                  titulo: m.a, fecha: fechaHora(m.fecha),
                  cuerpo: <div className="text-secondary small">{m.accion} · enviado por {m.de} · {m.estado}</div>,
                }))} />
              </div>
            </div>
          ) : (
            /* El hueco de la derecha explica para qué sirve, en vez de
             * quedarse en blanco como si faltara algo por cargar. */
            <div className="card card-md">
              <div className="card-body text-center text-secondary py-5">
                <IconRoute className="icon icon-lg mb-2" />
                <p className="mb-0">Aquí verá el recorrido de su expediente:<br />por qué oficinas ha pasado y en cuál está ahora.</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </PaginaCentrada>
  )
}
'''


def leer(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


def escribir(p, s):
    with io.open(p, 'w', encoding='utf-8') as f:
        f.write(s)


def meter_imports(texto, nuevas):
    lineas = texto.split('\n')
    ultimo = None
    for i, l in enumerate(lineas):
        if re.match(r'^(import|from)\s+\S', l):
            ultimo = i
        elif re.match(r'^(class|def|@)\s*\S', l):
            break
    if ultimo is None:
        return None
    for nueva in reversed(nuevas):
        if re.search(r'^%s$' % re.escape(nueva), texto, re.M):
            continue
        lineas.insert(ultimo + 1, nueva)
    return '\n'.join(lineas)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del SGD')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = args.raiz.rstrip('/') or '.'
    rutas = {
        'mesa': os.path.join(raiz, 'backend/tramite/services/mesa_virtual.py'),
        'consulta': os.path.join(raiz, 'frontend/src/pages/Consulta.jsx'),
        'env': os.path.join(raiz, '.env'),
    }
    faltan = [r for r in rutas.values() if not os.path.exists(r)]
    if faltan:
        for r in faltan:
            print('no encuentro %s' % r, file=sys.stderr)
        return 2

    plan, quejas = [], []

    # 1. El cargo.
    mesa = leer(rutas['mesa'])
    if 'def _partir(' in mesa:
        print('OK  mesa_virtual.py ya parte el texto por su ancho')
    elif BUCLE_VIEJO not in mesa:
        quejas.append('mesa_virtual.py: el bucle que pinta las filas del cargo '
                      'no es el que esperaba')
    else:
        nuevo = meter_imports(mesa, IMPORTS)
        if nuevo is None:
            quejas.append('mesa_virtual.py: no veo imports de cabecera')
        else:
            i = nuevo.find('def cargo_pdf(')
            if i < 0:
                quejas.append('mesa_virtual.py: no encuentro cargo_pdf')
            else:
                nuevo = nuevo[:i] + AYUDANTES.lstrip('\n') + nuevo[i:]
                nuevo = nuevo.replace(BUCLE_VIEJO, BUCLE_NUEVO, 1)
                plan.append(('editar', rutas['mesa'], nuevo))

    # 2. El dominio del QR.
    env = leer(rutas['env'])
    linea_vieja = 'SGD_PUBLIC_URL=%s' % DOMINIO_VIEJO
    if 'SGD_PUBLIC_URL=%s' % DOMINIO_NUEVO in env:
        print('OK  SGD_PUBLIC_URL ya apunta al dominio real')
    elif linea_vieja not in env:
        quejas.append('.env: no encuentro «%s»; mira que tiene SGD_PUBLIC_URL'
                      % linea_vieja)
    else:
        plan.append(('editar', rutas['env'],
                     env.replace(linea_vieja, 'SGD_PUBLIC_URL=%s' % DOMINIO_NUEVO, 1)))

    # 3. La pantalla de consulta.
    consulta = leer(rutas['consulta'])
    if 'col-lg-7' in consulta:
        print('OK  Consulta.jsx ya esta en dos columnas')
    elif 'export default function Consulta()' not in consulta:
        quejas.append('Consulta.jsx: no es el fichero que esperaba')
    else:
        plan.append(('editar', rutas['consulta'], CONSULTA))

    if quejas:
        print('', file=sys.stderr)
        print('NO SE TOCA NADA:', file=sys.stderr)
        for q in quejas:
            print('  - %s' % q, file=sys.stderr)
        return 1

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

    print('')
    for _a, ruta, _c in plan:
        print('editar  %s' % ruta)

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    print('')
    for _a, ruta, contenido in plan:
        shutil.copy2(ruta, ruta + '.bak_cargo')
        escribir(ruta, contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora -con up -d, no con restart: el .env solo se relee al recrear-:')
    print('')
    print('    cd /opt/sgd')
    print('    sudo docker compose build')
    print('    sudo docker compose up -d --force-recreate')
    return 0


if __name__ == '__main__':
    sys.exit(main())
