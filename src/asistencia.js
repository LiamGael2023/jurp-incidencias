/* Cliente del sistema de asistencia, visto desde NEXHYDRO.
 *
 * ──────────────────────────────────────────────────────────────────────
 * POR QUE HAY UN SEGUNDO TOKEN
 * ──────────────────────────────────────────────────────────────────────
 *
 * Asistencia es otro sistema, con su propio padrón de personas y su propia
 * noción de empresa —es multiempresa: JURP es una de varias—. La cuenta con
 * la que entras a NEXHYDRO no existe allí, así que su token no sirve.
 *
 * Se podría haber montado un canal de confianza entre los dos servidores
 * para que NEXHYDRO jurara quién eres y asistencia te diera un token sin
 * preguntar. Eso es más cómodo y bastante más delicado: cualquiera que
 * llegue a ese canal se convierte en cualquier persona de cualquier
 * empresa. Para un puñado de supervisores no compensa. Aquí conectas tu
 * cuenta de asistencia una vez y se guarda el token.
 *
 * ──────────────────────────────────────────────────────────────────────
 * POR QUE PASA POR /api-asistencia/ Y NO POR SU DOMINIO
 * ──────────────────────────────────────────────────────────────────────
 *
 * Llamar a asistencia.jriegopresurizado.org.pe desde el navegador haría
 * que el token viaje entre dos orígenes distintos, con su CORS que
 * configurar y mantener. Como los dos sistemas están en el mismo servidor,
 * el nginx de NEXHYDRO reenvía /api-asistencia/ a asistencia: para el
 * navegador es el mismo sitio, y no hay CORS que configurar ni credencial
 * cruzando dominios.
 *
 * ──────────────────────────────────────────────────────────────────────
 * ESTO SOLO LEE
 * ──────────────────────────────────────────────────────────────────────
 *
 * El único endpoint que se usa aquí devuelve lo que pasó. Las marcaciones
 * siguen naciendo únicamente en la app de asistencia, con su dispositivo,
 * su geocerca y su foto. Si esta pantalla pudiera crear marcaciones, «marqué
 * con mi cara dentro de la zona» pasaría a ser «alguien hizo una petición»,
 * y de eso cuelga una planilla.
 */

const BASE = '/api-asistencia';
const CLAVE = 'asistenciaToken';

export const tokenAsistencia = () => {
  try { return localStorage.getItem(CLAVE); } catch { return null; }
};

export const hayAsistencia = () => !!tokenAsistencia();

export const olvidarAsistencia = () => {
  try { localStorage.removeItem(CLAVE); } catch { /* modo privado */ }
};

/* El login de asistencia espera username/password. Se prueba también
 * usuario/clave porque es la otra forma habitual en los proyectos de la
 * casa y descubrirlo con un 400 en producción cuesta más que un reintento. */
export async function conectar(usuario, clave) {
  const intentos = [
    { username: usuario, password: clave },
    { usuario, clave },
  ];
  let ultimo = null;
  for (const cuerpo of intentos) {
    let res;
    try {
      res = await fetch(`${BASE}/auth/login/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(cuerpo),
      });
    } catch {
      return { ok: false, error: 'No se pudo contactar con el sistema de asistencia.' };
    }
    const datos = await res.json().catch(() => null);
    if (res.ok) {
      const token = datos && (datos.token || datos.key || datos.auth_token
        || (datos.usuario && datos.usuario.token));
      if (!token) {
        return { ok: false, error: 'El servidor aceptó la clave pero no devolvió un token.' };
      }
      try { localStorage.setItem(CLAVE, token); } catch { /* modo privado */ }
      return { ok: true, datos };
    }
    if (res.status === 401 || res.status === 403) {
      return { ok: false, error: (datos && datos.detail) || 'Usuario o clave incorrectos.' };
    }
    ultimo = (datos && datos.detail) || `El servidor respondió ${res.status}.`;
  }
  return { ok: false, error: ultimo || 'No se pudo conectar.' };
}

/**
 * Una petición a la API de asistencia con el token guardado.
 *
 * Devuelve `{ ok, datos, motivo }`. `motivo === 'sesion'` significa que hay
 * que volver a conectar: la pantalla lo distingue de un error de red para
 * no pedir la clave cada vez que falla el wifi.
 */
export async function pedirAsistencia(ruta, opciones = {}) {
  const token = tokenAsistencia();
  if (!token) return { ok: false, datos: null, motivo: 'sesion' };

  let res;
  try {
    res = await fetch(`${BASE}${ruta}`, {
      ...opciones,
      headers: { Authorization: `Token ${token}`, ...(opciones.headers || {}) },
    });
  } catch {
    return { ok: false, datos: null, motivo: 'red' };
  }

  if (res.status === 401) {
    // El token caducó o se lo revocaron: se tira, porque guardarlo haría
    // que la pantalla reintentara con él indefinidamente.
    olvidarAsistencia();
    return { ok: false, datos: null, motivo: 'sesion' };
  }

  const datos = await res.json().catch(() => null);
  if (!res.ok) {
    return {
      ok: false,
      datos,
      motivo: res.status === 403 ? 'permiso' : 'servidor',
      detalle: (datos && datos.detail) || `El servidor respondió ${res.status}.`,
    };
  }
  return { ok: true, datos, motivo: null };
}

/** Lo que ve un supervisor de su área en una fecha. */
export function asistenciaDelArea(fecha, areaId) {
  const p = new URLSearchParams();
  if (fecha) p.set('fecha', fecha);
  if (areaId) p.set('area', String(areaId));
  const q = p.toString();
  return pedirAsistencia(`/area/asistencia/${q ? `?${q}` : ''}`);
}
