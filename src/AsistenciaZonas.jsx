/**
 * Zonas de marcación: dónde puede fichar cada quien, dibujado sobre el mapa.
 *
 * ──────────────────────────────────────────────────────────────────────
 * POR QUE AQUI Y NO EN EL PANEL DE ASISTENCIA
 * ──────────────────────────────────────────────────────────────────────
 *
 * Asistencia es un producto aparte y multiempresa; esto es la asistencia
 * de JURP, que empieza por PLUVIRA y luego crece al resto de las áreas.
 * Su gente trabaja aquí, y mandarla a otro dominio con otro login para
 * dibujar una geocerca sobra.
 *
 * Lo que NO se trae son las reglas. Si una marcación cae dentro de la zona
 * lo sigue decidiendo asistencia, con el mismo código que usa para sus
 * demás empresas. Aquí se dibuja y se asigna; allí se juzga.
 *
 * ──────────────────────────────────────────────────────────────────────
 * EL DIBUJO ES A MANO, A PROPOSITO
 * ──────────────────────────────────────────────────────────────────────
 *
 * Se intentó deducir las zonas de las tomas asignadas a cada operador, y
 * los datos no lo permiten: las tomas del sistema no tienen coordenada, y
 * las del GIS usan otra nomenclatura y están dispersas kilómetros. Dibujar
 * once polígonos una vez cuesta menos que mantener viva una correspondencia
 * que nadie revisa.
 *
 * ──────────────────────────────────────────────────────────────────────
 * UNA ZONA SIN NADIE VALE PARA TODOS
 * ──────────────────────────────────────────────────────────────────────
 *
 * Es la regla de asistencia y conviene verla en pantalla, porque es fácil
 * dibujar la zona de un lateral, no asignarla, y dejar sin querer que todo
 * el mundo pueda marcar ahí. Por eso esas salen marcadas como «todos».
 */
import { useEffect, useMemo, useState } from 'react';
import { MapContainer, Circle, Marker, Polygon, Polyline, useMapEvents } from 'react-leaflet';
import {
  FaDrawPolygon, FaRegCircle, FaPlus, FaSave, FaTrash, FaUsers, FaCheck,
  FaExclamationTriangle, FaTimes, FaSyncAlt, FaMapMarkedAlt,
} from 'react-icons/fa';
import Swal from 'sweetalert2';
import { TeselasBase } from './capasBase';
import {
  asignarZona, crearZona, desactivarZona, editarZona, listarTrabajadores, listarZonas,
} from './asistenciaApi';
import './AsistenciaZonas.css';

// Centro de JURP: el valle de Chao–Virú. Solo se usa cuando no hay ninguna
// zona todavía y el mapa necesita abrir en algún sitio.
const CENTRO = [-8.37, -78.82];

const VACIA = { nombre: '', tipo: 'poligono', radio: 200, lat: null, lng: null, poligono: null };

function Clics({ onClic }) {
  useMapEvents({ click: (e) => onClic(e.latlng) });
  return null;
}

/* El mapa se mueve solo cuando cambia la zona elegida, no en cada render:
 * recentrar mientras alguien dibuja le quita el punto de debajo del dedo. */
