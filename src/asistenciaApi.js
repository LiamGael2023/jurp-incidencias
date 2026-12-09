/* La asistencia, preguntada a NEXHYDRO.
 *
 * ──────────────────────────────────────────────────────────────────────
 * EL NAVEGADOR NO HABLA CON ASISTENCIA
 * ──────────────────────────────────────────────────────────────────────
 *
 * Asistencia es otro sistema, con su propio padrón y multiempresa. La
 * primera versión de esto pedía conectar una cuenta de allí y guardaba su
 * token en el navegador. Funcionaba, pero repartía de más: un token de
 * asistencia no es de solo lectura —vale para todo lo que esa cuenta
 * pueda hacer allí, marcar incluido— y esta pantalla solo mira.
 *
 * Ahora la llamada la hace el servidor de NEXHYDRO con una cuenta de
 * servicio cuyo token vive en su entorno. Aquí se pregunta a NEXHYDRO con
 * la sesión de siempre: sin segundo login, sin credencial ajena en el
 * navegador, y con el permiso decidido donde se deciden todos los demás.
 */
import { tokenActual } from './sesion';

const BASE = '/api/v1/mobile/asistencia';

/* NO USA `pedir` A PROPOSITO. `pedir` descarta el cuerpo cuando la
 * respuesta no es 200, y aquí el cuerpo es justo lo que hace falta: estos
 * endpoints distinguen «la integración no está configurada en el servidor»
 * de «no tienes permiso», de «asistencia no responde» y de «ese polígono
 * necesita tres puntos». Sin ese mensaje todos se verían igual, y el
 * primero es un fallo de instalación que alguien tiene que poder leer. */
