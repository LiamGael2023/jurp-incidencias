# -*- coding: utf-8 -*-
"""La pantalla de oficinas muestra el organigrama, no una lista alfabetica.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_oficinas_arbol.py
    python3 /tmp/parche_sgd_oficinas_arbol.py /opt/sgd --dry-run
    sudo python3 /tmp/parche_sgd_oficinas_arbol.py /opt/sgd
    cd /opt/sgd && sudo docker compose build frontend && sudo docker compose up -d --force-recreate frontend

QUE CAMBIA
----------
Cada oficina se pinta debajo de su padre y con sangria, de modo que la
tabla se lee como el organigrama. El desplegable «Depende de» del
formulario sigue el mismo orden, que es cuando mas falta hace: al crear
un area nueva hay que elegir de quien cuelga.

POR QUE EN LA VISTA Y NO EN EL BACKEND. El orden en arbol es una forma
de mirar los mismos datos, no un dato distinto. La lista que manda el
backend no cambia -sigue ordenada por siglas, que es lo que necesita
cualquier otra pantalla que la consuma-, y aqui se reordena al pintar.
Si manana hace falta una vista plana, es quitar una funcion.

El backend ya manda `pagination_class = None`, asi que llegan todas las
oficinas de una vez: no hay riesgo de que el arbol salga cortado por la
paginacion.

TRES CASOS QUE NO DEBEN ROMPER LA PANTALLA
------------------------------------------
Una oficina cuyo padre esta desactivado o no viene en la lista cuelga de
la raiz en vez de desaparecer. Un ciclo -A depende de B y B de A, que el
formulario no impide hoy- no cuelga el navegador: se corta y las
implicadas salen al final. Y una lista vacia sigue pintando la tabla.

DEJA COPIA con sufijo .bak_arbol.
"""
from __future__ import print_function

import argparse
import hashlib
import io
import os
import shutil
import sys

RELATIVA = 'frontend/src/pages/admin/Oficinas.jsx'

# Trozos que el fichero DEBE tener para ser el que yo vi. Si falta alguno,
# alguien lo cambio por otro lado y no se toca nada.
ANCLAS = [
    "export default function Oficinas() {",
    "const { data, cargando, recargar } = useFetch('/admin/oficinas/')",
    "<td>{nombre(o.padre) || '—'}</td>",
    "function Editor({ inicial, oficinas, onClose, onDone }) {",
    "oficinas.filter((o) => o.id !== f.id)",
]

