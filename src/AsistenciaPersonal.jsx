/**
 * Personal de asistencia: quién está dado de alta y con qué horario.
 *
 * ──────────────────────────────────────────────────────────────────────
 * DAR DE ALTA A ALGUIEN ES CREARLE LA CUENTA
 * ──────────────────────────────────────────────────────────────────────
 *
 * En asistencia el trabajador y el usuario son el mismo registro. Así que
 * esta pantalla no «registra una ficha»: crea una cuenta con la que esa
 * persona entra a marcar desde PLUVIRA. Por eso el alta termina en una
 * clave, y por eso la clave se enseña con tanto aparato: se ve una vez y
 * no hay forma de volver a verla. El servidor guarda el resumen cifrado,
 * no la clave.
 *
 * QUÉ NO HACE ESTA PANTALLA
 * No decide nada. Quién puede ser qué rol, qué horario es válido, qué
 * pasa al desactivar a alguien: eso vive en asistencia y aquí llega como
 * mensaje de error si algo no cuadra. Si mañana cambian esas reglas, esta
 * pantalla no se entera y sigue estando bien.
 *
 * DESACTIVAR, NUNCA BORRAR. Las marcaciones de una persona son su
 * historial laboral y cuelgan de su ficha. El botón dice «Desactivar»
 * porque es exactamente lo que hace.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  FaUserPlus, FaSyncAlt, FaKey, FaPen, FaUserSlash, FaUserCheck,
  FaExclamationTriangle, FaRegClock, FaSearch,
} from 'react-icons/fa';
import Swal from 'sweetalert2';
import {
  listarPersonas, crearPersona, editarPersona, desactivarPersona, claveNueva,
  listarHorarios, crearHorario, editarHorario, desactivarHorario,
} from './asistenciaApi';
import './AsistenciaPersonal.css';

const DIAS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'];

const VACIA = {
  username: '', first_name: '', last_name: '', documento: '',
  cargo: '', celular: '', email: '', rol: 'trabajador',
  area: '', horario: '', fecha_ingreso: '',
};

function mensaje(r, porDefecto) {
  if (r.motivo === 'sesion') return 'Tu sesión caducó. Vuelve a entrar.';
  return r.detalle || porDefecto;
}

/* Lo que va dentro del `html:` de Swal sale del servidor. Hoy el usuario lo
 * escribe quien administra, así que el riesgo es remoto; pero «remoto» no es
 * «ninguno», y escapar cuesta cuatro líneas. */
const escapar = (s) => String(s).replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** La clave recién generada, enseñada una sola vez. */
async function enseñarClave(usuario, clave) {
  await Swal.fire({
    icon: 'success',
    title: 'Cuenta lista',
    html: `
      <p style="margin:0 0 14px;color:#475569;font-size:14px">
        Apunta esta clave <b>ahora</b>. No se puede volver a ver: si se
        pierde, hay que generar otra.
      </p>
      <div class="per-credencial">
        <div><span>Usuario</span><code>${escapar(usuario)}</code></div>
        <div><span>Clave</span><code>${escapar(clave)}</code></div>
      </div>
      <p style="margin:14px 0 0;color:#475569;font-size:13px">
        Con esto entra a <b>PLUVIRA → Mi asistencia</b> la primera vez.
        Después ya no se la vuelven a pedir en ese celular.
      </p>`,
    confirmButtonText: 'Ya la apunté',
    confirmButtonColor: '#1d4ed8',
    allowOutsideClick: false,
    allowEscapeKey: false,
    width: 480,
  });
}

