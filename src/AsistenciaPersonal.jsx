/**
 * Personal de asistencia: quién está dado de alta y con qué horario.
 *
 * ──────────────────────────────────────────────────────────────────────
 * AQUÍ NO SE REPARTEN CLAVES
 * ──────────────────────────────────────────────────────────────────────
 *
 * Dar de alta a alguien le crea su ficha de asistencia, y con eso ya puede
 * marcar desde PLUVIRA: entra con la cuenta que ya usa para la web y la
 * app, y NEXHYDRO le dice a asistencia de quién es la marca.
 *
 * El registro de asistencia tiene técnicamente una contraseña propia -es un
 * usuario de Django- pero nadie la escribe nunca, así que no se enseña. El
 * emparejamiento entre los dos sistemas es por nombre de usuario, y por eso
 * el importador respeta el de NEXHYDRO en vez de inventarse otro.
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
  FaUserPlus, FaSyncAlt, FaPen, FaUserSlash, FaUserCheck,
  FaExclamationTriangle, FaRegClock, FaSearch, FaFileImport, FaCamera,
} from 'react-icons/fa';
import Swal from 'sweetalert2';
import { pedir } from './sesion';
import {
  listarPersonas, crearPersona, editarPersona, desactivarPersona,
  listarHorarios, crearHorario, editarHorario, desactivarHorario,
  subirRostro, quitarRostro,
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

export default function AsistenciaPersonal() {
  const [gente, setGente] = useState([]);
  const [areas, setAreas] = useState([]);
  const [horarios, setHorarios] = useState([]);
  const [roles, setRoles] = useState([]);
  const [ocupados, setOcupados] = useState([]);
  const [buscar, setBuscar] = useState('');
  const [soloActivos, setSoloActivos] = useState(true);
  const [ficha, setFicha] = useState(null);     // null | {…} en edición
  const [horariosAbierto, setHorariosAbierto] = useState(false);
  const [importar, setImportar] = useState(false);
  const [rostro, setRostro] = useState(null);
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
      setOcupados(r.datos.ocupados || []);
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
    recargar();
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
            <span>Darle de alta aquí le permite marcar con su cuenta de siempre</span>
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
          <button className="asi-boton-sec" onClick={() => { setError(null); setImportar(true); }}>
            <FaFileImport /> Traer de NEXHYDRO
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
                  <small>
                    {[p.cargo, p.documento].filter(Boolean).join(' · ') || '—'}
                    {p.tiene_rostro === false && (
                      <span className="per-sin-rostro" title={
                        'Sus marcas quedarán observadas: el servidor no tiene con qué '
                        + 'comparar su rostro'}>
                        sin foto de referencia
                      </span>
                    )}
                  </small>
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
                  {p.editable === false && (
                    <span className="per-motivo">superadministrador</span>
                  )}
                  {p.editable !== false && <>
                  <button onClick={() => { setError(null); setRostro(p); }}>
                    <FaCamera /> Rostro
                  </button>
                  <button onClick={() => { setError(null); setFicha({
                    ...VACIA, ...p,
                    area: p.area ?? '', horario: p.horario ?? '',
                    fecha_ingreso: p.fecha_ingreso || '',
                  }); }}><FaPen /> Editar</button>
                  <button
                    className={p.activo ? 'per-peligro' : ''}
                    onClick={() => cambiarEstado(p)}
                  >
                    {p.activo ? <><FaUserSlash /> Desactivar</> : <><FaUserCheck /> Reactivar</>}
                  </button>
                  </>}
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

      {rostro && (
        <Rostro
          persona={rostro}
          onCerrar={(cambio) => { setRostro(null); if (cambio) recargar(); }}
        />
      )}

      {importar && (
        <Importar
          ocupados={ocupados}
          yaEstan={gente}
          areas={areas}
          horarios={horarios}
          onCerrar={(huboAltas) => { setImportar(false); if (huboAltas) recargar(); }}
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
          Con la ficha creada ya puede marcar desde PLUVIRA con su cuenta de
          siempre. No hay ninguna clave que darle.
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

/* ───────────────────────── Traer de NEXHYDRO ──────────────────────────
 *
 * QUÉ HACE Y QUÉ NO
 *
 * Crea en asistencia una cuenta por cada persona de NEXHYDRO que elijas.
 * No las enlaza: a partir de ahí son dos registros en dos sistemas, y
 * editar uno no toca el otro. Enlazarlos de verdad pediría que un sistema
 * confiara en el padrón del otro, y ya decidimos que no.
 *
 * EL ROL NO SE HEREDA, Y ES A PROPÓSITO. «Gerencia» en NEXHYDRO significa
 * qué pantallas ve; «admin» en asistencia significa que puede dar de alta
 * gente y tocar turnos de toda la empresa. Son cosas distintas que se
 * llaman parecido. Traerlo automáticamente convertiría a cualquiera con
 * gerencia en NEXHYDRO en administrador de la planilla sin que nadie lo
 * hubiera decidido. Se elige aquí, para toda la tanda, y por defecto es
 * «Trabajador».
 *
 * NO HAY CLAVES QUE REPARTIR. Cada persona marca con la cuenta de NEXHYDRO
 * que ya usa. La ficha de asistencia se crea con una contraseña propia que
 * nadie escribe nunca, porque quien autentica es NEXHYDRO.
 */