NUEVO = u'''import { useMemo, useState } from 'react'
import { IconPencil, IconPlus } from '@tabler/icons-react'
import { api, errorMsg } from '../../lib/api'
import { cargarCatalogos } from '../../lib/catalogos'
import { useFetch } from '../../lib/useFetch'
import { Alerta, Cargando, Modal, PageHeader, toast } from '../../components/ui'

/* EL ORDEN ALFABETICO ESCONDE LO QUE EL ORGANIGRAMA EXPLICA.
 *
 * «Almacén» entre «Asesoría Legal» y «Asamblea General» no dice nada;
 * «Almacén» debajo de «Administración» dice de quién depende y quién
 * responde por él. Aquí la lista plana que manda el backend se reordena
 * en árbol —cada oficina bajo su padre— y se sangra al pintar.
 *
 * Es cosa de la vista, no del dato: el backend sigue mandando la lista
 * ordenada por siglas, que es lo que necesitan las demás pantallas.
 *
 * Tres casos que no deben romper la tabla:
 *   - un padre que no viene en la lista (inactivo, borrado): la hija
 *     cuelga de la raíz en vez de desaparecer;
 *   - un ciclo (A depende de B, B de A): se corta y las implicadas se
 *     pintan al final, para verlas y poder arreglarlas;
 *   - una lista vacía: no entra en el bucle y la tabla sale vacía.
 */
function enArbol(lista) {
  const ids = new Set(lista.map((o) => o.id))
  const porPadre = new Map()
  for (const o of lista) {
    const p = o.padre && ids.has(o.padre) ? o.padre : null
    if (!porPadre.has(p)) porPadre.set(p, [])
    porPadre.get(p).push(o)
  }
  for (const hijas of porPadre.values()) {
    hijas.sort((a, b) => a.nombre.localeCompare(b.nombre, 'es'))
  }
  const fuera = []
  const vistas = new Set()
  const bajar = (padre, nivel) => {
    for (const o of porPadre.get(padre) || []) {
      if (vistas.has(o.id)) continue
      vistas.add(o.id)
      fuera.push({ ...o, nivel })
      bajar(o.id, nivel + 1)
    }
  }
  bajar(null, 0)
  for (const o of lista) if (!vistas.has(o.id)) fuera.push({ ...o, nivel: 0, suelta: true })
  return fuera
}

function Editor({ inicial, oficinas, onClose, onDone }) {
  const [f, setF] = useState({ codigo: '', nombre: '', siglas: '', padre: '', es_mesa_partes: false, activo: true, ...inicial })
  const [err, setErr] = useState(null)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const guardar = async (e) => {
    e.preventDefault()
    try {
      const body = { codigo: f.codigo, nombre: f.nombre, siglas: f.siglas.toUpperCase(), padre: f.padre || null, es_mesa_partes: f.es_mesa_partes, activo: f.activo }
      if (f.id) await api.patch(`/admin/oficinas/${f.id}/`, body); else await api.post('/admin/oficinas/', body)
      cargarCatalogos(true); onDone()
    } catch (e2) { setErr(errorMsg(e2)) }
  }
  return (
    <Modal titulo={f.id ? `Editar ${f.siglas}` : 'Nueva oficina'} onClose={onClose}
      footer={<><button className="btn btn-link" onClick={onClose}>Cancelar</button><button className="btn btn-primary" form="f-of">Guardar</button></>}>
      <form id="f-of" onSubmit={guardar} className="row g-3">
        <div className="col-12"><Alerta onClose={() => setErr(null)}>{err}</Alerta></div>
        <div className="col-12"><label className="form-label required">Nombre</label><input className="form-control" value={f.nombre} onChange={set('nombre')} required /></div>
        <div className="col-6"><label className="form-label required">Siglas</label><input className="form-control" value={f.siglas} onChange={set('siglas')} required maxLength={30} />
          <div className="form-hint">Van en la numeración: …-2026-JURP/<b>{f.siglas.toUpperCase() || 'SIGLAS'}</b></div></div>
        <div className="col-6"><label className="form-label required">Código</label><input className="form-control" value={f.codigo} onChange={set('codigo')} required maxLength={20} /></div>
        <div className="col-12"><label className="form-label">Depende de</label>
          {/* En el mismo orden que la tabla: al crear un área nueva, lo que
              se busca es su sitio en el organigrama, no su inicial. */}
          <select className="form-select" value={f.padre || ''} onChange={set('padre')}>
            <option value="">— (nivel superior)</option>{oficinas.filter((o) => o.id !== f.id).map((o) => <option key={o.id} value={o.id}>{'\\u2007'.repeat((o.nivel || 0) * 3)}{o.siglas} — {o.nombre}</option>)}
          </select></div>
        <div className="col-12">
          <label className="form-check"><input type="checkbox" className="form-check-input" checked={f.es_mesa_partes} onChange={set('es_mesa_partes')} /><span className="form-check-label">Es mesa de partes</span></label>
          <label className="form-check"><input type="checkbox" className="form-check-input" checked={f.activo} onChange={set('activo')} /><span className="form-check-label">Activa</span></label>
        </div>
      </form>
    </Modal>
  )
}

export default function Oficinas() {
  const { data, cargando, recargar } = useFetch('/admin/oficinas/')
  const [editar, setEditar] = useState(null)
  const filas = useMemo(() => enArbol(data || []), [data])
  const nombre = (id) => data?.find((o) => o.id === id)?.siglas
  return (
    <>
      <PageHeader pre="Administración" titulo="Oficinas" acciones={<button className="btn btn-primary" onClick={() => setEditar({})}><IconPlus className="icon" />Nueva oficina</button>} />
      <div className="page-body"><div className="container-xl"><div className="card">
        {cargando ? <Cargando /> : (
          <div className="table-responsive"><table className="table table-vcenter card-table">
            <thead><tr><th>Siglas</th><th>Nombre</th><th>Depende de</th><th>Jefe</th><th>Usuarios</th><th>Estado</th><th className="w-1" /></tr></thead>
            <tbody>{filas.map((o) => (
              <tr key={o.id} className={o.activo ? '' : 'opacity-50'}>
                <td className="fw-bold">{o.siglas}</td>
                <td style={{ paddingLeft: `${0.75 + (o.nivel || 0) * 1.5}rem` }}>
                  {o.nivel > 0 && <span className="text-muted me-1">└</span>}
                  {o.nombre}
                  {o.es_mesa_partes && <span className="badge bg-purple-lt ms-1">Mesa de partes</span>}
                  {o.suelta && <span className="badge bg-red-lt ms-1" title="Su cadena de dependencia se muerde la cola">Jerarquía circular</span>}
                </td>
                <td>{nombre(o.padre) || '—'}</td>
                <td className="small">{o.jefe || <span className="text-danger">Sin jefe</span>}</td>
                <td>{o.usuarios_activos}</td>
                <td>{o.activo ? <span className="badge bg-green-lt">Activa</span> : <span className="badge bg-secondary-lt">Inactiva</span>}</td>
                <td><button className="btn btn-sm btn-icon" onClick={() => setEditar(o)}><IconPencil className="icon" /></button></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </div></div></div>
      {editar && <Editor inicial={editar} oficinas={filas} onClose={() => setEditar(null)} onDone={() => { setEditar(null); recargar(); toast('Oficina guardada') }} />}
    </>
  )
}
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del SGD (la que tiene backend/ y frontend/)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    ruta = os.path.join(args.raiz.rstrip('/') or '.', RELATIVA)
    if not os.path.exists(ruta):
        print('no encuentro %s' % ruta, file=sys.stderr)
        return 2

    with io.open(ruta, encoding='utf-8') as f:
        actual = f.read()

    if 'function enArbol' in actual:
        print('Ya esta aplicado: %s' % ruta)
        return 0

    faltan = [a for a in ANCLAS if a not in actual]
    if faltan:
        print('NO SE TOCA NADA. %s no es el fichero que esperaba; no encuentro:'
              % RELATIVA, file=sys.stderr)
        for a in faltan:
            print('  - %s' % a, file=sys.stderr)
        return 1

    nuevo = NUEVO
    print('%s' % ruta)
    print('  antes:   %d lineas, sha256 %s' % (actual.count('\n') + 1,
                                               hashlib.sha256(actual.encode('utf-8')).hexdigest()[:12]))
    print('  despues: %d lineas, sha256 %s' % (nuevo.count('\n') + 1,
                                               hashlib.sha256(nuevo.encode('utf-8')).hexdigest()[:12]))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(ruta, ruta + '.bak_arbol')
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(nuevo)
    print('')
    print('escrito. copia en %s.bak_arbol' % ruta)
    print('')
    print('Ahora:')
    print('')
    print('    cd /opt/sgd')
    print('    sudo docker compose build frontend')
    print('    sudo docker compose up -d --force-recreate frontend')
    return 0


if __name__ == '__main__':
    sys.exit(main())