export default function AsistenciaPersonal() {
  const [gente, setGente] = useState([]);
  const [areas, setAreas] = useState([]);
  const [horarios, setHorarios] = useState([]);
  const [roles, setRoles] = useState([]);
  const [buscar, setBuscar] = useState('');
  const [soloActivos, setSoloActivos] = useState(true);
  const [ficha, setFicha] = useState(null);     // null | {…} en edición
  const [horariosAbierto, setHorariosAbierto] = useState(false);
  const [error, setError] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [tic, setTic] = useState(0);

  const recargar = useCallback(() => setTic((n) => n + 1), []);

  useEffect(() => {
    let vivo = true;
    (async () => {
      setCargando(true);
      const r = await listarPersonas({ soloActivos });
      if (!vivo) return;
      setCargando(false);
      if (!r.ok) {
        setError(mensaje(r, 'No se pudo cargar el personal.'));
        return;
      }
      setError(null);
      setGente(r.datos.trabajadores || []);
      setAreas(r.datos.areas || []);
      setHorarios(r.datos.horarios || []);
      setRoles(r.datos.roles || []);
    })();
    return () => { vivo = false; };
  }, [tic, soloActivos]);

  // El filtro de texto es local: la lista cabe entera y así no hay espera
  // entre tecla y tecla.
  const visibles = useMemo(() => {
    const t = buscar.trim().toLowerCase();
    if (!t) return gente;
    return gente.filter((p) =>
      `${p.nombre} ${p.username} ${p.documento} ${p.cargo}`.toLowerCase().includes(t));
  }, [gente, buscar]);

  async function guardar() {
    const f = ficha;
    if (!f.first_name.trim() && !f.last_name.trim()) {
      setError('Escribe al menos el nombre o los apellidos.');
      return;
    }
    setGuardando(true);
    const cuerpo = { ...f };
    // El servidor espera ids o nada; el select devuelve '' cuando no hay.
    cuerpo.area = f.area === '' ? null : Number(f.area);
    cuerpo.horario = f.horario === '' ? null : Number(f.horario);
    if (!cuerpo.fecha_ingreso) cuerpo.fecha_ingreso = null;

    const r = f.id
      ? await editarPersona(f.id, cuerpo)
      : await crearPersona(cuerpo);
    setGuardando(false);

    if (!r.ok) {
      setError(mensaje(r, 'No se pudo guardar.'));
      return;
    }
    setError(null);
    setFicha(null);
    // La clave solo viene en el alta, y solo esta vez.
    if (!f.id && r.datos && r.datos.clave) {
      await enseñarClave(r.datos.username, r.datos.clave);
    }
    recargar();
  }

  async function regenerarClave(p) {
    const ok = await Swal.fire({
      icon: 'warning',
      title: `Clave nueva para ${p.nombre}`,
      text: 'La clave anterior deja de servir en cuanto confirmes. Si la '
          + 'persona ya conectó su asistencia en PLUVIRA, tendrá que volver '
          + 'a conectarla con la nueva.',
      showCancelButton: true,
      confirmButtonText: 'Generar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#b45309',
    });
    if (!ok.isConfirmed) return;
    const r = await claveNueva(p.id);
    if (!r.ok) {
      setError(mensaje(r, 'No se pudo generar la clave.'));
      return;
    }
    await enseñarClave(r.datos.username, r.datos.clave);
  }

  async function cambiarEstado(p) {
    if (p.activo) {
      const ok = await Swal.fire({
        icon: 'warning',
        title: `Desactivar a ${p.nombre}`,
        text: 'No podrá marcar ni entrar. Sus marcaciones anteriores se '
            + 'conservan: no se borra nada.',
        showCancelButton: true,
        confirmButtonText: 'Desactivar',
        cancelButtonText: 'Cancelar',
        confirmButtonColor: '#b91c1c',
      });
      if (!ok.isConfirmed) return;
      const r = await desactivarPersona(p.id);
      if (!r.ok) { setError(mensaje(r, 'No se pudo desactivar.')); return; }
    } else {
      const r = await editarPersona(p.id, { activo: true });
      if (!r.ok) { setError(mensaje(r, 'No se pudo reactivar.')); return; }
    }
    setError(null);
    recargar();
  }

  return (
    <div className="asi per">
      <header className="per-cab">
        <div className="per-titulo">
          <FaUserPlus />
          <div>
            <h2>Personal de asistencia</h2>
            <span>Dar de alta a alguien aquí le crea su cuenta para marcar</span>
          </div>
        </div>
        <div className="per-controles">
          <label className="per-buscador">
            <FaSearch />
            <input
              value={buscar}
              onChange={(e) => setBuscar(e.target.value)}
              placeholder="Nombre, usuario o documento"
            />
          </label>
          <label className="per-check">
            <input
              type="checkbox"
              checked={soloActivos}
              onChange={(e) => setSoloActivos(e.target.checked)}
            />
            Solo activos
          </label>
          <button className="asi-boton-sec" onClick={() => setHorariosAbierto(true)}>
            <FaRegClock /> Horarios
          </button>
          <button className="asi-boton-sec" onClick={recargar} disabled={cargando}>
            <FaSyncAlt className={cargando ? 'girando' : ''} /> Actualizar
          </button>
          <button className="asi-boton" onClick={() => { setError(null); setFicha({ ...VACIA }); }}>
            <FaUserPlus /> Nuevo
          </button>
        </div>
      </header>

      {error && <div className="asi-error asi-ancho"><FaExclamationTriangle /> {error}</div>}

      <div className="asi-tabla-caja">
        <table className="asi-tabla">
          <thead>
            <tr>
              <th>Trabajador</th>
              <th>Usuario</th>
              <th>Área</th>
              <th>Horario fijo</th>
              <th>Rol</th>
              <th>Último acceso</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {visibles.map((p) => (
              <tr key={p.id} className={p.activo ? '' : 'per-inactivo'}>
                <td>
                  <b>{p.nombre}</b>
                  <small>{[p.cargo, p.documento].filter(Boolean).join(' · ') || '—'}</small>
                </td>
                <td><code>{p.username}</code></td>
                <td>{p.area_nombre || '—'}</td>
                <td>{p.horario_nombre || <span className="per-suave">sin horario fijo</span>}</td>
                <td><span className="per-rol">{p.rol}</span></td>
                <td>
                  {p.nunca_entro
                    ? <span className="per-suave">nunca entró</span>
                    : new Date(p.ultimo_acceso).toLocaleDateString('es-PE',
                        { day: '2-digit', month: 'short', year: 'numeric' })}
                </td>
                <td className="per-acciones">
                  <button onClick={() => { setError(null); setFicha({
                    ...VACIA, ...p,
                    area: p.area ?? '', horario: p.horario ?? '',
                    fecha_ingreso: p.fecha_ingreso || '',
                  }); }}><FaPen /> Editar</button>
                  <button onClick={() => regenerarClave(p)}><FaKey /> Clave</button>
                  <button
                    className={p.activo ? 'per-peligro' : ''}
                    onClick={() => cambiarEstado(p)}
                  >
                    {p.activo ? <><FaUserSlash /> Desactivar</> : <><FaUserCheck /> Reactivar</>}
                  </button>
                </td>
              </tr>
            ))}
            {!visibles.length && !cargando && (
              <tr><td colSpan={7} className="per-vacio">
                {gente.length ? 'Nadie coincide con esa búsqueda.' : 'Todavía no hay nadie dado de alta.'}
              </td></tr>
            )}
          </tbody>
        </table>
      </div>

      {ficha && (
        <Ficha
          ficha={ficha}
          areas={areas}
          horarios={horarios}
          roles={roles}
          guardando={guardando}
          onCambio={(c) => setFicha((f) => ({ ...f, ...c }))}
          onGuardar={guardar}
          onCerrar={() => { setFicha(null); setError(null); }}
        />
      )}

      {horariosAbierto && (
        <Horarios
          horarios={horarios}
          onCerrar={() => { setHorariosAbierto(false); recargar(); }}
          onError={setError}
        />
      )}
    </div>
  );
}