function Encuadre({ zona, modo }) {
  const mapa = useMapEvents({});
  useEffect(() => {
    if (modo || !zona) return;
    if (zona.tipo === 'poligono' && zona.poligono && zona.poligono.length >= 3) {
      mapa.fitBounds(zona.poligono, { padding: [40, 40] });
    } else if (zona.lat != null && zona.lng != null) {
      mapa.setView([zona.lat, zona.lng], 15);
    }
  }, [zona && zona.id, modo]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

export default function AsistenciaZonas() {
  const [zonas, setZonas] = useState([]);
  const [gente, setGente] = useState([]);
  const [elegida, setElegida] = useState(null);   // zona del servidor
  const [forma, setForma] = useState(null);       // la que se está editando
  const [modo, setModo] = useState(null);         // 'poligono' | 'circulo' | null
  const [puntos, setPuntos] = useState([]);
  const [asignados, setAsignados] = useState([]);
  const [buscar, setBuscar] = useState('');
  const [error, setError] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [tic, setTic] = useState(0);

  useEffect(() => {
    let vivo = true;
    (async () => {
      setCargando(true);
      setError(null);
      const [z, t] = await Promise.all([listarZonas(), listarTrabajadores()]);
      if (!vivo) return;
      setCargando(false);
      if (!z.ok) { setError(z.detalle || 'No se pudieron cargar las zonas.'); return; }
      setZonas((z.datos && z.datos.zonas) || []);
      if (t.ok) setGente((t.datos && t.datos.trabajadores) || []);
    })();
    return () => { vivo = false; };
  }, [tic]);

  const abrir = (z) => {
    setElegida(z);
    setForma(z ? { ...z } : null);
    setAsignados(z ? [...(z.trabajadores || [])] : []);
    setModo(null);
    setPuntos([]);
    setError(null);
  };

  const nueva = () => {
    setElegida(null);
    setForma({ ...VACIA });
    setAsignados([]);
    setModo('poligono');
    setPuntos([]);
    setError(null);
  };

  const clicEnMapa = (latlng) => {
    if (!modo) return;
    if (modo === 'poligono') {
      setPuntos((p) => [...p, [latlng.lat, latlng.lng]]);
    } else {
      setForma((f) => ({ ...f, lat: latlng.lat, lng: latlng.lng }));
      setModo(null);
    }
  };

  const cerrarPoligono = () => {
    if (puntos.length < 3) {
      setError('Un polígono necesita al menos tres puntos.');
      return;
    }
    setForma((f) => ({ ...f, tipo: 'poligono', poligono: puntos }));
    setModo(null);
    setPuntos([]);
  };

  const guardar = async () => {
    if (!forma) return;
    const nombre = (forma.nombre || '').trim();
    if (!nombre) { setError('Pon un nombre a la zona.'); return; }

    const cuerpo = { nombre, tipo: forma.tipo };
    if (forma.tipo === 'poligono') {
      if (!forma.poligono || forma.poligono.length < 3) {
        setError('Dibuja el polígono en el mapa antes de guardar.');
        return;
      }
      cuerpo.poligono = forma.poligono;
    } else {
      if (forma.lat == null || forma.lng == null) {
        setError('Marca el centro de la zona en el mapa.');
        return;
      }
      cuerpo.lat = forma.lat;
      cuerpo.lng = forma.lng;
      cuerpo.radio = Number(forma.radio) || 200;
    }

    setCargando(true);
    setError(null);
    const r = elegida ? await editarZona(elegida.id, cuerpo) : await crearZona(cuerpo);
    if (!r.ok) {
      setCargando(false);
      setError(r.detalle || 'No se pudo guardar.');
      return;
    }
    const z = r.datos;
    const a = await asignarZona(z.id, asignados, []);
    setCargando(false);
    if (!a.ok) { setError(a.detalle || 'La zona se guardó, pero no la asignación.'); }
    setTic((n) => n + 1);
    abrir(a.ok ? a.datos : z);
  };

  const desactivar = async () => {
    if (!elegida) return;
    const r = await Swal.fire({
      title: `¿Desactivar «${elegida.nombre}»?`,
      text: 'Dejará de valer para marcar. No se borra: las marcaciones que se '
          + 'hicieron en ella siguen pudiendo explicarse.',
      icon: 'warning',
      showCancelButton: true,
      confirmButtonText: 'Desactivar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#b91c1c',
    });
    if (!r.isConfirmed) return;
    const res = await desactivarZona(elegida.id);
    if (!res.ok) { setError(res.detalle || 'No se pudo desactivar.'); return; }
    setTic((n) => n + 1);
    abrir(null);
  };

  const visibles = useMemo(() => {
    const t = buscar.trim().toLowerCase();
    if (!t) return gente;
    return gente.filter((g) => (g.nombre || '').toLowerCase().includes(t)
      || (g.area || '').toLowerCase().includes(t));
  }, [gente, buscar]);

  const alternar = (id) => setAsignados((a) =>
    (a.includes(id) ? a.filter((x) => x !== id) : [...a, id]));

  return (
    <div className="zon">
      <aside className="zon-lado">
        <div className="zon-lado-cab">
          <h2><FaMapMarkedAlt /> Zonas de marcación</h2>
          <div className="zon-acciones">
            <button className="zon-btn" onClick={nueva}><FaPlus /> Nueva</button>
            <button className="zon-btn-sec" onClick={() => setTic((n) => n + 1)} disabled={cargando}>
              <FaSyncAlt className={cargando ? 'girando' : ''} />
            </button>
          </div>
        </div>

        {error && <div className="zon-error"><FaExclamationTriangle /> {error}</div>}

        <ul className="zon-lista">
          {zonas.map((z) => (
            <li key={z.id}
              className={`${elegida && elegida.id === z.id ? 'activa' : ''} ${z.activo ? '' : 'apagada'}`}
              onClick={() => abrir(z)}>
              <div className="zon-lista-nombre">
                {z.tipo === 'poligono' ? <FaDrawPolygon /> : <FaRegCircle />}
                {z.nombre}
              </div>
              <div className="zon-lista-sub">
                {z.tipo === 'circulo' ? `${z.radio} m · ` : ''}
                {z.general
                  ? <span className="zon-todos">vale para todos</span>
                  : `${(z.trabajadores || []).length} persona(s)`}
                {!z.activo && ' · inactiva'}
              </div>
            </li>
          ))}
          {!cargando && zonas.length === 0 && (
            <li className="zon-vacio">Todavía no hay zonas. Crea la primera con «Nueva».</li>
          )}
        </ul>

        {forma && (
          <div className="zon-editor">
            <label>
              Nombre
              <input value={forma.nombre}
                onChange={(e) => setForma({ ...forma, nombre: e.target.value })}
                placeholder="Lateral 10 — tramo 1" />
            </label>

            <div className="zon-tipos">
              <button className={forma.tipo === 'poligono' ? 'sel' : ''}
                onClick={() => { setForma({ ...forma, tipo: 'poligono' }); setModo('poligono'); setPuntos([]); }}>
                <FaDrawPolygon /> Polígono
              </button>
              <button className={forma.tipo === 'circulo' ? 'sel' : ''}
                onClick={() => { setForma({ ...forma, tipo: 'circulo' }); setModo('circulo'); setPuntos([]); }}>
                <FaRegCircle /> Círculo
              </button>
            </div>

            {forma.tipo === 'circulo' && (
              <label>
                Radio (metros)
                <input type="number" min={10} max={50000} value={forma.radio}
                  onChange={(e) => setForma({ ...forma, radio: e.target.value })} />
              </label>
            )}

            {modo === 'poligono' && (
              <div className="zon-ayuda">
                Haz clic en el mapa para marcar cada esquina. Llevas <b>{puntos.length}</b>.
                <div className="zon-ayuda-btns">
                  <button className="zon-btn" onClick={cerrarPoligono} disabled={puntos.length < 3}>
                    <FaCheck /> Cerrar polígono
                  </button>
                  <button className="zon-btn-sec" onClick={() => setPuntos([])}>
                    <FaTimes /> Reiniciar
                  </button>
                </div>
              </div>
            )}
            {modo === 'circulo' && (
              <div className="zon-ayuda">Haz clic en el mapa para poner el centro.</div>
            )}

            <div className="zon-asignar">
              <div className="zon-asignar-cab">
                <FaUsers /> Quién puede marcar aquí
                <span className="zon-cuenta">{asignados.length || 'todos'}</span>
              </div>
              {/* Que una zona sin nadie valga para todos es la regla de
                  asistencia, y es fácil dejarla así sin querer. */}
              {asignados.length === 0 && (
                <div className="zon-aviso">Sin nadie marcado, esta zona vale para toda la empresa.</div>
              )}
              <input className="zon-buscar" value={buscar} placeholder="Buscar persona o área…"
                onChange={(e) => setBuscar(e.target.value)} />
              <div className="zon-gente">
                {visibles.map((g) => (
                  <label key={g.id} className={asignados.includes(g.id) ? 'marcado' : ''}>
                    <input type="checkbox" checked={asignados.includes(g.id)}
                      onChange={() => alternar(g.id)} />
                    <span>
                      {g.nombre}
                      <i>{g.cargo || '—'}{g.area ? ` · ${g.area}` : ''}</i>
                    </span>
                  </label>
                ))}
                {visibles.length === 0 && <div className="zon-vacio">Nadie coincide.</div>}
              </div>
            </div>

            <div className="zon-pie">
              <button className="zon-btn" onClick={guardar} disabled={cargando}>
                <FaSave /> {elegida ? 'Guardar cambios' : 'Crear zona'}
              </button>
              {elegida && elegida.activo && (
                <button className="zon-btn-peligro" onClick={desactivar}><FaTrash /> Desactivar</button>
              )}
              <button className="zon-btn-sec" onClick={() => abrir(null)}>Cerrar</button>
            </div>
          </div>
        )}
      </aside>

      <div className="zon-mapa">
        <MapContainer center={CENTRO} zoom={12} className="zon-mapa-leaflet">
          <TeselasBase base="satelite" />
          <Clics onClic={clicEnMapa} />
          <Encuadre zona={elegida} modo={modo} />

          {/* Las demás zonas, de fondo: dibujar una nueva encima de las que
              ya hay evita dejar huecos o solaparlas sin darse cuenta. */}
          {zonas.filter((z) => z.activo && (!elegida || z.id !== elegida.id)).map((z) => (
            z.tipo === 'poligono' && z.poligono
              ? <Polygon key={z.id} positions={z.poligono}
                  pathOptions={{ color: '#64748b', weight: 1, fillOpacity: 0.08 }} />
              : (z.lat != null && (
                <Circle key={z.id} center={[z.lat, z.lng]} radius={z.radio}
                  pathOptions={{ color: '#64748b', weight: 1, fillOpacity: 0.08 }} />
              ))
          ))}

          {/* La que se está editando */}
          {forma && forma.tipo === 'poligono' && forma.poligono && forma.poligono.length >= 3 && (
            <Polygon positions={forma.poligono}
              pathOptions={{ color: '#1d4ed8', weight: 2, fillOpacity: 0.18 }} />
          )}
          {forma && forma.tipo === 'circulo' && forma.lat != null && (
            <Circle center={[forma.lat, forma.lng]} radius={Number(forma.radio) || 200}
              pathOptions={{ color: '#1d4ed8', weight: 2, fillOpacity: 0.18 }} />
          )}

          {/* El polígono a medio dibujar */}
          {puntos.length > 0 && (
            <>
              <Polyline positions={puntos} pathOptions={{ color: '#f59e0b', weight: 2, dashArray: '5 5' }} />
              {puntos.map((p, i) => <Marker key={`${p[0]}-${p[1]}-${i}`} position={p} />)}
            </>
          )}
        </MapContainer>

        {modo && <div className="zon-modo">Dibujando · haz clic en el mapa</div>}
      </div>
    </div>
  );
}
