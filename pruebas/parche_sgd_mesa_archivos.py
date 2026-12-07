# -*- coding: utf-8 -*-
"""La mesa virtual ensena lo que vas a enviar antes de enviarlo.

    cd /tmp
    curl -O https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_mesa_archivos.py
    python3 /tmp/parche_sgd_mesa_archivos.py /opt/sgd --dry-run
    sudo python3 /tmp/parche_sgd_mesa_archivos.py /opt/sgd
    cd /opt/sgd && sudo docker compose build frontend && sudo docker compose up -d --force-recreate frontend

QUE CAMBIA
----------
Hoy el navegador dice «2 archivos» y ahi se acaba: no sabes cuales, no
puedes mirarlos y no puedes quitar uno. Quien presenta un documento ante
una entidad quiere estar seguro de que mando el informe final y no el
borrador, y ahora mismo no tiene forma de comprobarlo.

Despues de este parche:

  - cada archivo aparece con su nombre y su tamano, principal y anexos;
  - «Ver» lo abre en una ventana sobre el formulario -PDF en visor,
    fotos en grande-;
  - «Quitar» saca uno sin tocar los demas;
  - los anexos se SUMAN. Hoy, si eliges dos y luego uno mas, los dos
    primeros desaparecen sin aviso. Ese es el fallo de verdad de esta
    pantalla: pierde archivos en silencio.
  - en el paso «Confirmar» se vuelve a ver la lista, que es el ultimo
    momento util para darse cuenta de un error.

NADA DE ESTO TOCA EL SERVIDOR. Los archivos siguen en la maquina de quien
presenta hasta que pulsa Enviar: la vista previa usa
URL.createObjectURL, que es el propio navegador leyendo su propio disco.
Las URLs se liberan al cerrar, para no dejar memoria retenida en una
pantalla donde alguien puede estar un buen rato.

LO QUE NO SE PUEDE PREVISUALIZAR
--------------------------------
Los anexos admiten .doc, .docx, .xls y .xlsx, y un navegador no los sabe
pintar. Para esos sale el nombre, el tamano y un boton de descarga, en
vez de un visor vacio que pareceria un error.

DEJA COPIA con sufijo .bak_archivos.
"""
from __future__ import print_function

import argparse
import hashlib
import io
import os
import shutil
import sys

RELATIVA = 'frontend/src/pages/MesaVirtual.jsx'

ANCLAS = [
    "export default function MesaVirtual() {",
    "const [anexos, setAnexos] = useState([])",
    "onChange={(e) => setAnexos([...e.target.files])}",
    "const total = (archivo?.size || 0) + anexos.reduce((a, x) => a + x.size, 0)",
    "Total: {tamano(total)} de {cfg.max_mb} MB.",
]