/* ─────────────────────────── Ficha de la persona ─────────────────────── */
function Ficha({ ficha, areas, horarios, roles, guardando, onCambio, onGuardar, onCerrar }) {
  const nuevo = !ficha.id;
  const campo = (k) => ({
    value: ficha[k] ?? '',
    onChange: (e) => onCambio({ [k]: e.target.value }),
  });

  return (
    <div className="per-fondo" onClick={onCerrar}>
      <div className="per-panel" onClick={(e) => e.stopPropagation()}>
        <h3>{nuevo ? 'Nuevo trabajador' : ficha.nombre}</h3>

        <div className="per-rejilla">
          <label>Nombres<input {...campo('first_name')} autoFocus /></label>
          <label>Apellidos<input {...campo('last_name')} /></label>
          <label>
            Usuario
            <input {...campo('username')} disabled={!nuevo}
              placeholder={nuevo ? 'se inventa uno si lo dejas vacío' : ''} />
          </label>
          <label>Documento<input {...campo('documento')} /></label>
          <label>Cargo<input {...campo('cargo')} /></label>
          <label>Celular<input {...campo('celular')} /></label>
          <label>Correo<input type="email" {...campo('email')} /></label>
          <label>Ingreso<input type="date" {...campo('fecha_ingreso')} /></label>
          <label>
            Área
            <select {...campo('area')}>
              <option value="">— sin área —</option>
              {areas.map((a) => <option key={a.id} value={a.id}>{a.nombre}</option>)}
            </select>
          </label>
          <label>
            Horario fijo
            <select {...campo('horario')}>
              <option value="">— sin horario fijo —</option>
              {horarios.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.nombre} ({h.hora_entrada}–{h.hora_salida})
                </option>
              ))}
            </select>
          </label>
          <label>
            Rol
            <select {...campo('rol')}>
              {roles.map((r) => <option key={r.clave} value={r.clave}>{r.nombre}</option>)}
            </select>
          </label>
        </div>

        <p className="per-nota">
          {nuevo
            ? 'Al guardar se genera su clave y se enseña una sola vez.'
            : 'La clave no se toca desde aquí: para cambiarla, «Clave» en la lista.'}
        </p>

        <div className="per-pie">
          <button className="asi-boton-sec" onClick={onCerrar}>Cancelar</button>
          <button className="asi-boton" onClick={onGuardar} disabled={guardando}>
            {guardando ? 'Guardando…' : (nuevo ? 'Crear cuenta' : 'Guardar')}
          </button>
        </div>
      </div>
    </div>
  );
}