async function llamar(ruta, opciones = {}) {
  const token = tokenActual();
  if (!token) return { ok: false, datos: null, motivo: 'sesion' };

  const { cuerpo, metodo = 'GET' } = opciones;
  let res;
  try {
    res = await fetch(`${BASE}${ruta}`, {
      method: metodo,
      headers: {
        Authorization: `Token ${token}`,
        ...(cuerpo !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      ...(cuerpo !== undefined ? { body: JSON.stringify(cuerpo) } : {}),
    });
  } catch {
    return { ok: false, datos: null, motivo: 'red' };
  }

  const datos = await res.json().catch(() => null);
  if (res.ok) return { ok: true, datos, motivo: null };

  const detalle = (datos && datos.detail) || null;
  if (res.status === 401) return { ok: false, datos: null, motivo: 'sesion' };
  if (res.status === 403) {
    return {
      ok: false,
      datos: null,
      motivo: 'permiso',
      detalle: detalle || 'Tu cuenta no tiene permiso para esto.',
    };
  }
  return {
    ok: false,
    datos: null,
    motivo: res.status >= 500 ? 'servidor' : 'raro',
    detalle: detalle || `El servidor respondió ${res.status}.`,
  };
}

/** Lo que ve un jefe de su área en una fecha. */
export function asistenciaDelArea(fecha, areaId) {
  const p = new URLSearchParams();
  if (fecha) p.set('fecha', fecha);
  if (areaId) p.set('area', String(areaId));
  const q = p.toString();
  return llamar(`/area/${q ? `?${q}` : ''}`);
}

/* Las zonas de marcación. Dibujarlas es cosa de la pantalla; decidir si
 * una marcación cae dentro sigue siendo de asistencia. */
export const listarZonas = () => llamar('/zonas/');
export const crearZona = (zona) => llamar('/zonas/', { metodo: 'POST', cuerpo: zona });
export const editarZona = (id, cambios) =>
  llamar(`/zonas/${id}/`, { metodo: 'PATCH', cuerpo: cambios });
export const desactivarZona = (id) => llamar(`/zonas/${id}/`, { metodo: 'DELETE' });
export const asignarZona = (id, trabajadores, areas) =>
  llamar(`/zonas/${id}/asignar/`, { metodo: 'POST', cuerpo: { trabajadores, areas } });

/** El padrón mínimo: quién hay y de qué área, para poder asignar. */
export const listarTrabajadores = () => llamar('/trabajadores/');

/* ───────────────────────────── Personal ─────────────────────────────
 *
 * DAR DE ALTA A ALGUIEN ES CREARLE LA CUENTA. En asistencia el trabajador
 * y el usuario son el mismo registro, así que `crearPersona` devuelve una
 * clave recién generada. Esa clave:
 *
 *   - viene UNA sola vez, en esta respuesta y en ninguna otra;
 *   - no se guarda en ningún sitio del navegador, ni en el estado que
 *     sobreviva al diálogo que la enseña;
 *   - es la que la persona teclea en PLUVIRA para conectar su asistencia.
 *
 * Si se pierde, `claveNueva` genera otra. No hay forma de recuperarla, y
 * eso es a propósito: el servidor solo guarda el resumen cifrado.
 */
export function listarPersonas({ q, area, soloActivos } = {}) {
  const p = new URLSearchParams();
  if (q) p.set('q', q);
  if (area) p.set('area', String(area));
  if (soloActivos) p.set('activos', '1');
  const s = p.toString();
  return llamar(`/personas/${s ? `?${s}` : ''}`);
}

export const crearPersona = (datos) =>
  llamar('/personas/', { metodo: 'POST', cuerpo: datos });
export const editarPersona = (id, cambios) =>
  llamar(`/personas/${id}/`, { metodo: 'PATCH', cuerpo: cambios });
export const desactivarPersona = (id) =>
  llamar(`/personas/${id}/`, { metodo: 'DELETE' });
export const claveNueva = (id) =>
  llamar(`/personas/${id}/clave/`, { metodo: 'POST' });

/* ───────────────────── Foto de referencia del rostro ─────────────────
 *
 * Sin ella el servidor no puede comparar el rostro de una marcación con
 * nadie: la marca entra —no bloquea, a propósito— pero queda observada, y
 * lo único que garantiza que es suya es la sesión de quien marcó.
 *
 * `subirRostro` NO usa `llamar`: eso manda JSON y aquí va un fichero. Y el
 * cuerpo del error importa más que en ningún otro sitio — si la foto no
 * tiene una cara detectable, el servidor NO la guarda y dice por qué, y ese
 * texto es lo único que le explica a quien la sube que pruebe con otra.
 */
export async function subirRostro(id, archivo) {
  const token = tokenActual();
  if (!token) return { ok: false, datos: null, motivo: 'sesion' };
  const cuerpo = new FormData();
  cuerpo.append('foto', archivo);
  let res;
  try {
    res = await fetch(`${BASE}/personas/${id}/rostro/`, {
      method: 'POST',
      headers: { Authorization: `Token ${token}` },  // sin Content-Type: lo pone el navegador con su frontera
      body: cuerpo,
    });
  } catch {
    return { ok: false, datos: null, motivo: 'red' };
  }
  const datos = await res.json().catch(() => null);
  if (res.ok) return { ok: true, datos, motivo: null };
  return {
    ok: false,
    datos,
    motivo: res.status === 401 ? 'sesion' : 'raro',
    detalle: (datos && (datos.detail || datos.mensaje))
      || `El servidor respondió ${res.status}.`,
  };
}

export const quitarRostro = (id) =>
  llamar(`/personas/${id}/rostro/`, { metodo: 'DELETE' });

/* Horarios: el turno fijo semanal de cada quien. Una asignación de turno
 * lo pisa en un día concreto; sin asignación, manda este. */
export const listarHorarios = () => llamar('/horarios/');
export const crearHorario = (datos) =>
  llamar('/horarios/', { metodo: 'POST', cuerpo: datos });
export const editarHorario = (id, cambios) =>
  llamar(`/horarios/${id}/`, { metodo: 'PATCH', cuerpo: cambios });
export const desactivarHorario = (id) =>
  llamar(`/horarios/${id}/`, { metodo: 'DELETE' });

/* Turnos de un rango de fechas. `programar` escribe muchas filas de una
 * vez, y el servidor la corta en 92 días y 200 personas. */
export function listarTurnos(desde, hasta, areaId) {
  const p = new URLSearchParams({ desde, hasta });
  if (areaId) p.set('area', String(areaId));
  return llamar(`/turnos/?${p.toString()}`);
}

export const programarTurnos = (cuerpo) =>
  llamar('/turnos/', { metodo: 'POST', cuerpo });
