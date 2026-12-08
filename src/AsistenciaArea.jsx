/**
 * Asistencia del área: quién está en turno hoy, quién llegó tarde, quién no marcó.
 *
 * ──────────────────────────────────────────────────────────────────────
 * ESTA PANTALLA MIRA; NO ADMINISTRA
 * ──────────────────────────────────────────────────────────────────────
 *
 * Crear trabajadores, dibujar las zonas de marcación, definir horarios y
 * programar turnos ya existe —y está bien hecho— en el panel de asistencia.
 * Rehacerlo aquí dejaría a JURP con dos administraciones de lo mismo que
 * alguien tendría que mantener a la par, y nadie lo hace: a la segunda
 * semana una de las dos miente.
 *
 * Lo que no existía en ningún sitio es esto: la vista de jefe. Toda la API
 * de asistencia es personal —mis marcaciones, mis turnos, mi legajo—, de
 * modo que no había forma de preguntar por un área entera. Por eso esta
 * pantalla está aquí y el resto no.
 *
 * ──────────────────────────────────────────────────────────────────────
 * DE DONDE SALE «NO MARCO»
 * ──────────────────────────────────────────────────────────────────────
 *
 * No de que falte la marcación: eso pintaría de rojo a todo el que libra el
 * domingo. El servidor resuelve antes si a cada persona le tocaba trabajar
 * —la programación del día manda sobre su horario fijo, y un día asignado
 * sin turno es descanso— y solo entonces mira si marcó. Por eso aquí hay
 * «descanso» y «no le toca» además de «sin marcar».
 *
 * La tardanza tampoco se calcula aquí: viene resuelta desde el momento de
 * marcar, con la tolerancia que rigiera entonces. Recalcularla hoy daría
 * otro número en cuanto alguien tocara la tolerancia del horario, y la
 * planilla dejaría de cuadrar con lo que el trabajador vio en su teléfono.
 */
import { useEffect, useState } from 'react';
import {
  FaUserClock, FaSyncAlt, FaExternalLinkAlt, FaSignInAlt, FaExclamationTriangle,
  FaMapMarkerAlt, FaUnlink,
} from 'react-icons/fa';
import { asistenciaDelArea, conectar, hayAsistencia, olvidarAsistencia } from './asistencia';
import './AsistenciaArea.css';

const PANEL = 'https://asistencia.jriegopresurizado.org.pe/';

const ESTADOS = {
  completo:   { texto: 'Completo',   clase: 'asi-ok' },
  en_turno:   { texto: 'En turno',   clase: 'asi-curso' },
  tarde:      { texto: 'Tarde',      clase: 'asi-tarde' },
  sin_marcar: { texto: 'Sin marcar', clase: 'asi-falta' },
  descanso:   { texto: 'Descanso',   clase: 'asi-libre' },
  sin_turno:  { texto: 'No le toca', clase: 'asi-libre' },
};