/* ───────────────────────────── Horarios ──────────────────────────────── */
const HORARIO_VACIO = {
  nombre: '', codigo: '', color: '#1d4ed8',
  hora_entrada: '07:00', hora_salida: '15:00',
  dias: [0, 1, 2, 3, 4], tolerancia_min: 10,
};

function Horarios({ horarios, onCerrar, onError }) {
  const [lista, setLista] = useState(horarios);
  const [edita, setEdita] = useState(null);
  const [guardando, setGuardando] = useState(false);
  const [avanzado, setAvanzado] = useState(false);

  async function refrescar() {
    const r = await listarHorarios();
    if (r.ok) setLista(r.datos.horarios || []);
  }

  async function guardar() {
    setGuardando(true);
    const r = edita.id ? await editarHorario(edita.id, edita) : await crearHorario(edita);
    setGuardando(false);
    if (!r.ok) { onError(mensaje(r, 'No se pudo guardar el horario.')); return; }
    setEdita(null);
    refrescar();
  }

  async function quitar(h) {
    const ok = await Swal.fire({
      icon: 'warning',
      title: `Desactivar «${h.nombre}»`,
      text: 'Dejará de poder asignarse. Los turnos ya programados con él no '
          + 'se tocan.',
      showCancelButton: true,
      confirmButtonText: 'Desactivar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#b91c1c',
    });
    if (!ok.isConfirmed) return;
    const r = await desactivarHorario(h.id);
    if (!r.ok) { onError(mensaje(r, 'No se pudo desactivar.')); return; }
    refrescar();
  }

  function alternarDia(d) {
    setEdita((e) => ({
      ...e,
      dias: e.dias.includes(d) ? e.dias.filter((x) => x !== d) : [...e.dias, d].sort(),
    }));
  }

  return (
    <div className="per-fondo" onClick={onCerrar}>
      <div className="per-panel per-panel-ancho" onClick={(e) => e.stopPropagation()}>
        <h3>Horarios</h3>
        <p className="per-nota per-nota-alta">
          El horario fijo es el que rige de normal. En la pestaña de turnos se
          puede pisar día por día para una guardia o un cambio puntual.
        </p>

        {!edita && (
          <>
            <ul className="per-horarios">
              {lista.map((h) => (
                <li key={h.id} className={h.activo ? '' : 'per-inactivo'}>
                  <span className="per-color" style={{ background: h.color || '#94a3b8' }} />
                  <div>
                    <b>{h.nombre}</b>
                    <small>
                      {h.hora_entrada}–{h.hora_salida}
                      {' · '}
                      {(h.dias || []).map((d) => DIAS[d]).join(' ') || 'sin días'}
                      {' · '}tolerancia {h.tolerancia_min} min
                    </small>
                  </div>
                  <button onClick={() => { setAvanzado(false); setEdita({ ...h }); }}>
                    <FaPen /> Editar
                  </button>
                  {h.activo && (
                    <button className="per-peligro" onClick={() => quitar(h)}>Desactivar</button>
                  )}
                </li>
              ))}
              {!lista.length && <li className="per-vacio">Todavía no hay horarios.</li>}
            </ul>
            <div className="per-pie">
              <button className="asi-boton-sec" onClick={onCerrar}>Cerrar</button>
              <button className="asi-boton"
                onClick={() => { setAvanzado(false); setEdita({ ...HORARIO_VACIO }); }}>
                Nuevo horario
              </button>
            </div>
          </>
        )}

        {edita && (
          <>
            <div className="per-rejilla">
              <label>Nombre<input value={edita.nombre}
                onChange={(e) => setEdita({ ...edita, nombre: e.target.value })} autoFocus /></label>
              <label>Código<input value={edita.codigo || ''}
                onChange={(e) => setEdita({ ...edita, codigo: e.target.value })}
                placeholder="CA, OF…" /></label>
              <label>Entrada<input type="time" value={edita.hora_entrada || ''}
                onChange={(e) => setEdita({ ...edita, hora_entrada: e.target.value })} /></label>
              <label>Salida<input type="time" value={edita.hora_salida || ''}
                onChange={(e) => setEdita({ ...edita, hora_salida: e.target.value })} /></label>
              <label>Tolerancia (min)<input type="number" min="0" max="1440"
                value={edita.tolerancia_min ?? 0}
                onChange={(e) => setEdita({ ...edita, tolerancia_min: Number(e.target.value) })} /></label>
              <label>Color<input type="color" value={edita.color || '#1d4ed8'}
                onChange={(e) => setEdita({ ...edita, color: e.target.value })} /></label>
            </div>

            <div className="per-dias">
              <span>Días laborables</span>
              <div>
                {DIAS.map((d, i) => (
                  <button key={d}
                    className={(edita.dias || []).includes(i) ? 'activo' : ''}
                    onClick={() => alternarDia(i)}>{d}</button>
                ))}
              </div>
            </div>

            {/* Las otras cuatro ventanas existen y afectan a si una marcación
                entra o no, pero no son lo que se toca a diario: plegadas,
                con sus valores de verdad, para que quien las necesite las
                vea y quien no, no tropiece con ellas. */}
            <button className="per-plegable" onClick={() => setAvanzado((v) => !v)}>
              {avanzado ? '▾' : '▸'} Ventanas de marcación
            </button>
            {avanzado && (
              <div className="per-rejilla">
                {[
                  ['entrada_antes_min', 'Entrada: cuánto antes'],
                  ['entrada_despues_min', 'Entrada: cuánto después'],
                  ['salida_antes_min', 'Salida: cuánto antes'],
                  ['salida_despues_min', 'Salida: cuánto después'],
                ].map(([k, t]) => (
                  <label key={k}>{t} (min)
                    <input type="number" min="0" max="1440" value={edita[k] ?? 0}
                      onChange={(e) => setEdita({ ...edita, [k]: Number(e.target.value) })} />
                  </label>
                ))}
              </div>
            )}

            <div className="per-pie">
              <button className="asi-boton-sec" onClick={() => setEdita(null)}>Volver</button>
              <button className="asi-boton" onClick={guardar} disabled={guardando}>
                {guardando ? 'Guardando…' : 'Guardar horario'}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
