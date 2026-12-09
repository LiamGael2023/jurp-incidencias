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

const RUTA = '/api/v1/mobile/asistencia/area/';

/* NO USA `pedir` A PROPOSITO. `pedir` descarta el cuerpo cuando la
 * respuesta no es 200, y aquí el cuerpo es justo lo que hace falta: este
 * endpoint distingue «la integración no está configurada en el servidor»
 * de «no tienes permiso» y de «asistencia no responde». Sin ese mensaje
 * los tres se verían igual, y el primero es un fallo de instalación que
 * alguien tiene que poder leer para arreglarlo. */
export async function asistenciaDelArea(fecha, areaId) {
  const token = tokenActual();
  if (!token) return { ok: false, datos: null, motivo: 'sesion' };

  const p = new URLSearchParams();
  if (fecha) p.set('fecha', fecha);
  if (areaId) p.set('area', String(areaId));
  const q = p.toString();

  let res;
  try {
    res = await fetch(`${RUTA}${q ? `?${q}` : ''}`, {
      headers: { Authorization: `Token ${token}` },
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
      detalle: detalle || 'Tu cuenta no tiene permiso para ver la asistencia del área.',
    };
  }
  return {
    ok: false,
    datos: null,
    motivo: res.status >= 500 ? 'servidor' : 'raro',
    detalle: detalle || `El servidor respondió ${res.status}.`,
  };
}