const API_USUARIOS = '/api/v1/mobile/users/list/';

function Importar({ ocupados, yaEstan, areas, horarios, onCerrar, onError }) {
  const [gente, setGente] = useState(null);     // null = cargando
  const [marcados, setMarcados] = useState(() => new Set());
  const [area, setArea] = useState('');
  const [horario, setHorario] = useState('');
  const [rol, setRol] = useState('trabajador');
  const [trabajando, setTrabajando] = useState(false);
  const [avance, setAvance] = useState(0);
  const [hechas, setHechas] = useState(null);   // [{nombre, username}] al terminar
  const [fallos, setFallos] = useState([]);
  const [busca, setBusca] = useState('');

  /* Qué nombres de usuario están cogidos en asistencia. Es lo único que
   * tienen en común los dos padrones, así que es la comparación posible.
   *
   * Se usa `ocupados` -que trae el servidor con TODOS los nombres de la
   * empresa- y no la lista visible. Si se cruza contra lo que se ve, alguien
   * que no sale por un filtro parece libre: se intenta crear, asistencia
   * responde «ese usuario ya existe», y en pantalla esa persona no aparece
   * por ningún lado. Es justo lo que pasaba con los superadministradores. */
  const existentes = useMemo(() => new Set([
    ...(ocupados || []).map((u) => String(u).toLowerCase()),
    ...yaEstan.map((p) => String(p.username).toLowerCase()),
  ]), [ocupados, yaEstan]);

  /* Quién está pero desactivado. «Ya está en asistencia» tapaba dos
   * situaciones distintas, y la segunda deja a la persona sin salida: no se
   * puede traer -ya existe- y no se ve en la lista -que filtra por activos-.
   * Decirlo cambia lo que hay que hacer: no importar, sino reactivar. */
  const apagados = useMemo(
    () => new Set(yaEstan.filter((p) => p.activo === false)
                         .map((p) => String(p.username).toLowerCase())),
    [yaEstan]);

  useEffect(() => {
    let vivo = true;
    (async () => {
      const r = await pedir(API_USUARIOS, { callar: [403, 404] });
      if (!vivo) return;
      if (!r.ok || !r.datos || !Array.isArray(r.datos.results)) {
        onError('No se pudo leer el padrón de NEXHYDRO.');
        setGente([]);
        return;
      }
      setGente(r.datos.results);
    })();
    return () => { vivo = false; };
  }, [onError]);

  const filas = useMemo(() => (gente || []).map((u) => {
    const user = String(u.username || '').toLowerCase();
    const nombre = `${u.first_name || ''} ${u.last_name || ''}`.trim() || u.username;
    let motivo = null;
    if (apagados.has(user)) motivo = 'está, pero desactivado';
    else if (existentes.has(user)) motivo = 'ya está en asistencia';
    else if (!u.is_active) motivo = 'inactivo en NEXHYDRO';
    // Las cuentas de servicio no son personas y no marcan. Se enseñan para
    // que se vea que no se las está escondiendo, pero no se pueden elegir.
    else if (user.startsWith('svc')) motivo = 'cuenta de servicio';
    return { ...u, nombre, user, motivo };
  }).sort((a, b) => (a.motivo ? 1 : 0) - (b.motivo ? 1 : 0)
                 || a.nombre.localeCompare(b.nombre)), [gente, existentes, apagados]);

  // El filtro es local: el padrón viene entero y así no hay espera entre
  // tecla y tecla. Con 96 personas, sin esto la lista no se puede usar.
  const visibles = useMemo(() => {
    const q = busca.trim().toLowerCase();
    if (!q) return filas;
    return filas.filter((f) =>
      `${f.nombre} ${f.username} ${f.role_label || ''}`.toLowerCase().includes(q));
  }, [filas, busca]);

  // Lo que se puede traer es de TODO el padrón, no solo de lo que se ve: si
  // no, «marcar todos» significaría una cosa distinta según lo que hubieras
  // escrito en el buscador.
  const elegibles = filas.filter((f) => !f.motivo);

  function alternar(id) {
    setMarcados((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id); else n.add(id);
      return n;
    });
  }

  const todosMarcados = elegibles.length > 0 && elegibles.every((f) => marcados.has(f.id));

  async function traer() {
    const lista = elegibles.filter((f) => marcados.has(f.id));
    if (!lista.length) return;
    setTrabajando(true);
    setAvance(0);
    const traidas = [];
    const malas = [];
    // De una en una, no en paralelo: son altas, y si algo falla a la mitad
    // quiero saber exactamente cuáles entraron y cuáles no.
    for (const f of lista) {
      const r = await crearPersona({
        username: f.username,
        first_name: f.first_name || '',
        last_name: f.last_name || '',
        email: f.email || '',
        rol,
        area: area === '' ? null : Number(area),
        horario: horario === '' ? null : Number(horario),
      });
      if (r.ok && r.datos && r.datos.username) {
        traidas.push({ nombre: f.nombre, username: r.datos.username });
      } else {
        malas.push({ nombre: f.nombre, motivo: mensaje(r, 'no se pudo crear') });
      }
      setAvance((n) => n + 1);
    }
    setTrabajando(false);
    setFallos(malas);
    setHechas(traidas);
  }

  function cerrar() {
    onCerrar(Boolean(hechas && hechas.length));
  }

  return (
    <div className="per-fondo" onClick={cerrar}>
      <div className="per-panel per-panel-ancho" onClick={(e) => e.stopPropagation()}>
        <h3>Traer personal de NEXHYDRO</h3>

        {/* ── resultado ── */}
        {hechas && (
          <>
            {hechas.length > 0 && (
              <>
                <p className="per-nota per-nota-alta">
                  <b>{hechas.length} {hechas.length === 1 ? 'persona traída' : 'personas traídas'}.</b>{' '}
                  Ya pueden marcar desde <b>PLUVIRA → Mi asistencia</b> con su
                  cuenta de siempre. No hay ninguna clave que darles.
                  Lo que falta es ponerles área, horario y zona.
                </p>
                <div className="per-claves">
                  <table>
                    <thead><tr><th>Persona</th><th>Usuario</th></tr></thead>
                    <tbody>
                      {hechas.map((c) => (
                        <tr key={c.username}>
                          <td>{c.nombre}</td>
                          <td><code>{c.username}</code></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {fallos.length > 0 && (
              <div className="asi-error" style={{ marginTop: 14 }}>
                <FaExclamationTriangle />
                <div>
                  <b>{fallos.length} no entraron:</b>
                  <ul className="per-fallos">
                    {fallos.map((f) => <li key={f.nombre}>{f.nombre} — {f.motivo}</li>)}
                  </ul>
                </div>
              </div>
            )}
            <div className="per-pie">
              <button className="asi-boton" onClick={cerrar}>Cerrar</button>
            </div>
          </>
        )}

        {/* ── selección ── */}
        {!hechas && (
          <>
            <p className="per-nota per-nota-alta">
              Se crea la ficha de asistencia de cada persona, con el mismo
              nombre de usuario que tiene en NEXHYDRO — que es justo lo que
              empareja los dos sistemas. No hay claves que repartir: marcan
              con la cuenta que ya usan. El rol no se hereda: «Gerencia» allí
              y «admin» aquí no significan lo mismo.
            </p>

            <div className="per-rejilla">
              <label>
                Área para toda la tanda
                <select value={area} onChange={(e) => setArea(e.target.value)}>
                  <option value="">— sin área —</option>
                  {areas.map((a) => <option key={a.id} value={a.id}>{a.nombre}</option>)}
                </select>
              </label>
              <label>
                Horario fijo
                <select value={horario} onChange={(e) => setHorario(e.target.value)}>
                  <option value="">— sin horario fijo —</option>
                  {horarios.map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.nombre} ({h.hora_entrada}–{h.hora_salida})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Rol en asistencia
                <select value={rol} onChange={(e) => setRol(e.target.value)}>
                  <option value="trabajador">Trabajador</option>
                  <option value="supervisor">Supervisor</option>
                  <option value="admin">Admin</option>
                </select>
              </label>
            </div>

            {gente === null && <p className="per-vacio">Leyendo el padrón…</p>}

            {gente !== null && (
              <>
                {apagados.size > 0 && (
                  <p className="per-nota per-nota-aviso">
                    Hay {apagados.size} {apagados.size === 1 ? 'persona' : 'personas'} que
                    ya {apagados.size === 1 ? 'está' : 'están'} en asistencia pero
                    desactivada{apagados.size === 1 ? '' : 's'}. No se pueden traer otra vez:
                    quita «Solo activos» en la lista y usa <b>Reactivar</b>.
                  </p>
                )}

                <label className="per-buscador per-buscador-ancho">
                  <FaSearch />
                  <input
                    value={busca}
                    onChange={(e) => setBusca(e.target.value)}
                    placeholder={`Buscar entre ${filas.length} personas…`}
                    autoFocus
                  />
                  {busca && (
                    <button type="button" className="per-limpiar"
                      onClick={() => setBusca('')}>×</button>
                  )}
                </label>

                <div className="per-selector">
                  <label>
                    <input
                      type="checkbox"
                      checked={todosMarcados}
                      disabled={!elegibles.length}
                      onChange={() => setMarcados(todosMarcados
                        ? new Set()
                        : new Set(elegibles.map((f) => f.id)))}
                    />
                    {elegibles.length
                      ? `Marcar los ${elegibles.length} que se pueden traer`
                      : 'No hay nadie nuevo que traer'}
                  </label>
                  <span>{marcados.size} elegidos</span>
                </div>

                <ul className="per-padron">
                  {visibles.map((f) => (
                    <li key={f.id} className={f.motivo ? 'per-inactivo' : ''}>
                      <input
                        type="checkbox"
                        disabled={Boolean(f.motivo)}
                        checked={marcados.has(f.id)}
                        onChange={() => alternar(f.id)}
                      />
                      <div>
                        <b>{f.nombre}</b>
                        <small><code>{f.username}</code>{f.role_label ? ` · ${f.role_label}` : ''}</small>
                      </div>
                      {f.motivo && <span className="per-motivo">{f.motivo}</span>}
                    </li>
                  ))}
                  {!visibles.length && (
                    <li className="per-vacio">Nadie coincide con «{busca}».</li>
                  )}
                </ul>
              </>
            )}

            <div className="per-pie">
              <button className="asi-boton-sec" onClick={cerrar}>Cancelar</button>
              <button className="asi-boton" onClick={traer}
                disabled={trabajando || !marcados.size}>
                {trabajando
                  ? `Creando… ${avance}/${marcados.size}`
                  : (marcados.size
                      ? `Traer ${marcados.size} ${marcados.size === 1 ? 'persona' : 'personas'}`
                      : 'Traer')}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

/* ───────────────────── Foto de referencia del rostro ──────────────────
 *
 * QUÉ DECIDE ESTA FOTO
 *
 * Es contra lo que el servidor compara el rostro de cada marcación. Sin
 * ella, la marca entra igual pero queda observada, y lo único que garantiza
 * que es de esa persona es su sesión: el reto de girar la cabeza demuestra
 * que hay alguien vivo delante de la cámara, no que sea quien dice.
 *
 * DOS COSAS QUE ESTA PANTALLA NO HACE, Y ES A PROPÓSITO:
 *
 * No recorta, no mejora y no valida la foto. Eso lo hace el servidor con el
 * mismo código que usa el panel de asistencia, y si no detecta una cara NO
 * GUARDA NADA y dice por qué. Aquí solo se enseña ese motivo. Una foto sin
 * cara detectable guardada como referencia dejaría a esa persona sin poder
 * verificarse nunca, y el fallo aparecería mucho después, en la primera
 * marca que alguien discuta.
 *
 * Y no guarda la foto en el navegador. La vista previa es un objeto en
 * memoria que se suelta al cerrar.
 */
function Rostro({ persona, onCerrar }) {
  const [archivo, setArchivo] = useState(null);
  const [vista, setVista] = useState(null);
  const [subiendo, setSubiendo] = useState(false);
  const [resultado, setResultado] = useState(null);   // {ok, texto}
  const [tiene, setTiene] = useState(persona.tiene_rostro === true);

  // La vista previa es una URL de objeto: hay que soltarla o el navegador se
  // queda con la imagen en memoria hasta recargar la página.
  useEffect(() => () => { if (vista) URL.revokeObjectURL(vista); }, [vista]);

  function elegir(e) {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    if (vista) URL.revokeObjectURL(vista);
    setArchivo(f);
    setVista(URL.createObjectURL(f));
    setResultado(null);
  }

  async function subir() {
    if (!archivo) return;
    setSubiendo(true);
    const r = await subirRostro(persona.id, archivo);
    setSubiendo(false);
    if (r.ok && r.datos && r.datos.ok) {
      setTiene(true);
      setResultado({ ok: true, texto: r.datos.mensaje || 'Foto de referencia guardada.' });
      return;
    }
    // El motivo más común y más útil: «no se detectó un rostro en la foto».
    setResultado({
      ok: false,
      texto: (r.datos && (r.datos.mensaje || r.datos.detail)) || r.detalle
        || 'No se pudo guardar la foto.',
    });
  }

  async function quitar() {
    const ok = await Swal.fire({
      icon: 'warning',
      title: `Quitar la foto de ${persona.nombre}`,
      text: 'Sus marcas volverán a quedar observadas, porque el servidor no '
          + 'tendrá con qué comparar su rostro.',
      showCancelButton: true,
      confirmButtonText: 'Quitar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#b91c1c',
    });
    if (!ok.isConfirmed) return;
    const r = await quitarRostro(persona.id);
    if (!r.ok) {
      setResultado({ ok: false, texto: mensaje(r, 'No se pudo quitar la foto.') });
      return;
    }
    setTiene(false);
    setResultado({ ok: true, texto: 'Se quitó la foto de referencia.' });
  }

  return (
    <div className="per-fondo" onClick={() => onCerrar(true)}>
      <div className="per-panel" onClick={(e) => e.stopPropagation()}>
        <h3>Foto de referencia · {persona.nombre}</h3>

        <p className="per-nota per-nota-alta">
          Es contra lo que el servidor compara su rostro al marcar. Sirve
          mejor una foto tomada con un celular, de frente y con luz normal,
          que una de estudio: lo que mide el modelo no es cuál es mejor foto,
          sino cuánto se parecen entre sí.
        </p>

        <div className="per-rostro">
          <div className="per-rostro-vista">
            {vista
              ? <img src={vista} alt="" />
              : <span>{tiene ? 'Ya tiene foto de referencia' : 'Sin foto'}</span>}
          </div>
          <div className="per-rostro-acciones">
            {/* `capture="user"` hace que en un celular se abra la cámara
                frontal directamente en vez del explorador de archivos. */}
            <label className="asi-boton-sec">
              <FaCamera /> Elegir o tomar foto
              <input type="file" accept="image/*" capture="user"
                onChange={elegir} hidden />
            </label>
            {archivo && <small>{archivo.name}</small>}
            {tiene && !archivo && (
              <button className="per-peligro-txt" onClick={quitar}>
                Quitar la que tiene
              </button>
            )}
          </div>
        </div>

        {resultado && (
          <div className={`per-resultado ${resultado.ok ? 'bien' : 'mal'}`}>
            {!resultado.ok && <FaExclamationTriangle />}
            <span>{resultado.texto}</span>
          </div>
        )}

        <div className="per-pie">
          <button className="asi-boton-sec" onClick={() => onCerrar(true)}>Cerrar</button>
          <button className="asi-boton" onClick={subir} disabled={!archivo || subiendo}>
            {subiendo ? 'Comprobando…' : 'Guardar foto'}
          </button>
        </div>
      </div>
    </div>
  );
}