const hoyISO = () => {
  const d = new Date();
  const dd = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${dd(d.getMonth() + 1)}-${dd(d.getDate())}`;
};

function Conectar({ onListo }) {
  const [usuario, setUsuario] = useState('');
  const [clave, setClave] = useState('');
  const [error, setError] = useState(null);
  const [yendo, setYendo] = useState(false);

  const entrar = async (e) => {
    e.preventDefault();
    setYendo(true);
    setError(null);
    const r = await conectar(usuario.trim(), clave);
    setYendo(false);
    if (r.ok) onListo();
    else setError(r.error);
  };

  return (
    <div className="asi-conectar">
      <form className="asi-tarjeta" onSubmit={entrar}>
        <FaUserClock className="asi-icono-grande" />
        <h2>Conectar con asistencia</h2>
        <p>
          El control de asistencia es un sistema aparte, con su propio padrón de
          personas. Entra una vez con tu cuenta de allí y esta pantalla recordará
          la conexión en este navegador.
        </p>
        {error && <div className="asi-error"><FaExclamationTriangle /> {error}</div>}
        <label>
          Usuario
          <input value={usuario} onChange={(e) => setUsuario(e.target.value)} autoFocus required />
        </label>
        <label>
          Clave
          <input type="password" value={clave} onChange={(e) => setClave(e.target.value)} required />
        </label>
        <button className="asi-boton" disabled={yendo || !usuario || !clave}>
          <FaSignInAlt /> {yendo ? 'Conectando…' : 'Conectar'}
        </button>
      </form>
    </div>
  );
}

export default function AsistenciaArea() {
  const [conectado, setConectado] = useState(hayAsistencia());
  const [fecha, setFecha] = useState(hoyISO());
  const [area, setArea] = useState('');
  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState(null);

  /* UNA SOLA CARGA, Y LA QUE LLEGA TARDE SE DESCARTA. Cambiar de fecha dos
   * veces seguidas lanza dos peticiones, y la primera puede contestar
   * después: sin el centinela, la pantalla acabaría enseñando el día que ya
   * no está elegido. `tic` es lo que usa el botón de actualizar para pedir
   * lo mismo otra vez. */
  const [tic, setTic] = useState(0);

  useEffect(() => {
    if (!conectado) return undefined;
    let vivo = true;
    (async () => {
      setCargando(true);
      setError(null);
      const r = await asistenciaDelArea(fecha, area);
      if (!vivo) return;
      setCargando(false);
      if (r.ok) { setDatos(r.datos); return; }
      if (r.motivo === 'sesion') { setConectado(false); setDatos(null); return; }
      setDatos(null);
      setError(r.motivo === 'red'
        ? 'No se pudo contactar con el sistema de asistencia.'
        : r.detalle || 'No se pudo consultar.');
    })();
    return () => { vivo = false; };
  }, [conectado, fecha, area, tic]);

  if (!conectado) return <Conectar onListo={() => setConectado(true)} />;

  const resumen = datos && datos.resumen;
  const filas = (datos && datos.trabajadores) || [];
  const areas = (datos && datos.areas) || [];

  return (
    <div className="asi">
      <header className="asi-cab">
        <div className="asi-titulo">
          <FaUserClock />
          <div>
            <h1>Asistencia del área</h1>
            {datos && <span className="asi-empresa">{datos.empresa}</span>}
          </div>
        </div>
        <div className="asi-controles">
          <input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} />
          {areas.length > 1 && (
            <select value={area} onChange={(e) => setArea(e.target.value)}>
              <option value="">Todas mis áreas</option>
              {areas.map((a) => <option key={a.id} value={a.id}>{a.nombre}</option>)}
            </select>
          )}
          <button className="asi-boton-sec" onClick={() => setTic((n) => n + 1)} disabled={cargando}>
            <FaSyncAlt className={cargando ? 'girando' : ''} /> Actualizar
          </button>
          {/* Administrar -crear gente, dibujar zonas, programar turnos- se hace
              donde ya está hecho. Esto es un enlace, no una copia. */}
          <a className="asi-boton-sec" href={PANEL} target="_blank" rel="noreferrer">
            <FaExternalLinkAlt /> Administrar
          </a>
          <button
            className="asi-boton-sec asi-desconectar"
            title="Olvidar la conexión con asistencia en este navegador"
            onClick={() => { olvidarAsistencia(); setConectado(false); }}
          >
            <FaUnlink />
          </button>
        </div>
      </header>

      {error && <div className="asi-error asi-ancho"><FaExclamationTriangle /> {error}</div>}

      {resumen && (
        <div className="asi-resumen">
          <div className="asi-dato"><b>{resumen.esperados}</b><span>Se esperaban</span></div>
          <div className="asi-dato asi-ok"><b>{resumen.presentes}</b><span>Marcaron</span></div>
          <div className="asi-dato asi-tarde"><b>{resumen.tarde}</b><span>Tarde</span></div>
          <div className="asi-dato asi-falta"><b>{resumen.sin_marcar}</b><span>Sin marcar</span></div>
          <div className="asi-dato asi-libre"><b>{resumen.descanso}</b><span>Descanso</span></div>
        </div>
      )}

      <div className="asi-tabla-caja">
        <table className="asi-tabla">
          <thead>
            <tr>
              <th>Trabajador</th>
              <th>Turno</th>
              <th>Entrada</th>
              <th>Salida</th>
              <th>Dónde marcó</th>
              <th>Estado</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((t) => {
              const e = ESTADOS[t.estado] || { texto: t.estado, clase: '' };
              return (
                <tr key={t.id} className={t.laborable ? '' : 'asi-fila-libre'}>
                  <td>
                    <b>{t.nombre}</b>
                    <div className="asi-sub">
                      {t.cargo || '—'}{t.area ? ` · ${t.area}` : ''}
                      {t.exento && <span className="asi-exento" title="Puede marcar fuera de zona">exento</span>}
                    </div>
                  </td>
                  <td>
                    {t.turno ? (
                      <>
                        <span className="asi-turno" style={{ background: t.turno.color || '#1565C0' }}>
                          {t.turno.codigo}
                        </span>
                        <div className="asi-sub">{t.turno.entrada}–{t.turno.salida}</div>
                      </>
                    ) : <span className="asi-sub">—</span>}
                  </td>
                  <td>
                    {t.entrada ? (
                      <>
                        {t.entrada.hora}
                        {t.entrada.tardanza_min > 0 && (
                          <div className="asi-sub asi-tarde-txt">+{t.entrada.tardanza_min} min</div>
                        )}
                      </>
                    ) : <span className="asi-sub">—</span>}
                  </td>
                  <td>{t.salida ? t.salida.hora : <span className="asi-sub">—</span>}</td>
                  <td>
                    {t.entrada ? (
                      <span className={t.entrada.dentro_zona === false ? 'asi-fuera' : ''}>
                        <FaMapMarkerAlt /> {t.entrada.zona || 'sin zona'}
                        {t.entrada.dentro_zona === false && ' (fuera)'}
                      </span>
                    ) : <span className="asi-sub">—</span>}
                  </td>
                  <td><span className={`asi-estado ${e.clase}`}>{e.texto}</span></td>
                </tr>
              );
            })}
            {!cargando && filas.length === 0 && (
              <tr>
                <td colSpan={6} className="asi-vacio">
                  No hay personal asignado a tu área todavía. Se crean y se asignan
                  en el panel de asistencia.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