NUEVO = u'''import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import axios from 'axios'
import {
  IconAlertTriangle, IconArrowLeft, IconArrowRight, IconCircleCheck, IconClock, IconExternalLink, IconEye, IconFile, IconFileDownload, IconPhoto, IconRosetteDiscountCheck, IconSearch, IconSend, IconX,
} from '@tabler/icons-react'
import { toForm } from '../lib/api'
import { consultable, consultarIdentidad } from '../lib/identidad'
import { fechaHora, tamano } from '../lib/format'
import { PaginaCentrada } from '../components/Marca'

const PASOS = ['Sus datos', 'Documento', 'Confirmar']
const VACIO = {
  tipo_doc: 'DNI', numero_doc: '', nombre: '', representante: '', email: '', email2: '', telefono: '', direccion: '',
  tipo_documento: '', numero_documento: '', asunto: '', acepto: false, sitio_web: '', procedimiento: '',
}
const MAX_ANEXOS = 5

const esPdf = (f) => f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf')
const esImagen = (f) => f.type.startsWith('image/')

/* VER EL ARCHIVO SIN SUBIRLO.
 *
 * Nada ha salido todavia de la maquina de quien presenta: createObjectURL
 * es el navegador leyendo su propio disco. La URL se libera al cerrar,
 * porque en esta pantalla alguien puede estar veinte minutos revisando
 * anexos y cada vista previa retiene el fichero entero en memoria.
 */
function Visor({ file, onClose }) {
  const url = useMemo(() => URL.createObjectURL(file), [file])
  useEffect(() => () => URL.revokeObjectURL(url), [url])
  useEffect(() => {
    const tecla = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', tecla)
    return () => document.removeEventListener('keydown', tecla)
  }, [onClose])
  return (
    <>
      <div className="modal modal-blur fade show d-block" tabIndex={-1} role="dialog"
        onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
        <div className="modal-dialog modal-xl modal-dialog-centered" role="document">
          <div className="modal-content">
            <div className="modal-header">
              <h3 className="modal-title text-truncate">{file.name}</h3>
              <button type="button" className="btn-close" aria-label="Cerrar" onClick={onClose} />
            </div>
            <div className="modal-body p-0" style={{ height: '72vh' }}>
              {esPdf(file) ? (
                <iframe title={file.name} src={url} style={{ width: '100%', height: '100%', border: 0 }} />
              ) : esImagen(file) ? (
                <div className="d-flex h-100 align-items-center justify-content-center bg-dark">
                  <img src={url} alt={file.name} style={{ maxWidth: '100%', maxHeight: '100%' }} />
                </div>
              ) : (
                <div className="p-5 text-center text-secondary">
                  <IconFile className="icon icon-lg mb-2" />
                  <div>Este tipo de archivo no se puede ver en el navegador.</div>
                  <div className="small">Descárguelo para comprobarlo.</div>
                </div>
              )}
            </div>
            {/* SIEMPRE una salida. El visor incrustado depende del navegador:
                en el escritorio pinta el PDF, pero varios navegadores de
                movil no incrustan PDFs y dejan el recuadro en blanco. Un
                hueco vacio sin boton pareceria que el archivo esta roto. */}
            <div className="modal-footer">
              <div className="me-auto text-secondary small">{tamano(file.size)}</div>
              <a className="btn" href={url} target="_blank" rel="noreferrer"><IconExternalLink className="icon" />Abrir aparte</a>
              <a className="btn" href={url} download={file.name}><IconFileDownload className="icon" />Descargar</a>
              <button type="button" className="btn btn-primary" onClick={onClose}>Cerrar</button>
            </div>
          </div>
        </div>
      </div>
      <div className="modal-backdrop fade show" />
    </>
  )
}

/* La lista de lo que se va a enviar. Sin `onQuitar` es de solo mirar, que
 * es como se usa en el paso de confirmar. */
function Archivos({ items, onVer, onQuitar, aviso }) {
  if (!items.length) return null
  return (
    <ul className="list-group list-group-flush mt-2">
      {items.map((file, i) => (
        <li key={`${file.name}-${file.size}-${i}`} className="list-group-item px-0 py-2">
          <div className="d-flex align-items-center gap-2">
            {esImagen(file) ? <IconPhoto className="icon text-secondary flex-shrink-0" /> : <IconFile className="icon text-secondary flex-shrink-0" />}
            <div className="flex-fill text-truncate">
              <div className="text-truncate">{file.name}</div>
              <div className="small text-secondary">
                {tamano(file.size)}
                {aviso && aviso(file) && <span className="text-danger ms-2">{aviso(file)}</span>}
              </div>
            </div>
            <button type="button" className="btn btn-sm" onClick={() => onVer(file)}>
              <IconEye className="icon" />Ver
            </button>
            {onQuitar && (
              <button type="button" className="btn btn-sm btn-icon btn-ghost-danger" title="Quitar" onClick={() => onQuitar(i)}>
                <IconX className="icon" />
              </button>
            )}
          </div>
        </li>
      ))}
    </ul>
  )
}

export default function MesaVirtual() {
  const [cfg, setCfg] = useState(null)
  const [paso, setPaso] = useState(0)
  const [f, setF] = useState(VACIO)
  const [archivo, setArchivo] = useState(null)
  const [anexos, setAnexos] = useState([])
  const [viendo, setViendo] = useState(null)
  const [err, setErr] = useState(null)
  const [enviando, setEnviando] = useState(false)
  const [res, setRes] = useState(null)
  useEffect(() => { axios.get('/api/publico/mesa-virtual/config/').then((r) => setCfg(r.data)).catch(() => setCfg({ habilitada: false })) }, [])
  const set = (k) => (e) => { setErr(null); setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }) }
  const [ident, setIdent] = useState({ estado: null }) // null | 'buscando' | 'ok' | 'error'
  const buscarDoc = async (tipo, numero) => {
    if (!consultable(tipo, numero)) return
    setIdent({ estado: 'buscando' })
    try {
      const d = await consultarIdentidad(tipo, numero)
      setF((x) => (x.numero_doc === numero ? { ...x, nombre: d.nombre, direccion: x.direccion || d.direccion || '' } : x))
      setIdent({ estado: 'ok', d })
    } catch (e) { setIdent({ estado: 'error', msg: e.message }) }
  }
  const cambiarNumero = (e) => {
    const numero = e.target.value.replace(f.tipo_doc === 'CE' ? /[^0-9A-Za-z]/g : /\\D/g, '').slice(0, f.tipo_doc === 'RUC' ? 11 : f.tipo_doc === 'DNI' ? 8 : 12)
    setErr(null)
    setF({ ...f, numero_doc: numero, ...(ident.estado === 'ok' ? { nombre: '' } : {}) })
    setIdent({ estado: null })
    if (consultable(f.tipo_doc, numero)) buscarDoc(f.tipo_doc, numero)
  }
  const total = (archivo?.size || 0) + anexos.reduce((a, x) => a + x.size, 0)
  const max = (cfg?.max_mb || 15) * 1024 * 1024

  /* Los anexos se suman a los que ya habia. Antes se reemplazaban: elegir
   * dos y luego uno mas dejaba uno solo, sin decir nada. Se descartan los
   * repetidos -mismo nombre y mismo tamano- porque el fallo tipico es
   * volver a elegir el mismo fichero creyendo que no entro. */
  const agregarAnexos = (lista) => {
    setErr(null)
    const juntos = [...anexos]
    for (const file of lista) {
      if (juntos.some((x) => x.name === file.name && x.size === file.size)) continue
      juntos.push(file)
    }
    if (juntos.length > MAX_ANEXOS) setErr(`Máximo ${MAX_ANEXOS} anexos: se quedaron los ${MAX_ANEXOS} primeros.`)
    setAnexos(juntos.slice(0, MAX_ANEXOS))
  }

  const validar = () => {
    if (paso === 0) {
      const largo = { DNI: [8, 8], RUC: [11, 11], CE: [8, 12] }[f.tipo_doc]
      if (f.numero_doc.length < largo[0] || f.numero_doc.length > largo[1]) return `El ${f.tipo_doc} debe tener ${largo[0] === largo[1] ? largo[0] : `${largo[0]} a ${largo[1]}`} caracteres.`
      if (f.nombre.trim().length < 3) return 'Indique su nombre completo o razón social.'
      if (f.tipo_doc === 'RUC' && !f.representante.trim()) return 'Indique el representante legal.'
      if (!/^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/.test(f.email)) return 'Correo electrónico inválido.'
      if (f.email !== f.email2) return 'Los correos no coinciden.'
    }
    if (paso === 1) {
      if (!f.tipo_documento) return 'Seleccione el tipo de documento.'
      if (f.asunto.trim().length < 10) return 'Describa el asunto (mínimo 10 caracteres).'
      if (!archivo) return 'Adjunte su documento en PDF.'
      if (!esPdf(archivo)) return 'El documento principal debe ser PDF.'
      if (anexos.length > MAX_ANEXOS) return `Máximo ${MAX_ANEXOS} anexos.`
      if (total > max) return `Los archivos superan ${cfg.max_mb} MB en total.`
    }
    if (paso === 2 && !f.acepto) return 'Debe aceptar la declaración para enviar.'
    return null
  }
  const siguiente = (e) => {
    e.preventDefault()
    const m = validar()
    setErr(m)
    if (m) return
    if (paso < 2) setPaso(paso + 1)
    else enviar()
  }
  const enviar = async () => {
    setEnviando(true)
    try {
      const { email2, acepto, ...datos } = f // eslint-disable-line no-unused-vars
      const r = await axios.post('/api/publico/mesa-virtual/', toForm({ ...datos, acepto: '1', archivo, adjuntos: anexos }))
      setRes(r.data)
    } catch (e) {
      setErr(e.response?.status === 429 ? 'Demasiados envíos desde esta conexión. Intente más tarde.' : e.response?.data?.detail || 'No se pudo enviar. Intente nuevamente.')
    } finally { setEnviando(false) }
  }

  const pie = <><Link to="/consulta">Consultar expediente</Link> · <Link to="/verificar">Verificar documento</Link> · <Link to="/login">Personal</Link></>
  if (!cfg) return <PaginaCentrada ancho="container-narrow"><div className="card card-md"><div className="card-body"><div className="progress progress-sm"><div className="progress-bar progress-bar-indeterminate" /></div></div></div></PaginaCentrada>
  if (!cfg.habilitada) return (
    <PaginaCentrada ancho="container-narrow" pie={pie}><div className="card card-md"><div className="card-body text-center">
      <h2>Mesa de partes virtual no disponible</h2><p className="text-secondary">Acérquese a la mesa de partes presencial.</p>
    </div></div></PaginaCentrada>
  )
  if (res) {
    const cargo = `/api/publico/cargo/?numero=${encodeURIComponent(res.numero)}&codigo=${encodeURIComponent(res.codigo)}`
    const diferido = res.fecha_presentacion !== res.fecha_recepcion_legal
    return (
      <PaginaCentrada ancho="container-narrow" pie={pie}>
        <div className="card card-md">
          <div className="card-status-top bg-success" />
          <div className="card-body text-center py-4">
            <IconCircleCheck className="icon icon-lg text-success mb-2" size={56} />
            <h2 className="mb-1">Documento recibido</h2>
            <p className="text-secondary">Enviamos su cargo a <b>{res.email}</b>. Guarde estos datos para consultar su trámite:</p>
            <div className="row g-2 my-3">
              <div className="col-sm-7"><div className="card card-sm"><div className="card-body"><div className="text-secondary small">Expediente</div><div className="h2 m-0">{res.numero}</div></div></div></div>
              <div className="col-sm-5"><div className="card card-sm"><div className="card-body"><div className="text-secondary small">Código de consulta</div><div className="h2 m-0 font-monospace">{res.codigo}</div></div></div></div>
            </div>
            <p className="small mb-1">Enviado: {fechaHora(res.fecha_presentacion)}</p>
            {diferido && <div className="alert alert-warning text-start py-2 small">Presentado fuera del horario de atención ({cfg.horario}, días hábiles). Se tiene por recibido el <b>{fechaHora(res.fecha_recepcion_legal)}</b>; los plazos corren desde entonces.</div>}
            <div className="btn-list justify-content-center mt-3">
              <a className="btn btn-primary" href={cargo} target="_blank" rel="noreferrer"><IconFileDownload className="icon" />Descargar cargo</a>
              <Link className="btn" to={`/consulta?numero=${res.numero}&codigo=${res.codigo}`}><IconSearch className="icon" />Ver estado</Link>
              <button className="btn btn-ghost-secondary" onClick={() => { setRes(null); setF(VACIO); setArchivo(null); setAnexos([]); setPaso(0) }}>Presentar otro</button>
            </div>
          </div>
        </div>
      </PaginaCentrada>
    )
  }

  return (
    <PaginaCentrada ancho="container-narrow" pie={pie}>
      <form className="card card-md" onSubmit={siguiente} noValidate>
        <div className="franja-jurp" />
        <div className="card-body">
          <h2 className="card-title text-center mb-1">Mesa de partes virtual</h2>
          <p className="text-secondary text-center mb-3">{cfg.entidad}</p>
          <ul className="steps steps-counter steps-blue my-4">
            {PASOS.map((p, i) => <li key={p} className={`step-item ${i === paso ? 'active' : ''}`}>{p}</li>)}
          </ul>
          {!cfg.en_horario && paso === 0 && (
            <div className="alert alert-info py-2 small d-flex gap-2"><IconClock className="icon" />
              <div>Atención: {cfg.horario}, días hábiles. Puede enviar ahora; se tendrá por recibido el {fechaHora(cfg.recepcion_si_envia_ahora)}</div></div>
          )}
          {err && <div className="alert alert-danger py-2 d-flex gap-2"><IconAlertTriangle className="icon" />{err}</div>}

          {/* trampa para robots: invisible para personas */}
          <input type="text" name="sitio_web" value={f.sitio_web} onChange={set('sitio_web')} tabIndex={-1} autoComplete="off"
            style={{ position: 'absolute', left: '-5000px' }} aria-hidden="true" />

          {paso === 0 && (
            <div className="row g-2">
              <div className="col-sm-4"><label className="form-label required">Documento</label>
                <select className="form-select" value={f.tipo_doc} onChange={(e) => { setErr(null); setIdent({ estado: null }); setF({ ...f, tipo_doc: e.target.value, numero_doc: '', nombre: '' }) }}>
                  <option value="DNI">DNI</option><option value="RUC">RUC</option><option value="CE">Carné de extranjería</option>
                </select></div>
              <div className="col-sm-8"><label className="form-label required">Número</label>
                <div className="input-group">
                  <input className="form-control" inputMode={f.tipo_doc === 'CE' ? 'text' : 'numeric'} value={f.numero_doc} onChange={cambiarNumero}
                    placeholder={f.tipo_doc === 'DNI' ? '8 dígitos' : f.tipo_doc === 'RUC' ? '11 dígitos' : ''} />
                  {f.tipo_doc !== 'CE' && (
                    <button type="button" className="btn" disabled={!consultable(f.tipo_doc, f.numero_doc) || ident.estado === 'buscando'} onClick={() => buscarDoc(f.tipo_doc, f.numero_doc)}>
                      {ident.estado === 'buscando' ? <span className="spinner-border spinner-border-sm" /> : <IconSearch className="icon" />}<span className="ms-1">Buscar</span></button>
                  )}
                </div>
                {ident.estado === 'ok' && <div className="form-hint text-success d-flex align-items-center gap-1"><IconRosetteDiscountCheck className="icon icon-sm" />Datos de {ident.d.fuente}</div>}
                {ident.estado === 'error' && <div className="form-hint text-warning">{ident.msg}</div>}
              </div>
              {ident.estado === 'ok' && ident.d.tipo === 'RUC' && (ident.d.estado !== 'ACTIVO' || ident.d.condicion !== 'HABIDO') && (
                <div className="col-12"><div className="alert alert-warning py-2 small mb-0">El RUC figura como {ident.d.estado || '—'} / {ident.d.condicion || '—'} en SUNAT.</div></div>
              )}
              <div className="col-12"><label className="form-label required">{f.tipo_doc === 'RUC' ? 'Razón social' : 'Nombres y apellidos'}</label>
                <input className="form-control" value={f.nombre} onChange={set('nombre')} readOnly={ident.estado === 'ok'} /></div>
              {f.tipo_doc === 'RUC' && <div className="col-12"><label className="form-label required">Representante legal</label><input className="form-control" value={f.representante} onChange={set('representante')} /></div>}
              <div className="col-sm-6"><label className="form-label required">Correo electrónico</label><input type="email" className="form-control" value={f.email} onChange={set('email')} /></div>
              <div className="col-sm-6"><label className="form-label required">Confirme el correo</label><input type="email" className="form-control" value={f.email2} onChange={set('email2')} onPaste={(e) => e.preventDefault()} /></div>
              <div className="col-sm-5"><label className="form-label">Teléfono</label><input className="form-control" value={f.telefono} onChange={set('telefono')} /></div>
              <div className="col-sm-7"><label className="form-label">Dirección</label><input className="form-control" value={f.direccion} onChange={set('direccion')} /></div>
              <div className="col-12 form-hint">Las respuestas a su trámite se le notificarán a este correo.</div>
            </div>
          )}

          {paso === 1 && (
            <div className="row g-2">
              {cfg.procedimientos?.length > 0 && (
                <div className="col-12"><label className="form-label">¿Qué trámite realiza?</label>
                  <select className="form-select" value={f.procedimiento} onChange={(e) => {
                    const p = cfg.procedimientos.find((x) => x.id === Number(e.target.value))
                    setF({ ...f, procedimiento: e.target.value, asunto: f.asunto || (p ? p.nombre : '') })
                  }}>
                    <option value="">Otro / solicitud general</option>
                    {cfg.procedimientos.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
                  </select>
                  {(() => {
                    const p = cfg.procedimientos.find((x) => x.id === Number(f.procedimiento))
                    return p && (
                      <div className="alert alert-info py-2 mt-2 mb-1 small">
                        Se atiende en <b>{p.plazo_dias} días hábiles</b>. Adjunte:
                        <ul className="mb-0 mt-1">{p.requisitos.map((x) => <li key={x}>{x}</li>)}</ul>
                      </div>
                    )
                  })()}
                </div>
              )}
              <div className="col-sm-6"><label className="form-label required">Tipo de documento</label>
                <select className="form-select" value={f.tipo_documento} onChange={set('tipo_documento')}>
                  <option value="">Seleccione…</option>{cfg.tipos.map((t) => <option key={t.id} value={t.id}>{t.nombre}</option>)}
                </select></div>
              <div className="col-sm-6"><label className="form-label">N° del documento</label><input className="form-control" value={f.numero_documento} onChange={set('numero_documento')} placeholder="S/N" /></div>
              <div className="col-12"><label className="form-label required">Asunto</label><textarea className="form-control" rows={3} maxLength={500} value={f.asunto} onChange={set('asunto')} placeholder="Ej.: Solicito constancia de no adeudo del predio…" /></div>

              <div className="col-12"><label className="form-label required">Documento firmado (PDF)</label>
                {/* El propio input se vacia despues de leer el fichero: lo que
                    manda es la lista de abajo, y dos sitios diciendo cosas
                    distintas confunden mas que ayudan. */}
                <input type="file" accept="application/pdf" className="form-control"
                  onChange={(e) => { setErr(null); setArchivo(e.target.files[0] || null); e.target.value = '' }} />
                <Archivos items={archivo ? [archivo] : []} onVer={setViendo}
                  onQuitar={() => setArchivo(null)}
                  aviso={(x) => (esPdf(x) ? null : 'Debe ser un PDF')} />
              </div>

              <div className="col-12"><label className="form-label">Anexos (opcional, hasta {MAX_ANEXOS})</label>
                <input type="file" multiple className="form-control" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx"
                  onChange={(e) => { agregarAnexos([...e.target.files]); e.target.value = '' }} />
                <Archivos items={anexos} onVer={setViendo}
                  onQuitar={(i) => { setErr(null); setAnexos(anexos.filter((_, j) => j !== i)) }} />
                <div className={`form-hint ${total > max ? 'text-danger' : ''}`}>Total: {tamano(total)} de {cfg.max_mb} MB.</div></div>
            </div>
          )}

          {paso === 2 && (
            <>
              <div className="datagrid mb-3">
                <div className="datagrid-item"><div className="datagrid-title">Remitente</div><div className="datagrid-content">{f.nombre}<div className="small text-secondary">{f.tipo_doc} {f.numero_doc}</div></div></div>
                <div className="datagrid-item"><div className="datagrid-title">Correo</div><div className="datagrid-content">{f.email}</div></div>
                <div className="datagrid-item"><div className="datagrid-title">Documento</div><div className="datagrid-content">{cfg.tipos.find((t) => t.id === Number(f.tipo_documento))?.nombre} {f.numero_documento}</div></div>
              </div>
              <div className="mb-3"><div className="text-secondary small">Asunto</div>{f.asunto}</div>
              {/* Ultimo momento util para ver que se manda el informe y no el
                  borrador: aqui se vuelve a listar, con su «Ver». */}
              <div className="mb-3">
                <div className="text-secondary small">Archivos que se enviarán</div>
                <Archivos items={archivo ? [archivo, ...anexos] : anexos} onVer={setViendo} />
                <div className="form-hint">Total: {tamano(total)}.</div>
              </div>
              <label className="form-check">
                <input type="checkbox" className="form-check-input" checked={f.acepto} onChange={set('acepto')} />
                <span className="form-check-label">Declaro bajo juramento que los datos y documentos presentados son verdaderos, y autorizo que se me notifique al correo indicado (TUO de la Ley N.º 27444, art. 20.4).</span>
              </label>
            </>
          )}
        </div>
        <div className="card-footer d-flex">
          {paso > 0 && <button type="button" className="btn" onClick={() => { setErr(null); setPaso(paso - 1) }}><IconArrowLeft className="icon" />Atrás</button>}
          <button className="btn btn-primary ms-auto" disabled={enviando}>
            {paso < 2 ? <>Siguiente<IconArrowRight className="icon ms-1" /></> : enviando ? <><span className="spinner-border spinner-border-sm me-2" />Enviando…</> : <><IconSend className="icon" />Enviar documento</>}
          </button>
        </div>
      </form>
      {viendo && <Visor file={viendo} onClose={() => setViendo(null)} />}
    </PaginaCentrada>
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

    with io.open(ruta, encoding='utf-8') as fh:
        actual = fh.read()

    if 'function Visor' in actual:
        print('Ya esta aplicado: %s' % ruta)
        return 0

    faltan = [a for a in ANCLAS if a not in actual]
    if faltan:
        print('NO SE TOCA NADA. %s no es el fichero que esperaba; no encuentro:'
              % RELATIVA, file=sys.stderr)
        for a in faltan:
            print('  - %s' % a, file=sys.stderr)
        return 1

    print('%s' % ruta)
    print('  antes:   %d lineas, sha256 %s' % (actual.count('\n') + 1,
                                               hashlib.sha256(actual.encode('utf-8')).hexdigest()[:12]))
    print('  despues: %d lineas, sha256 %s' % (NUEVO.count('\n') + 1,
                                               hashlib.sha256(NUEVO.encode('utf-8')).hexdigest()[:12]))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    shutil.copy2(ruta, ruta + '.bak_archivos')
    with io.open(ruta, 'w', encoding='utf-8') as fh:
        fh.write(NUEVO)
    print('')
    print('escrito. copia en %s.bak_archivos' % ruta)
    print('')
    print('Ahora:')
    print('')
    print('    cd /opt/sgd')
    print('    sudo docker compose build frontend')
    print('    sudo docker compose up -d --force-recreate frontend')
    return 0


if __name__ == '__main__':
    sys.exit(main())
